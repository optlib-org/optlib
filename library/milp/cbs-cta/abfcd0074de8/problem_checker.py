import math
import random


OBJECTIVE_SENSE = 'minimize'
TOL = 1e-7


def _sequence(value):
    return isinstance(value, (list, tuple))


def _key(value):
    if _sequence(value):
        return tuple(_key(part) for part in value)
    return value


def _number(value, bound=False):
    if not isinstance(value, (int, float)):
        return None
    try:
        value = float(value)
    except OverflowError:
        return None
    if math.isnan(value) or (not bound and not math.isfinite(value)):
        return None
    return value


def _at(vector, index, bound=False):
    if _sequence(vector) and index < len(vector):
        return _number(vector[index], bound)
    return None


def _sparse(row, n):
    if not _sequence(row):
        return None
    terms = {}
    for entry in row:
        if not _sequence(entry) or len(entry) != 2:
            return None
        i, coefficient = entry
        coefficient = _number(coefficient)
        if type(i) is not int or not 0 <= i < n or coefficient is None:
            return None
        terms[i] = terms.get(i, 0.0) + coefficient
    return {i: c for i, c in terms.items() if c != 0.0}


def _table_checks(data, values, label):
    errors = []
    cells = data.get('cells')
    if not _sequence(cells):
        return [f'{label} cannot be checked because the cell identifiers are missing.']
    n = len(cells)
    if not _sequence(values) or len(values) != n:
        errors.append(f'{label} must contain exactly {n} cell values.')
    numbers = [_at(values, i) for i in range(n)]
    for i, value in enumerate(numbers):
        lower = _at(data.get('lower_bounds'), i, True)
        upper = _at(data.get('upper_bounds'), i, True)
        if value is None or lower is None or upper is None:
            errors.append(f'{label}, cell {cells[i]!r}: the bound condition requires a finite cell value and both bounds.')
        elif value < lower - TOL or value > upper + TOL:
            errors.append(f'{label}, cell {cells[i]!r}: {value} is outside [{lower}, {upper}].')
    rows = data.get('relations')
    rhs = data.get('relation_rhs')
    if not _sequence(rows):
        errors.append(f'{label}: the table equations are missing or malformed.')
        return errors
    if _sequence(rhs) and len(rhs) > len(rows):
        errors.append(f'{label}: some right-hand sides have no corresponding table equation.')
    for j, row in enumerate(rows):
        terms = _sparse(row, n)
        target = _at(rhs, j)
        if terms is None or target is None or any(numbers[i] is None for i in terms):
            errors.append(f'{label}, relation {j}: the equation requires valid cell references, values, coefficients and a right-hand side.')
            continue
        try:
            residual = math.fsum([c * numbers[i] for i, c in terms.items()] + [-target])
        except (ValueError, OverflowError):
            residual = math.inf
        if not math.isfinite(residual) or abs(residual) > TOL:
            errors.append(f'{label}, relation {j}: the signed sum differs from {target} by {residual}.')
    return errors


def check_solution(data, solution):
    if not isinstance(solution, dict):
        return ['The solution must contain released_values and protection_directions.']
    values = solution.get('released_values')
    errors = _table_checks(data, values, 'Released table')
    cells = data.get('cells')
    sensitive = data.get('sensitive_cells')
    directions = solution.get('protection_directions')
    if not _sequence(sensitive):
        return errors + ['The sensitive-cell identifiers are missing or malformed.']
    if not _sequence(directions) or len(directions) != len(sensitive):
        errors.append(f'Expected exactly {len(sensitive)} protection directions.')
    if not _sequence(cells):
        return errors
    positions = {_key(cell): i for i, cell in enumerate(cells)}
    for k, cell in enumerate(sensitive):
        direction = _at(directions, k)
        if direction not in (0, 1):
            errors.append(f'Sensitive cell {cell!r}: direction {k} must be binary.')
            continue
        i = positions.get(_key(cell))
        if i is None:
            errors.append(f'Sensitive cell {cell!r}: its identifier is absent from the table.')
            continue
        original = _at(data.get('original_values'), i)
        value = _at(values, i)
        field = 'upper_protection_levels' if direction else 'lower_protection_levels'
        level = _at(data.get(field), k)
        if original is None or value is None or level is None:
            errors.append(f'Sensitive cell {cell!r}: its selected protection condition lacks a value or level.')
            continue
        movement = value - original if direction else original - value
        if movement < level - TOL:
            sense = 'increase' if direction else 'decrease'
            errors.append(f'Sensitive cell {cell!r}: the selected {sense} is {movement}, below the required {level}.')
    return errors


