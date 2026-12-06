import math
import random


OBJECTIVE_SENSE = 'maximize'
ABS_TOL = 1e-6
REL_TOL = 1e-6


def _close(a, b):
    return abs(a - b) <= ABS_TOL + REL_TOL * max(abs(a), abs(b))


def _incidence(data):
    m = data.get('num_elements')
    n = data.get('num_subsets')
    errors = []
    for name, size in (('num_elements', m), ('num_subsets', n)):
        if type(size) is not int or size < 0:
            errors.append(f'{name} must be a nonnegative integer to identify the incidence matrix dimensions.')
    if errors:
        return [], [], errors

    rows = data.get('incidence')
    if not isinstance(rows, (list, tuple)):
        rows = []
        errors.append('The incidence matrix is missing or is not a sequence of element rows.')

    members = []
    masks = [0] * n
    subset_errors = {}
    for i in range(m):
        if i >= len(rows) or not isinstance(rows[i], (list, tuple)):
            for j in range(n):
                subset_errors.setdefault(j, f'Candidate subset {j + 1} lacks a checkable membership indicator for element {i + 1}.')
            if n == 0:
                errors.append(f'Incidence row for element {i + 1} is missing or malformed.')
            members.append([])
            continue

        seen = set()
        row = []
        for label in rows[i]:
            if type(label) is not int or not 1 <= label <= n:
                errors.append(f'Element {i + 1} has an invalid candidate subset label {label!r}.')
                continue
            j = label - 1
            if j in seen:
                subset_errors.setdefault(j, f'Candidate subset {label} repeats its membership indicator for element {i + 1}.')
                continue
            seen.add(j)
            row.append(j)
            masks[j] |= 1 << i
        members.append(row)
    if len(rows) > m:
        errors.append(f'Incidence has {len(rows)} rows for {m} declared ground-set elements.')
    errors.extend(subset_errors[j] for j in sorted(subset_errors))
    return members, masks, errors


def check_objects(data):
    return _incidence(data)[2]


def _decisions(solution, n):
    vector = solution.get('selected_subsets') if isinstance(solution, dict) else None
    if not isinstance(vector, (list, tuple)) or len(vector) != n:
        return None, [f'selected_subsets must be a vector with one entry for each of the {n} candidate subsets.']
    values = []
    errors = []
    for j, value in enumerate(vector, 1):
        if not isinstance(value, (int, float)) or (isinstance(value, float) and not math.isfinite(value)):
            values.append(None)
            errors.append(f'Candidate subset {j} must have a finite binary decision.')
        elif value < -1 or value > 2:
            values.append(value)
            errors.append(f'Candidate subset {j} has a nonbinary decision.')
        elif _close(value, 0):
            values.append(0)
        elif _close(value, 1):
            values.append(1)
        else:
            values.append(value)
            errors.append(f'Candidate subset {j} has a nonbinary decision.')
    return values, errors


def check_solution(data, solution):
    rows, masks, errors = _incidence(data)
    if errors:
        return errors
    values, errors = _decisions(solution, len(masks))
    if values is None:
        return errors
    for i, row in enumerate(rows, 1):
        if sum(values[j] == 1 for j in row) > 1:
            errors.append(f'Element {i} belongs to more than one selected subset.')
        elif all(values[j] is not None for j in row):
            total = sum(values[j] for j in row)
            if total > 1 and (total > 2 or not _close(total, 1)):
                errors.append(f'The sum of the subset decisions containing element {i} exceeds one.')
    return errors


def solution_objective(data, solution):
    rows, masks, errors = _incidence(data)
    if errors:
        raise ValueError(errors[0])
    values, decision_errors = _decisions(solution, len(masks))
    if values is None or any(value is None for value in values):
        raise ValueError(decision_errors[0])
    weights = data['subset_weights']
    if len(weights) != len(masks):
        raise ValueError('Each declared candidate subset needs one weight.')
    penalty = 1 + max(0, max(weights, default=0))
    linear = math.fsum(weight * value for weight, value in zip(weights, values))
    # Record earlier active subsets by element. A union counts each neighbor once.
    earlier = [set() for _ in rows]
    elements = [[] for _ in masks]
    for i, row in enumerate(rows):
        for j in row:
            elements[j].append(i)
    products = []
    for j, value in enumerate(values):
        if value == 0:
            continue
        neighbors = set()
        for i in elements[j]:
            neighbors.update(earlier[i])
            earlier[i].add(j)
        products.append(value * math.fsum(values[k] for k in neighbors))
    return float(linear - penalty * math.fsum(products))


def random_solutions(data, seed, count):
    if count <= 0:
        return []
    _, masks, errors = _incidence(data)
    if errors:
        raise ValueError(errors[0])
    rng = random.Random(seed)
    n = len(masks)
    order = list(range(n))
    found = set()
    results = []

    def record(bits):
        if bits not in found:
            found.add(bits)
            results.append({'selected_subsets': [(bits >> j) & 1 for j in range(n)]})

    # Vary both visit order and inclusion probability to sample different packing sizes.
    for _ in range(2 * min(count, n + 1) + 4):
        rng.shuffle(order)
        probability = rng.random()
        occupied = 0
        bits = 0
        for j in order:
            if not (occupied & masks[j]) and rng.random() < probability:
                occupied |= masks[j]
                bits |= 1 << j
        record(bits)
        if len(results) == count:
            return results

    # Enumerate feasible extensions in shuffled label order if sampling repeats.
    rng.shuffle(order)
    record(0)
    stack = [(0, 0, 0)]
    while stack and len(results) < count:
        pos, occupied, bits = stack.pop()
        for k in range(pos, n):
            j = order[k]
            if occupied & masks[j]:
                continue
            extended = bits | (1 << j)
            record(extended)
            if len(results) == count:
                break
            stack.append((k + 1, occupied | masks[j], extended))
    return results
