import math
import random

OBJECTIVE_SENSE = 'minimize'


def _size(data, key):
    value = data.get(key)
    if type(value) is not int or value < 0:
        raise ValueError(f'{key} must be a nonnegative integer')
    return value


def _real(value):
    return type(value) is int or (isinstance(value, float) and math.isfinite(value))


def _vector(record, key, size):
    values = record.get(key) if isinstance(record, dict) else None
    if not isinstance(values, (list, tuple)) or len(values) != size:
        raise ValueError(f'{key} must contain {size} coordinates')
    if not all(_real(value) for value in values):
        raise ValueError(f'{key} must contain only finite real numbers')
    return list(values)


def _common(ratios):
    denominator = 1
    for _, divisor in ratios:
        denominator = math.lcm(denominator, divisor)
    return [value * (denominator // divisor) for value, divisor in ratios], denominator


def _scaled(values):
    return _common([value.as_integer_ratio() for value in values])


def _rows(data):
    if not isinstance(data, dict):
        raise ValueError('the instance must be a dictionary')
    n, k, m = (_size(data, key) for key in ('n', 'k', 'm'))
    source = data.get('constraint_rows')
    if not isinstance(source, (list, tuple)) or len(source) != m:
        raise ValueError(f'constraint_rows must contain {m} rows')
    rows = []
    for i, row in enumerate(source, 1):
        try:
            coefficients = _vector(row, 'a1', n) + _vector(row, 'a2', k)
            bound = row.get('b')
            if not _real(bound):
                raise ValueError('b must be a finite real number')
        except ValueError as error:
            raise ValueError(f'row {i} is invalid because {error}') from error
        indices = [j for j, value in enumerate(coefficients) if value]
        integers, scale = _scaled([coefficients[j] for j in indices] + [bound])
        rows.append((dict(zip(indices, integers[:-1])), integers[-1], scale))
    return n, k, rows


def _dot(coefficients, values):
    return sum(value * values[j] for j, value in coefficients.items())


def _exceeds(left, right, denominator):
    # Both sides have the same positive denominator. Compare in original units.
    return (left - right) * 1000000 > denominator + max(abs(left), abs(right))


def _row_errors(rows, values, denominator):
    errors = []
    for i, (coefficients, bound, scale) in enumerate(rows, 1):
        if _exceeds(_dot(coefficients, values), bound * denominator, scale * denominator):
            errors.append(f'Constraint row {i} exceeds its upper limit.')
    return errors


def check_solution(data, solution):
    try:
        n, k, rows = _rows(data)
    except ValueError as error:
        return [f'Cannot check the solution because {error}.']
    errors = []
    coordinates = []
    complete = True
    for key, size in (('x', n), ('y', k)):
        try:
            block = _vector(solution, key, size)
        except ValueError as error:
            errors.append(f'{error}.')
            complete = False
            continue
        for j, value in enumerate(block, 1):
            numerator, denominator = value.as_integer_ratio()
            if _exceeds(0, numerator, denominator):
                errors.append(f'{key}[{j}] violates nonnegativity.')
        coordinates.extend(block)
    if complete:
        values, denominator = _scaled(coordinates)
        errors.extend(_row_errors(rows, values, denominator))
    return errors


def solution_objective(data, solution):
    n, k = _size(data, 'n'), _size(data, 'k')
    x = _vector(solution, 'x', n)
    y = _vector(solution, 'y', k)
    centers = _vector(data, 'centers', n)
    curvatures = _vector(data, 'curvatures', n)
    costs = _vector(data, 'linear_costs', k)
    terms = []
    for value, center, curvature in zip(x, centers, curvatures):
        pair, scale = _scaled([value, center])
        a, b = curvature.as_integer_ratio()
        terms.append((-a * (pair[0] - pair[1]) ** 2, 2 * b * scale ** 2))
    for cost, value in zip(costs, y):
        a, b = cost.as_integer_ratio()
        c, d = value.as_integer_ratio()
        terms.append((a * c, b * d))
    numerators, denominator = _common(terms)
    return sum(numerators) / denominator


def _reduce_row(coefficients, bound):
    divisor = abs(bound)
    for value in coefficients.values():
        divisor = math.gcd(divisor, value)
        if divisor == 1:
            break
    if divisor > 1:
        return {j: value // divisor for j, value in coefficients.items()}, bound // divisor
    return coefficients, bound


def _feasible_vertex(rows, dimension):
    # Add slack variables and repair negative basic values by dual simplex.
    # A zero objective makes every basis dual feasible. Bland's index rules
    # resolve degenerate pivots. Integer row operations preserve exact signs.
    tableau = []
    basis = []
    for i, (coefficients, bound) in enumerate(rows):
        basic = dimension + i
        equation = coefficients.copy()
        equation[basic] = 1
        tableau.append((equation, bound))
        basis.append(basic)
    while True:
        leaving = min((i for i, (_, bound) in enumerate(tableau) if bound < 0),
                      key=lambda i: basis[i], default=None)
        if leaving is None:
            ratios = [(0, 1)] * dimension
            for basic, (equation, bound) in zip(basis, tableau):
                if basic < dimension:
                    ratios[basic] = (bound, equation[basic])
            return _common(ratios)
        equation, bound = tableau[leaving]
        entering = min((j for j, value in equation.items() if value < 0), default=None)
        if entering is None:
            return None
        pivot_row = {j: -value for j, value in equation.items()}
        pivot_bound = -bound
        pivot = pivot_row[entering]
        for i, (other, other_bound) in enumerate(tableau):
            factor = other.get(entering, 0)
            if i == leaving or not factor:
                continue
            divisor = math.gcd(pivot, factor)
            multiplier, subtract = pivot // divisor, factor // divisor
            updated = {j: multiplier * value for j, value in other.items()}
            for j, value in pivot_row.items():
                result = updated.get(j, 0) - subtract * value
                if result:
                    updated[j] = result
                else:
                    updated.pop(j, None)
            tableau[i] = _reduce_row(updated, multiplier * other_bound - subtract * pivot_bound)
        tableau[leaving] = (pivot_row, pivot_bound)
        basis[leaving] = entering


def _start(rows, dimension):
    caps = [None] * dimension
    for coefficients, bound in rows:
        if len(coefficients) == 1 and bound >= 0:
            j, a = next(iter(coefficients.items()))
            old = caps[j]
            if a > 0 and (old is None or bound * old[1] < old[0] * a):
                caps[j] = (bound, a)
    midpoint = _common([(0, 1) if cap is None else (cap[0], 2 * cap[1]) for cap in caps])
    values, scale = midpoint
    if all(_dot(a, values) <= b * scale for a, b in rows):
        return midpoint
    if all(b >= 0 for _, b in rows):
        return [0] * dimension, 1
    return _feasible_vertex(rows, dimension)


def check_objects(data):
    try:
        n, k, parsed = _rows(data)
    except ValueError as error:
        return [f'Feasible polytope in constraint_rows cannot be checked for nonemptiness and boundedness because {error}.']
    dimension = n + k
    rows = [(a, b) for a, b, _ in parsed]
    if _start(rows, dimension) is None:
        return ['Feasible polytope in constraint_rows is empty.']
    # Each positive term in a nonnegative row is individually bounded above.
    covered = set()
    for coefficients, _ in rows:
        if all(value > 0 for value in coefficients.values()):
            covered.update(coefficients)
    if len(covered) < dimension:
        # A nonzero nonnegative recession direction can be scaled to sum to one or more.
        cone = [(a, 0) for a, _ in rows]
        cone.append(({j: -1 for j in range(dimension)}, -1))
        if _feasible_vertex(cone, dimension) is not None:
            return ['Feasible polytope in constraint_rows is unbounded.']
    return []


def _ray_end(rows, point, direction):
    values, scale = point
    if not any(direction):
        return None
    limits = [(v, -d) for v, d in zip(values, direction) if d < 0]
    for coefficients, bound in rows:
        slope = _dot(coefficients, direction)
        if slope > 0:
            limits.append((bound * scale - _dot(coefficients, values), slope))
    step = None
    for a, b in limits:
        if a == 0:
            return None
        if step is None or a * step[1] < step[0] * b:
            step = (a, b)
    a, b = step if step is not None else (scale, 1)
    return [b * v + a * d for v, d in zip(values, direction)], scale * b


def _other_point(rows, vertex):
    # At a vertex, every different feasible point opens at least one tight
    # inequality or zero coordinate. In homogeneous coordinates (u,t),
    # require their combined slack to be at least one and recover u/t.
    values, denominator = vertex
    dimension = len(values)
    separating = {j: -1 for j, value in enumerate(values) if value == 0}
    lifted = []
    for coefficients, bound in rows:
        row = coefficients.copy()
        if bound:
            row[dimension] = -bound
        lifted.append((row, 0))
        if _dot(coefficients, values) == bound * denominator:
            for j, value in row.items():
                separating[j] = separating.get(j, 0) + value
    lifted.append(({dimension: -1}, -1))
    lifted.append(({j: value for j, value in separating.items() if value}, -1))
    other = _feasible_vertex(lifted, dimension + 1)
    if other is None:
        return None
    homogeneous, _ = other
    return homogeneous[:-1], homogeneous[-1]


def _mix(first, second, rng):
    left, a = first
    right, b = second
    total = 2 ** 53
    weight = rng.randrange(1, total)
    return ([(total - weight) * b * x + weight * a * y for x, y in zip(left, right)],
            total * a * b)


def random_solutions(data, seed, count):
    if count <= 0:
        return []
    n, k, parsed = _rows(data)
    dimension = n + k
    rows = [(a, b) for a, b, _ in parsed]
    start = _start(rows, dimension)
    if start is None:
        return []
    rng = random.Random(seed)
    results = []
    seen = set()

    def record(point):
        values, denominator = point
        try:
            coordinates = tuple(value / denominator for value in values)
        except OverflowError:
            return
        if coordinates in seen or any(value < 0 for value in coordinates):
            return
        rounded, scale = _scaled(coordinates)
        if not _row_errors(parsed, rounded, scale):
            seen.add(coordinates)
            results.append({'x': list(coordinates[:n]), 'y': list(coordinates[n:])})

    misses = 0
    while dimension and len(results) < count and misses < 12:
        direction = [rng.randint(0 if v == 0 else -64, 64) for v in start[0]]
        endpoint = _ray_end(rows, start, direction)
        before = len(results)
        if endpoint is not None:
            record(_mix(start, endpoint, rng))
        misses = misses + 1 if len(results) == before else 0
    if len(results) < count:
        record(start)
    if dimension and len(results) < count:
        vertex = _feasible_vertex(rows, dimension)
        other = _other_point(rows, vertex)
        if other is not None:
            for _ in range(2 * count + 8):
                if len(results) == count:
                    break
                record(_mix(vertex, other, rng))
            for point in (vertex, other):
                if len(results) < count:
                    record(point)
    return results