def solution_objective(data, solution):
    n = len(data['cells'])
    vectors = (solution['released_values'], data['original_values'], data['cell_weights'])
    if any(not _sequence(v) or len(v) != n for v in vectors):
        raise ValueError('The objective requires one release, original value and weight per cell.')
    costs = []
    for i in range(n):
        value, original, weight = (_at(v, i) for v in vectors)
        if value is None or original is None or weight is None:
            raise ValueError(f'The objective has a missing or nonfinite input at cell {i}.')
        costs.append(weight * abs(value - original))
    return math.fsum(costs)


def _geography(cells):
    # The supplied hierarchical identifiers give each cell a geographic and an industry extent.
    ids = []
    paths = set()
    industries = set()
    for cell in cells:
        if not _sequence(cell) or len(cell) != 2:
            return None
        path, industry = cell
        if not _sequence(path) or not isinstance(industry, str) or any(type(p) is not int for p in path):
            return None
        path = tuple(path)
        ids.append((path, industry))
        paths.update(path[:k] for k in range(len(path) + 1))
        if industry != 'TOTAL':
            industries.add(industry)
    if not industries:
        return None
    leaf_counts = {path: 0 for path in paths}
    for path in sorted(paths, key=len, reverse=True):
        leaf_counts[path] = max(1, leaf_counts[path])
        if path:
            leaf_counts[path[:-1]] += leaf_counts[path]
    return ids, leaf_counts, len(industries)


def _covers(layout, marginal, contributors):
    ids, leaf_counts, industry_count = layout
    parent, category = ids[marginal]
    occupied = {}
    covered = 0
    # An ancestor precedes its descendants in tuple order. For each contributor,
    # look for a previously covered geographic ancestor with overlapping industries.
    for path, industry in sorted(ids[i] for i in contributors):
        if path[:len(parent)] != parent or (category != 'TOTAL' and industry != category):
            return False
        for k in range(len(parent), len(path) + 1):
            previous = occupied.get(path[:k])
            if previous and (industry == 'TOTAL' or 'TOTAL' in previous or industry in previous):
                return False
        occupied.setdefault(path, set()).add(industry)
        covered += leaf_counts[path] * (industry_count if industry == 'TOTAL' else 1)
    return covered == leaf_counts[parent] * (industry_count if category == 'TOTAL' else 1)


def check_objects(data):
    errors = _table_checks(data, data.get('original_values'), 'Original statistical table')
    cells = data.get('cells')
    rows = data.get('relations')
    if not _sequence(rows):
        return errors + ['Additivity relations cannot be inspected because the relation rows are missing or malformed.']
    layout = _geography(cells) if _sequence(cells) else None
    for j, row in enumerate(rows):
        terms = _sparse(row, len(cells)) if _sequence(cells) else None
        if terms is None:
            errors.append(f'Additivity relation {j}: its contributing cells, marginal or coefficients cannot be identified.')
            continue
        contributors = [i for i, c in terms.items() if c == 1]
        margins = [i for i, c in terms.items() if c == -1]
        reason = None
        if len(margins) != 1 or not contributors or len(terms) != len(contributors) + 1:
            reason = 'expected contributors with coefficient +1 and exactly one marginal with coefficient -1'
        elif _at(data.get('relation_rhs'), j) != 0:
            reason = 'a sum equal to its marginal requires a zero right-hand side'
        elif layout is not None and not _covers(layout, margins[0], contributors):
            reason = f'the contributing cells do not partition marginal {cells[margins[0]]!r}'
        if reason is not None:
            errors.append(f'Additivity relation {j}: {reason}.')
    return errors


def _aggregation_order(rows):
    # One defining row per marginal suffices to construct a trial movement.
    # All equations, including alternative definitions, are checked on the release.
    definitions = {}
    for row in rows:
        margins = [i for i, c in row.items() if c == -1]
        parts = [i for i, c in row.items() if c == 1]
        if len(margins) == 1 and parts and len(parts) + 1 == len(row):
            definitions.setdefault(margins[0], parts)
    waiting = {}
    parents = {}
    for margin, parts in definitions.items():
        waiting[margin] = 0
        for i in parts:
            if i in definitions:
                waiting[margin] += 1
                parents.setdefault(i, []).append(margin)
    ready = [i for i in definitions if waiting[i] == 0]
    order = []
    while ready:
        i = ready.pop()
        order.append((i, definitions[i]))
        for parent in parents.get(i, ()):
            waiting[parent] -= 1
            if waiting[parent] == 0:
                ready.append(parent)
    return order


