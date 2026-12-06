import math
import random


OBJECTIVE_SENSE = 'minimize'
TOL = 1e-6


def _sequence(value):
    return isinstance(value, (list, tuple))


def _number(value):
    return isinstance(value, (int, float)) and math.isfinite(value)


def _close(a, b):
    return abs(a - b) <= TOL + TOL * max(abs(a), abs(b))


def _at_least(a, b):
    return a >= b or _close(a, b)


def _bit(value):
    if _number(value):
        if _close(value, 0):
            return 0
        if _close(value, 1):
            return 1
    return None


def _count(data, field):
    value = data.get(field)
    return value if type(value) is int and value >= 0 else None


def check_objects(data):
    errors = []
    n = _count(data, 'num_tests')
    m = _count(data, 'num_machines')
    r = _count(data, 'num_resources')
    for field, count in [('num_tests', n), ('num_machines', m), ('num_resources', r)]:
        if count is None:
            errors.append(f'{field} must give a nonnegative integer entity count.')

    fields = [('eligible_machines', 'machine eligibility list', n, m),
              ('required_resources', 'resource request', n, r),
              ('resource_capacities', 'global resource', r, None)]
    for field, kind, expected, limit in fields:
        rows = data.get(field)
        if not _sequence(rows):
            if expected is None or expected == 0:
                errors.append(f'{field} must be a list.')
            rows = ()
        size = len(rows) if expected is None else expected
        for i in range(max(size, len(rows))):
            label = f'{kind} {i + 1}'
            if i >= size:
                errors.append(f'{label} has no corresponding declared entity.')
            elif i >= len(rows):
                errors.append(f'{label} is missing from {field}.')
            elif field == 'resource_capacities':
                if not _number(rows[i]) or not _close(rows[i], 1):
                    errors.append(f'{label} must have capacity 1.')
            else:
                row = rows[i]
                if not _sequence(row):
                    errors.append(f'{label} must be a list of IDs.')
                elif limit is None:
                    errors.append(f'{label} cannot be checked without its entity count.')
                elif any(type(v) is not int or not 1 <= v <= limit for v in row):
                    errors.append(f'{label} contains an ID outside its declared domain.')
                elif len(set(row)) != len(row):
                    errors.append(f'{label} contains a repeated ID.')
    return errors


def _domains(data):
    machines = frozenset(range(1, data['num_machines'] + 1))
    eligible = [frozenset(row) if row else machines for row in data['eligible_machines']]
    requested = [frozenset(row) for row in data['required_resources']]
    return eligible, requested


def _pairs(eligible, requested):
    for i in range(len(eligible)):
        for j in range(i + 1, len(eligible)):
            common_resources = requested[i] & requested[j]
            if common_resources or not eligible[i].isdisjoint(eligible[j]):
                yield i, j, common_resources


def _span(starts, durations):
    if not starts:
        return 0.0
    origin = min(starts)
    return float(max((s - origin) + d for s, d in zip(starts, durations)))


def solution_objective(data, solution):
    return _span(solution['start_times'], data['test_durations'])


def _vector(solution, field, length, errors):
    values = solution.get(field)
    if not _sequence(values):
        errors.append(f'{field} must be a list with {length} entries.')
        return [None] * length
    if len(values) != length:
        errors.append(f'{field} requires {length} entries and contains {len(values)}.')
    return list(values[:length]) + [None] * max(0, length - len(values))


