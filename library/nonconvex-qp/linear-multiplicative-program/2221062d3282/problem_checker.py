import math
import random
import numpy as np

OBJECTIVE_SENSE = 'minimize'


def _size(value):
    if isinstance(value, (bool, np.bool_)) or not isinstance(value, (int, np.integer)) or value < 0:
        raise ValueError('Expected a nonnegative integer dimension.')
    return int(value)


def _sequence(value):
    return isinstance(value, (list, tuple)) or (isinstance(value, np.ndarray) and value.ndim > 0)


def _vector(value, length):
    if not _sequence(value) or len(value) != length:
        raise ValueError(f'Expected a vector of length {length}.')
    return list(value)


def _ratio(value):
    if isinstance(value, (bool, np.bool_)):
        raise ValueError('Expected a finite real number.')
    if isinstance(value, (int, np.integer)):
        return int(value), 1
    if isinstance(value, (float, np.floating)) and np.isfinite(value):
        return value.as_integer_ratio()
    raise ValueError('Expected a finite real number.')


def _common(pairs):
    denominator = 1
    for _, divisor in pairs:
        denominator = denominator // math.gcd(denominator, divisor) * divisor
    return [num * (denominator // divisor) for num, divisor in pairs], denominator


def _dyadic(values):
    return _common([_ratio(value) for value in values])


def _geometry(data):
    n = _size(data['n'])
    m = _size(data['m'])
    matrix = _vector(data['asi'], m)
    bounds = _vector(data['b_s'], m)
    rows = []
    units = []
    for row, bound in zip(matrix, bounds):
        coefficients, unit = _dyadic(_vector(row, n) + [bound])
        rows.append(coefficients)
        units.append(unit)
    return n, rows, units


def _factor(data, j, n):
    coefficients = data['c_j']
    offsets = data['d_j']
    if not _sequence(coefficients) or not _sequence(offsets):
        raise ValueError('Expected indexed factor data.')
    return _dyadic(_vector(coefficients[j], n) + [offsets[j]])


def _dot(row, point):
    return sum(a * x for a, x in zip(row, point))


def _exceeds(left, right, unit):
    return (left - right) * 1000000 > unit + max(abs(left), abs(right))


def _violations(rows, units, point, denominator):
    errors = []
    for i, value in enumerate(point):
        if _exceeds(0, value, denominator):
            errors.append(f'Coordinate x[{i}] violates its nonnegative lower bound.')
    for s, (row, unit) in enumerate(zip(rows, units)):
        if _exceeds(_dot(row, point), row[-1] * denominator, unit * denominator):
            errors.append(f'Inequality row {s + 1} exceeds its upper bound.')
    return errors


def check_solution(data, solution):
    try:
        n, rows, units = _geometry(data)
    except (KeyError, IndexError, TypeError, ValueError) as error:
        return [f'The input polytope cannot be checked. {error}']
    try:
        coordinates = _vector(solution['x'], n)
    except (KeyError, TypeError, ValueError):
        return [f'The solution must contain a real vector x of length {n}.']
    errors = []
    pairs = []
    for i, value in enumerate(coordinates):
        try:
            pairs.append(_ratio(value))
        except ValueError:
            errors.append(f'Coordinate x[{i}] must be a finite real number.')
    if errors:
        return errors
    point, denominator = _common(pairs)
    return _violations(rows, units, point, denominator)


def solution_objective(data, solution):
    n = _size(data['n'])
    point, denominator = _dyadic(_vector(solution['x'], n))
    numerator = 1
    divisor = 1
    for j in range(2):
        factor, unit = _factor(data, j, n)
        numerator *= _dot(factor, point) + factor[-1] * denominator
        divisor *= unit * denominator
    try:
        return numerator / divisor
    except OverflowError:
        return math.inf if numerator > 0 else -math.inf


def _basic_point(rows, n):
    # Each dictionary row represents scale * basic + coefficients * nonbasic = rhs.
    # All variables, including the initial slacks, have lower bound zero.
    table = [row.copy() for row in rows]
    basic = list(range(n, n + len(rows)))
    nonbasic = list(range(n))
    scales = [1] * len(rows)
    while True:
        leaving = min((i for i, row in enumerate(table) if row[-1] < 0), key=lambda i: basic[i], default=None)
        if leaving is None:
            point = [(0, 1)] * n
            for i, variable in enumerate(basic):
                if variable < n:
                    point[variable] = (table[i][-1], scales[i])
            return point
        row = table[leaving]
        entering = min((k for k in range(n) if row[k] < 0), key=lambda k: nonbasic[k], default=None)
        if entering is None:
            return None
        # With zero objective all eligible entering columns tie. Bland's rule
        # on both variable labels handles degenerate dictionaries.
        pivot = -row[entering]
        replacement = [-v for v in row]
        replacement[entering] = -scales[leaving]
        for i, other in enumerate(table):
            if i == leaving or other[entering] == 0:
                continue
            multiplier = other[entering]
            common = math.gcd(pivot, multiplier)
            left = pivot // common
            right = multiplier // common
            updated = [left * a - right * b for a, b in zip(other, replacement)]
            updated[entering] = -right * replacement[entering]
            scale = left * scales[i]
            divisor = scale
            for value in updated:
                divisor = math.gcd(divisor, value)
                if divisor == 1:
                    break
            table[i] = [value // divisor for value in updated] if divisor > 1 else updated
            scales[i] = scale // divisor
        table[leaving] = replacement
        scales[leaving] = pivot
        basic[leaving], nonbasic[entering] = nonbasic[entering], basic[leaving]


def _interior(rows, n):
    active = []
    for row in rows:
        if any(row[:-1]):
            active.append(row)
        elif row[-1] < 0:
            return None
    if all(sum(row[:-1]) < row[-1] for row in active):
        return [1] * n, 1
    # A strict point exists exactly when z = t*x has z_i >= 1,
    # t >= 1, and A*z <= b*t - 1 for each nonconstant scaled row.
    # Substitute z = w + 1 and t = v + 1 to use nonnegative variables.
    lifted = [row[:-1] + [-row[-1], row[-1] - sum(row[:-1]) - 1] for row in active]
    point = _basic_point(lifted, n + 1)
    if point is None:
        return None
    values, unit = _common(point)
    return [value + unit for value in values[:-1]], values[-1] + unit


def _bounded(rows, n):
    if n == 0 or any(all(a > 0 for a in row[:-1]) for row in rows):
        return True
    # A nonzero nonnegative recession direction can be scaled to sum to at least one.
    recession = [row[:-1] + [0] for row in rows]
    recession.append([-1] * n + [-1])
    return _basic_point(recession, n) is None


def check_objects(data):
    errors = []
    try:
        n, rows, _ = _geometry(data)
    except (KeyError, IndexError, TypeError, ValueError) as error:
        return [f'Feasible polytope geometry cannot be checked. {error}'] + [f'Affine factor {j} has no verifiable positive minimum because the domain data are incomplete.' for j in (1, 2)]
    record = data.get('polytope')
    described = isinstance(record, dict) and record.get('matrix') == 'asi' and record.get('upper_bounds') == 'b_s'
    if described:
        try:
            described = _ratio(record.get('lower_bound'))[0] == 0
        except ValueError:
            described = False
    if not described:
        errors.append('Feasible polytope is missing its defining matrix, upper bounds, or zero coordinate lower bound in its record.')
    interior = _interior(rows, n)
    nonempty = interior is not None or _basic_point(rows, n) is not None
    if not nonempty:
        errors.append('Feasible polytope is empty.')
    else:
        if interior is None:
            errors.append(f'Feasible polytope has dimension less than {n}.')
        if not _bounded(rows, n):
            errors.append('Feasible polytope is unbounded.')
    records = data.get('affine_factors')
    records = records if _sequence(records) else []
    for j in range(2):
        name = f'Affine factor {j + 1}'
        record = records[j] if j < len(records) else None
        if not isinstance(record, dict) or record.get('coefficients') != f'/c_j/{j}' or record.get('offset') != f'/d_j/{j}':
            errors.append(f'{name} has no verifiable positive minimum because its coefficient or offset reference is missing or mismatched.')
            continue
        try:
            factor, _ = _factor(data, j, n)
        except (KeyError, IndexError, TypeError, ValueError):
            errors.append(f'{name} has no verifiable positive minimum because its coefficients or offset are missing or invalid.')
            continue
        if not nonempty:
            errors.append(f'{name} has no minimum on the empty domain.')
        elif factor[-1] > 0 and all(a >= 0 for a in factor[:-1]):
            continue
        elif _basic_point(rows + [factor[:-1] + [-factor[-1]]], n) is not None:
            errors.append(f'{name} takes a nonpositive value on the feasible polytope.')
    for j in range(2, len(records)):
        errors.append(f'Affine factor record {j + 1} is outside the required ordered pair.')
    return errors


def _ray_limit(rows, point, denominator, direction):
    # Measure the step in units of 1 / denominator. Keep the tightest ratio.
    limit = None
    for value, step in zip(point, direction):
        if step < 0 and (limit is None or value * limit[1] < -step * limit[0]):
            limit = (value, -step)
    for row in rows:
        slope = _dot(row, direction)
        if slope > 0:
            slack = row[-1] * denominator - _dot(row, point)
            if limit is None or slack * limit[1] < slope * limit[0]:
                limit = (slack, slope)
    return limit


def random_solutions(data, seed, count):
    if count <= 0:
        return []
    n, rows, units = _geometry(data)
    center = _interior(rows, n)
    if center is None:
        feasible = _basic_point(rows, n)
        if feasible is None:
            return []
        center = _common(feasible)
    point, denominator = center
    rng = random.Random(seed)
    results = []
    seen = set()
    for attempt in range(12 * count + 12):
        if n == 0:
            return [{'x': []}]
        if attempt % 3 == 0:
            direction = [0] * n
            direction[rng.randrange(n)] = rng.choice((-1, 1))
        else:
            direction = [rng.randint(-1024, 1024) for _ in range(n)]
        if not any(direction):
            continue
        limit = _ray_limit(rows, point, denominator, direction)
        distance, divisor = limit if limit is not None else (denominator, 1)
        fraction = rng.randrange(1, 16777217)
        step = distance * fraction
        scale = divisor * 16777216
        try:
            candidate = [(value * scale + step * delta) / (denominator * scale) for value, delta in zip(point, direction)]
        except OverflowError:
            continue
        key = tuple(candidate)
        if key in seen:
            continue
        rounded, unit = _dyadic(candidate)
        if not _violations(rows, units, rounded, unit):
            results.append({'x': candidate})
            seen.add(key)
            if len(results) == count:
                break
    if not results:
        candidate = [value / denominator for value in point]
        rounded, unit = _dyadic(candidate)
        if not _violations(rows, units, rounded, unit):
            results.append({'x': candidate})
    return results