def _ray_release(a, lower, upper, sensitive, down, up, movement, rng):
    # Intersect a ray from the original table with bounds and protection intervals.
    start, stop = 0.0, math.inf
    for i, delta in enumerate(movement):
        if delta:
            first = (lower[i] - a[i]) / delta
            last = (upper[i] - a[i]) / delta
            start = max(start, min(first, last))
            stop = min(stop, max(first, last))
        elif not lower[i] <= a[i] <= upper[i]:
            return None
    for k, i in enumerate(sensitive):
        delta = movement[i]
        if delta > 0:
            start = max(start, up[k] / delta)
        elif delta < 0:
            start = max(start, down[k] / -delta)
        elif min(up[k], down[k]) > 0:
            return None
    if stop < start or not math.isfinite(start):
        return None
    if not math.isfinite(stop):
        stop = start + max(1.0, start)
    step = rng.uniform(start, stop)
    return [original + step * delta for original, delta in zip(a, movement)]


def _box_trial(a, lower, upper, sensitive, down, up, rows, rhs, rng, sweeps):
    # Choose feasible local directions, then alternate projections onto the
    # equations and the resulting box. This also permits fixed marginal cells.
    lo, hi = list(lower), list(upper)
    for k, i in enumerate(sensitive):
        low_end = min(hi[i], a[i] - down[k])
        high_start = max(lo[i], a[i] + up[k])
        choices = []
        if lo[i] <= low_end:
            choices.append(0)
        if high_start <= hi[i]:
            choices.append(1)
        if not choices:
            return None
        if rng.choice(choices):
            lo[i] = high_start
        else:
            hi[i] = low_end
    point = []
    for i, original in enumerate(a):
        center = min(hi[i], max(lo[i], original))
        width = max(1.0, abs(original), abs(center - original))
        point.append(rng.uniform(max(lo[i], center - width), min(hi[i], center + width)))
    norms = [math.fsum(c * c for c in row.values()) for row in rows]
    for sweep in range(sweeps):
        largest = 0.0
        for j, row in enumerate(rows):
            residual = rhs[j] - math.fsum(c * point[i] for i, c in row.items())
            largest = max(largest, abs(residual))
            if norms[j] and residual:
                factor = residual / norms[j]
                for i, c in row.items():
                    point[i] += c * factor
        correction = 0.0
        for i, value in enumerate(point):
            point[i] = max(lo[i], min(hi[i], value))
            correction = max(correction, abs(point[i] - value))
        if largest < TOL * 0.1 and correction < TOL * 0.1:
            break
    return point


def random_solutions(data, seed, count):
    if count <= 0:
        return []
    rng = random.Random(seed)
    cells = data['cells']
    n = len(cells)
    positions = {_key(cell): i for i, cell in enumerate(cells)}
    sensitive = [positions[_key(cell)] for cell in data['sensitive_cells']]
    a = data['original_values']
    lower, upper = data['lower_bounds'], data['upper_bounds']
    down, up = data['lower_protection_levels'], data['upper_protection_levels']
    rows = [_sparse(row, n) for row in data['relations']]
    if any(row is None for row in rows):
        return []
    order = _aggregation_order(rows)
    answers = []
    seen = set()

    def consider(point):
        if point is None:
            return
        directions = []
        for k, i in enumerate(sensitive):
            delta = point[i] - a[i]
            choices = []
            if -delta >= down[k] - TOL:
                choices.append(0)
            if delta >= up[k] - TOL:
                choices.append(1)
            if not choices:
                return
            directions.append(rng.choice(choices))
        key = (tuple(point), tuple(directions))
        if key not in seen:
            solution = {'released_values': list(point), 'protection_directions': directions}
            if not check_solution(data, solution):
                answers.append(solution)
                seen.add(key)

    first_sign = rng.choice((-1, 1))
    for trial in range(max(12, 4 * count)):
        sign = first_sign if trial % 2 == 0 else -first_sign
        mode = (trial // 2) % 3
        if mode == 1:
            movement = [sign * value for value in a]
        else:
            movement = []
            for value in a:
                local_sign = sign if mode == 0 else rng.choice((-1, 1))
                movement.append(local_sign * max(1.0, abs(value)) * rng.uniform(0.75, 1.25))
            for margin, parts in order:
                movement[margin] = math.fsum(movement[i] for i in parts)
        consider(_ray_release(a, lower, upper, sensitive, down, up, movement, rng))
        if len(answers) >= count:
            return answers
    consider(a)
    if len(answers) >= count:
        return answers
    work = max(1, n + sum(len(row) for row in rows))
    sweeps = max(12, min(800, 2000000 // work))
    for trial in range(max(24, 5 * count)):
        consider(_box_trial(a, lower, upper, sensitive, down, up, rows, data['relation_rhs'], rng, sweeps))
        if len(answers) >= count:
            break
    return answers