def check_solution(data, solution):
    errors = check_objects(data)
    if errors:
        return errors
    n = data['num_tests']
    m = data['num_machines']
    durations = data.get('test_durations')
    if not _sequence(durations) or len(durations) != n:
        return ['Every declared test needs a duration.']
    for i, duration in enumerate(durations):
        if not _number(duration) or duration < 0:
            errors.append(f'Test {i + 1} lacks a finite nonnegative duration.')
    if errors:
        return errors
    if not isinstance(solution, dict):
        return ['The solution must be a mapping of schedule fields.']

    eligible, requested = _domains(data)
    assignments = _vector(solution, 'machine_assignment', n, errors)
    starts = _vector(solution, 'start_times', n, errors)
    machines = [None] * n
    for i, row in enumerate(assignments):
        label = f'Test {i + 1}'
        if not _number(starts[i]):
            errors.append(f'{label} needs a finite start time.')
        elif not _at_least(starts[i], 0):
            errors.append(f'{label} starts before time zero.')
        if not _sequence(row) or len(row) != m:
            errors.append(f'{label} needs one assignment entry per machine.')
            continue
        bits = [_bit(v) for v in row]
        if None in bits:
            errors.append(f'{label} has a nonbinary machine assignment.')
        selected = [k for k, bit in enumerate(bits, 1) if bit == 1]
        if len(selected) != 1 or (all(_number(v) for v in row) and not _close(math.fsum(row), 1)):
            errors.append(f'{label} must be assigned to exactly one machine.')
        if any(k not in eligible[i] for k in selected):
            errors.append(f'{label} uses an ineligible machine.')
        if len(selected) == 1:
            machines[i] = selected[0]

    pairs = list(_pairs(eligible, requested))
    order = _vector(solution, 'precedes', len(pairs), errors)
    for k, (i, j, common) in enumerate(pairs):
        bit = _bit(order[k])
        label = f'Tests {i + 1} and {j + 1}'
        if bit is None:
            errors.append(f'{label} need a binary precedence entry.')
        same_machine = machines[i] is not None and machines[i] == machines[j]
        if not (same_machine or common) or not (_number(starts[i]) and _number(starts[j])):
            continue
        gap = starts[j] - starts[i]
        i_first = _at_least(gap, durations[i])
        j_first = _at_least(-gap, durations[j])
        if not (i_first or j_first):
            if same_machine:
                errors.append(f'{label} overlap on machine {machines[i]}.')
            for resource in sorted(common):
                errors.append(f'{label} overlap while holding resource {resource}.')
        elif (bit == 1 and not i_first) or (bit == 0 and not j_first):
            errors.append(f'{label} have a precedence entry opposite to their execution order.')

    span = solution.get('makespan')
    if not _number(span) or not _at_least(span, 0):
        errors.append('The reported makespan must be finite and nonnegative.')
    elif all(_number(s) for s in starts) and not _close(span, _span(starts, durations)):
        errors.append('The reported makespan differs from the latest finish minus the earliest start.')
    return errors


def random_solutions(data, seed, count):
    if count <= 0:
        return []
    rng = random.Random(seed)
    n = data['num_tests']
    m = data['num_machines']
    durations = data['test_durations']
    eligible, requested = _domains(data)
    choices = [sorted(row) for row in eligible]
    pairs = list(_pairs(eligible, requested))
    results = []
    for sample in range(count if n else 1):
        order = list(range(n))
        rng.shuffle(order)
        origin = 0 if sample == 0 else sample + rng.random()
        machine_free = [origin] * (m + 1)
        resource_free = [origin] * (data['num_resources'] + 1)
        starts = [origin] * n
        machines = [0] * n
        rank = [0] * n
        for position, i in enumerate(order):
            ready = max((resource_free[r] for r in requested[i]), default=origin)
            boards = choices[i]
            if rng.random() < 0.75:
                earliest = min(max(ready, machine_free[b]) for b in boards)
                boards = [b for b in boards if max(ready, machine_free[b]) == earliest]
            board = rng.choice(boards)
            start = max(ready, machine_free[board])
            if position and rng.random() < 0.2:
                start += rng.randint(1, 5)
            starts[i] = start
            machines[i] = board
            rank[i] = position
            finish = start + durations[i]
            machine_free[board] = finish
            for r in requested[i]:
                resource_free[r] = finish
        precedence = [int(rank[i] < rank[j]) if common or machines[i] == machines[j]
                      else rng.randrange(2) for i, j, common in pairs]
        results.append({
            'machine_assignment': [[int(k == b) for k in range(1, m + 1)] for b in machines],
            'start_times': starts,
            'precedes': precedence,
            'makespan': _span(starts, durations)
        })
    return results