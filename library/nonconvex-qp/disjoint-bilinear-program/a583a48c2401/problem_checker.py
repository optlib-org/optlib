import math
import random


OBJECTIVE_SENSE = 'minimize'


def _count(data, key):
    value = data.get(key) if isinstance(data, dict) else None
    if type(value) is not int or value < 0:
        raise ValueError(f'{key} must be a nonnegative integer')
    return value


def _sequence(value, size, label):
    if not isinstance(value, (list, tuple)) or len(value) != size:
        raise ValueError(f'{label} must contain exactly {size} entries')
    return value


def _ratio(value, label):
    if type(value) is int:
        return value, 1
    if isinstance(value, float) and math.isfinite(value):
        return value.as_integer_ratio()
    raise ValueError(f'{label} must be a finite real number')


def _scaled(ratios):
    # Integer and binary floating-point inputs have power-of-two denominators.
    scale = max((den for _, den in ratios), default=1)
    return [num * (scale // den) for num, den in ratios], scale


def _vector(value, size, label):
    entries = _sequence(value, size, label)
    return _scaled([_ratio(v, f'{label}[{i}]') for i, v in enumerate(entries, 1)])


def _block(data, side):
    n = _count(data, 'n_' + side)
    m = _count(data, 'm_' + side)
    field = side + '_rows'
    rows = _sequence(data.get(field), m, field)
    parsed = []
    for r, row in enumerate(rows, 1):
        label = f'{side} row {r}'
        if not isinstance(row, dict):
            raise ValueError(f'{label} must supply coefficients and rhs')
        values = _sequence(row.get('coefficients'), n, label + ' coefficients')
        ratios = [_ratio(v, f'{label} coefficient {i}') for i, v in enumerate(values, 1)]
        ratios.append(_ratio(row.get('rhs'), label + ' rhs'))
        integers, scale = _scaled(ratios)
        parsed.append((integers[:-1], integers[-1], scale))
    return n, parsed


def _above(left, right, denominator):
    # Both sides have the same positive denominator. Apply absolute plus relative tolerance.
    return 1000000 * (left - right) > denominator + max(abs(left), abs(right))


def check_solution(data, solution):
    issues = []
    for side in ('x', 'y'):
        try:
            n, rows = _block(data, side)
            value = solution.get(side) if isinstance(solution, dict) else None
            entries = _sequence(value, n, side)
        except ValueError as exc:
            issues.append(str(exc))
            continue
        ratios = []
        for i, entry in enumerate(entries, 1):
            try:
                num, den = _ratio(entry, f'{side}[{i}]')
            except ValueError as exc:
                issues.append(str(exc))
                continue
            ratios.append((num, den))
            if _above(0, num, den):
                issues.append(f'{side}[{i}] violates nonnegativity')
        if len(ratios) != n:
            continue
        point, scale = _scaled(ratios)
        for r, (coefficients, rhs, row_scale) in enumerate(rows, 1):
            load = sum(a * v for a, v in zip(coefficients, point))
            if _above(load, rhs * scale, row_scale * scale):
                issues.append(f'{side} row {r} exceeds its rhs')
    return issues


def solution_objective(data, solution):
    nx = _count(data, 'n_x')
    ny = _count(data, 'n_y')
    x, sx = _vector(solution['x'], nx, 'x')
    y, sy = _vector(solution['y'], ny, 'y')
    c, sc = _vector(data.get('x_linear_costs'), nx, 'x_linear_costs')
    d, sd = _vector(data.get('y_linear_costs'), ny, 'y_linear_costs')
    terms = [(sum(a * v for a, v in zip(c, x)), sc * sx),
             (sum(a * v for a, v in zip(d, y)), sd * sy)]
    matrix = _sequence(data.get('bilinear_costs'), nx, 'bilinear_costs')
    for i, row in enumerate(matrix):
        coefficients, sr = _vector(row, ny, f'bilinear_costs row {i + 1}')
        terms.append((x[i] * sum(a * v for a, v in zip(coefficients, y)), sx * sr * sy))
    numerators, denominator = _scaled(terms)
    return sum(numerators) / denominator


def _reduce_rows(rows):
    # Remove tautologies and retain the tightest bound for each parallel normal.
    tightest = {}
    for coefficients, rhs in rows:
        divisor = math.gcd(*coefficients)
        if divisor == 0:
            if rhs < 0:
                return None
            continue
        normal = tuple(a // divisor for a in coefficients)
        old = tightest.get(normal)
        if old is None or rhs * old[1] < old[0] * divisor:
            factor = math.gcd(rhs, divisor)
            tightest[normal] = (rhs // factor, divisor // factor)
    return [(tuple(a * den for a in normal), num) for normal, (num, den) in tightest.items()]


def _project(n, inequalities, save_bounds=False):
    # Fourier-Motzkin elimination over integers. A contradictory constant row means emptiness.
    inequalities = list(inequalities)
    for i in range(n):
        normal = [0] * n
        normal[i] = -1
        inequalities.append((normal, 0))
    rows = _reduce_rows(inequalities)
    stages = []
    active = list(range(n))
    while rows is not None and active:
        def pair_count(j):
            positive = sum(a[j] > 0 for a, _ in rows)
            negative = sum(a[j] < 0 for a, _ in rows)
            return positive * negative
        j = min(range(len(active)), key=pair_count)
        if save_bounds:
            stages.append((active[j], j, rows))
        active.pop(j)
        lower, upper, projected = [], [], []
        for a, rhs in rows:
            pivot = a[j]
            rest = a[:j] + a[j + 1:]
            if pivot < 0:
                lower.append((-pivot, rest, rhs))
            elif pivot > 0:
                upper.append((pivot, rest, rhs))
            else:
                projected.append((rest, rhs))
        for p, u, bu in upper:
            for q, l, bl in lower:
                g = math.gcd(p, q)
                up, lo = q // g, p // g
                projected.append((tuple(up * a + lo * b for a, b in zip(u, l)), up * bu + lo * bl))
        rows = _reduce_rows(projected)
    return None if rows is None else stages


def _geometry(n, rows):
    inequalities = [(a, b) for a, b, _ in rows]
    packing = all(all(v >= 0 for v in a) for a, _ in inequalities)
    if any(b < 0 for _, b in inequalities):
        if packing or _project(n, inequalities) is None:
            return 'is empty'
    # Each positive entry of a nonnegative row bounds its coordinate on a nonempty set.
    bounded = [False] * n
    for a, _ in inequalities:
        if all(v >= 0 for v in a):
            for j, v in enumerate(a):
                if v > 0:
                    bounded[j] = True
    if all(bounded):
        return None
    if packing or any(all(a[j] <= 0 for a, _ in inequalities) for j in range(n) if not bounded[j]):
        return 'is unbounded'
    # A nonzero recession direction can be scaled so its coordinate sum is at least one.
    recession = [(a, 0) for a, _ in inequalities]
    recession.append(([-1] * n, -1))
    if _project(n, recession) is not None:
        return 'is unbounded'
    return None


def check_objects(data):
    issues = []
    for side in ('x', 'y'):
        label = f'{side} polytope ({side}_rows)'
        try:
            n, rows = _block(data, side)
        except ValueError as exc:
            issues.append(f'{label} cannot be checked for nonemptiness and boundedness because {exc}')
            continue
        defect = _geometry(n, rows)
        if defect is not None:
            issues.append(f'{label} {defect}')
    return issues


def _packing_point(n, rows, free, rng):
    direction = [0] * n
    if free:
        support = rng.sample(free, rng.randint(1, len(free)))
        for j in support:
            direction[j] = rng.randint(1, 65536)
    limit = None
    for a, b, _ in rows:
        slope = sum(v * t for v, t in zip(a, direction))
        if slope and (limit is None or b * limit[1] < limit[0] * slope):
            limit = (b, slope)
    num, den = limit if limit is not None else (1, 1)
    fraction = rng.randint(1, 65536)
    return [v * num * fraction / (den * 65536) for v in direction]


def _lift(n, stages, rng):
    # Reverse each projection and choose a rational point in the allowed interval.
    values = []
    scale = 1
    for _, j, rows in reversed(stages):
        lower, upper = (0, 1), None
        for a, rhs in rows:
            pivot = a[j]
            if not pivot:
                continue
            rest = a[:j] + a[j + 1:]
            slack = rhs * scale - sum(v * t for v, t in zip(rest, values))
            if pivot < 0:
                num, den = -slack, -pivot
                if num * lower[1] > lower[0] * den:
                    lower = (num, den)
            elif upper is None or slack * upper[1] < upper[0] * pivot:
                upper = (slack, pivot)
        if upper is None:
            upper = (lower[0] + scale * lower[1], lower[1])
        ln, ld = lower
        un, ud = upper
        t = rng.randint(0, 65536)
        num = (65536 - t) * ln * ud + t * un * ld
        den = 65536 * ld * ud
        factor = math.gcd(num, den)
        num, den = num // factor, den // factor
        values = [v * den for v in values]
        values.insert(j, num)
        scale *= den
    return [v / scale for v in values]


def _sampler(data, side):
    n, rows = _block(data, side)
    if all(all(v >= 0 for v in a) for a, _, _ in rows):
        if any(b < 0 for _, b, _ in rows):
            return None
        forced = {j for a, b, _ in rows if b == 0 for j, v in enumerate(a) if v > 0}
        free = [j for j in range(n) if j not in forced]
        return lambda rng: _packing_point(n, rows, free, rng)
    stages = _project(n, [(a, b) for a, b, _ in rows], save_bounds=True)
    if stages is None:
        return None
    return lambda rng: _lift(n, stages, rng)


def random_solutions(data, seed, count):
    if count <= 0:
        return []
    rng = random.Random(seed)
    draw_x = _sampler(data, 'x')
    draw_y = _sampler(data, 'y')
    if draw_x is None or draw_y is None:
        return []
    result, seen = [], set()
    misses = 0
    while len(result) < count and misses < 20:
        point = {'x': draw_x(rng), 'y': draw_y(rng)}
        key = (tuple(point['x']), tuple(point['y']))
        if key in seen or check_solution(data, point):
            misses += 1
            continue
        seen.add(key)
        result.append(point)
        misses = 0
    return result
