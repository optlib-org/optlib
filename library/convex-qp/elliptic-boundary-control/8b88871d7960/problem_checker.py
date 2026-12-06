import math
import random
import numpy as np

OBJECTIVE_SENSE = 'minimize'
ABS_TOL = 1e-6
REL_TOL = 1e-6


def _integer(value):
    return isinstance(value, (int, np.integer)) and not isinstance(value, (bool, np.bool_))


def _central_limits(m):
    return (m + 3) // 4, (3 * m) // 4


def _tolerance(left, right):
    return ABS_TOL + REL_TOL * np.maximum(np.abs(left), np.abs(right))


def _unequal(left, right):
    return np.abs(left - right) > _tolerance(left, right)


def _above(left, right):
    return left - right > _tolerance(left, right)


def _array(solution, name, shape, errors):
    try:
        values = np.asarray(solution[name])
        if values.shape != shape:
            errors.append(f'{name} must have shape {shape}, received {values.shape}.')
            return None
        if values.dtype.kind not in 'iuf':
            errors.append(f'{name} must contain real numbers.')
            return None
        return values.astype(float, copy=False)
    except (KeyError, IndexError, TypeError, ValueError, OverflowError):
        errors.append(f'{name} must be a numeric array of shape {shape}.')
        return None


def _report(errors, mask, condition, offsets):
    for index in zip(*np.nonzero(mask)):
        location = tuple(int(k) + offset for k, offset in zip(index, offsets))
        errors.append(f'{condition} at {location}.')


def check_solution(data, solution):
    n = int(data['n'])
    m = n + 1
    h = 1.0 / m
    errors = []
    x = _array(solution, 'state', (m + 1, m + 1), errors)
    u = _array(solution, 'control', (n,), errors)
    if u is not None:
        _report(errors, ~np.isfinite(u), 'Nonfinite control', (1,))
        _report(errors, _above(0.0, u), 'Control is below 0', (1,))
        _report(errors, _above(u, 10.0), 'Control exceeds 10', (1,))
    if x is None:
        return errors
    _report(errors, ~np.isfinite(x), 'Nonfinite state', (0, 0))
    first, last = _central_limits(m)
    upper = np.full(x.shape, 10.0)
    upper[first:last + 1, first:last + 1] = 3.15
    _report(errors, _above(0.0, x), 'State is below 0', (0, 0))
    _report(errors, _above(x, upper), 'State exceeds its pointwise upper bound', (0, 0))
    for i in (0, m):
        for j, prescribed in ((0, 0.0), (m, 10.0)):
            if _unequal(x[i, j], prescribed):
                errors.append(f'Corner ({i}, {j}) must equal {prescribed}.')
    interior = x[1:m, 1:m]
    with np.errstate(over='ignore', invalid='ignore'):
        neighbors = x[:n, 1:m] + x[2:, 1:m] + x[1:m, :n] + x[1:m, 2:]
        residual = 4.0 * interior - neighbors
        _report(errors, _unequal(residual, data['g'] * h * h), 'Five-point equation fails', (1, 1))
        _report(errors, _unequal(x[1:m, 0], x[1:m, 1]), 'Bottom Neumann equation fails at horizontal index', (1,))
        for edge, adjacent, name in ((0, 1, 'Left'), (m, n, 'Right')):
            side = x[edge, 1:m]
            _report(errors, _unequal(side - x[adjacent, 1:m], h * (side - data['t'])), f'{name} Robin equation fails at vertical index', (1,))
        if u is not None:
            _report(errors, _unequal(x[1:m, m], u), 'Top state differs from control at horizontal index', (1,))
    return errors


def solution_objective(data, solution):
    n = int(data['n'])
    m = n + 1
    h = 1.0 / m
    first, last = _central_limits(m)
    x = np.asarray(solution['state'], dtype=float)
    target = np.asarray(data['z'], dtype=float).reshape(n, n)
    deviation = x[first:last + 1, first:last + 1] - target[first - 1:last, first - 1:last]
    value = 0.5 * h * h * np.sum(np.square(deviation))
    if data['a'] != 0:
        value += 0.5 * h * data['a'] * np.sum(np.square(x[1:m, m]))
    return float(value)


def _intervals(data, field, errors):
    axes = data.get(field)
    if not isinstance(axes, (list, tuple, np.ndarray)) or np.ndim(axes) == 0:
        errors.append(f'{field} lacks its two index intervals.')
        return None
    if len(axes) != 2:
        errors.append(f'{field} must specify two index intervals.')
        return None
    result = []
    for axis, interval in zip(('horizontal', 'vertical'), axes):
        if not isinstance(interval, (list, tuple, np.ndarray)) or isinstance(interval, np.ndarray) and interval.ndim == 0 or len(interval) != 2 or not all(_integer(v) for v in interval):
            errors.append(f'{field} has no valid pair of integer endpoints on its {axis} axis.')
        else:
            result.append(tuple(int(v) for v in interval))
    return result if len(result) == 2 else None


def _difference_rows(horizontal, vertical, other_horizontal, other_vertical):
    for i in range(horizontal[0], horizontal[1] + 1):
        if other_horizontal[0] <= i <= other_horizontal[1] and other_vertical[0] <= other_vertical[1]:
            segments = ((vertical[0], min(vertical[1], other_vertical[0] - 1)), (max(vertical[0], other_vertical[1] + 1), vertical[1]))
        else:
            segments = (vertical,)
        for start, end in segments:
            for j in range(start, end + 1):
                yield i, j


def check_objects(data):
    if not _integer(data.get('n')) or data['n'] < 0:
        return ['Grid node and central grid node index conditions require a nonnegative integer n.']
    m = int(data['n']) + 1
    errors = []
    for field, domain in (('grid_nodes', (0, m)), ('central_nodes', _central_limits(m))):
        try:
            axes = _intervals(data, field, errors)
        except (TypeError, ValueError):
            errors.append(f'{field} has malformed index intervals.')
            continue
        if axes is None or axes == [domain, domain]:
            continue
        for node in _difference_rows(*axes, domain, domain):
            errors.append(f'{field} node {node} lies outside the required index range {domain}.')
        for node in _difference_rows(domain, domain, *axes):
            errors.append(f'{field} is missing required node {node}.')
    return errors


def _root(function, low, high):
    sign = function(low) > 0.0
    for _ in range(64):
        middle = 0.5 * (low + high)
        value = function(middle)
        if value == 0.0:
            return middle
        if (value > 0.0) == sign:
            low = middle
        else:
            high = middle
    return 0.5 * (low + high)


def _mode(m, order):
    # Each product satisfies the homogeneous Robin, bottom and interior equations.
    h = 1.0 / m
    index = np.arange(m + 1, dtype=float)
    if order == 0:
        def equation(k):
            return math.tanh(m * k / 2) * math.sinh(k) - 2 * math.sinh(k / 2) ** 2 - h
        k = _root(equation, 0.0, 1.5)
        angle = 2 * math.asin(math.sinh(k / 2))
        return np.cosh(k * (index - m / 2)), np.cos(angle * (index - 0.5))
    odd = order % 2 == 1
    def equation(q):
        half_width = m * q / 2
        factor = 2 * math.sin(q / 2) ** 2 - h
        if odd:
            if q == 0.0:
                return 0.5
            return (factor * math.sin(half_width) + math.sin(q) * math.cos(half_width)) / q
        return factor * math.cos(half_width) - math.sin(q) * math.sin(half_width)
    q = _root(equation, (order - 1) * math.pi / m, (order + 1) * math.pi / m)
    horizontal = np.sin(q * (index - m / 2)) if odd else np.cos(q * (index - m / 2))
    rate = 2 * math.asinh(math.sin(q / 2))
    distance = np.abs(index - 0.5)
    top = m - 0.5
    vertical = np.exp(rate * (distance - top)) * (1 + np.exp(-2 * rate * distance)) / (1 + math.exp(-2 * rate * top))
    return horizontal, vertical


def _boundary_samples(m):
    # A discrete harmonic function attains its extrema on the perimeter of a grid rectangle.
    first, last = _central_limits(m)
    nodes = set()
    for k in range(1, m):
        nodes.update(((k, 0), (k, m), (0, k), (m, k)))
    for k in range(first, last + 1):
        nodes.update(((k, first), (k, last), (first, k), (last, k)))
    i, j = np.asarray(sorted(nodes), dtype=int).T
    central = (first <= i) & (i <= last) & (first <= j) & (j <= last)
    return i, j, np.where(central, 3.15, 10.0)


def _coefficients(rows, lower, upper):
    # Cut an enclosing ellipsoid by the most violated sampled bound.
    dimension = rows.shape[1]
    point = np.zeros(dimension)
    if dimension == 1:
        direction = rows[:, 0]
        active = direction != 0.0
        if np.any((~active) & ((lower > 0) | (upper < 0))):
            return None
        left = lower[active] / direction[active]
        right = upper[active] / direction[active]
        lo, hi = np.min([left, right], axis=0).max(), np.max([left, right], axis=0).min()
        return np.array([(lo + hi) / 2]) if lo <= hi else None
    shape = np.eye(dimension) * (64.0 * dimension) ** 2
    for _ in range(80 * dimension * dimension):
        values = np.einsum('ij,j->i', rows, point)
        excess, deficit = values - upper, lower - values
        high, low = int(excess.argmax()), int(deficit.argmax())
        if excess[high] >= deficit[low]:
            violation, normal = excess[high], rows[high]
        else:
            violation, normal = deficit[low], -rows[low]
        if violation <= 1e-11:
            return point
        vector = shape @ normal
        radius = math.sqrt(max(0.0, float(normal @ vector)))
        if radius <= violation:
            return None
        alpha = violation / radius
        vector /= radius
        shift = (1 + dimension * alpha) / (dimension + 1)
        point -= shift * vector
        shape -= (2 * shift / (1 + alpha)) * np.outer(vector, vector)
        shape *= dimension ** 2 * (1 - alpha ** 2) / (dimension ** 2 - 1)
    return None


def random_solutions(data, seed, count):
    if count <= 0:
        return []
    rng = random.Random(seed)
    n = int(data['n'])
    m = n + 1
    if n == 0:
        return [{'state': [[0.0, 10.0], [0.0, 10.0]], 'control': []}]
    t = float(data['t'])
    i, j, upper = _boundary_samples(m)
    modes = []
    even_count = (n + 1) // 2
    point = None
    for size in sorted({min(5, even_count), min(10, even_count), even_count}):
        for k in range(len(modes), size):
            modes.append(_mode(m, 2 * k))
        rows = np.column_stack([horizontal[i] * vertical[j] for horizontal, vertical in modes])
        # Reflection preserves feasibility, so a symmetric starting point suffices.
        margin = 1e-7 if size < even_count else 0.0
        lower = np.full(len(i), -t)
        point = _coefficients(rows, lower + margin, upper - t - margin)
        if point is not None:
            break
    if point is None:
        return []
    # Include antisymmetric changes to the control when sampling the feasible region.
    odd_orders = list(range(1, min(n, 16), 2))
    if odd_orders:
        extra = [_mode(m, order) for order in odd_orders]
        rows = np.column_stack([rows] + [horizontal[i] * vertical[j] for horizontal, vertical in extra])
        modes.extend(extra)
        point = np.pad(point, (0, len(extra)))
    base = point.copy()
    samples = []
    for _ in range(count):
        for step in range(2 * len(modes) + 1):
            if step % 2 == 0:
                direction = np.zeros(len(modes))
                direction[rng.randrange(len(modes))] = 1.0
            else:
                direction = np.array([rng.gauss(0.0, 1.0) for _ in modes])
            slope = np.einsum('ij,j->i', rows, direction)
            active = np.abs(slope) > 1e-14
            if not np.any(active):
                continue
            values = t + np.einsum('ij,j->i', rows, point)[active]
            left = -values / slope[active]
            right = (upper[active] - values) / slope[active]
            lo = float(np.max(np.minimum(left, right)))
            hi = float(np.min(np.maximum(left, right)))
            if hi > lo:
                point = point + rng.uniform(lo, hi) * direction
        x = np.full((m + 1, m + 1), t)
        for weight, (horizontal, vertical) in zip(point, modes):
            x += weight * np.outer(horizontal, vertical)
        x[[0, m], 0] = 0.0
        x[[0, m], m] = 10.0
        candidate = {'state': x, 'control': x[1:m, m]}
        if check_solution(data, candidate):
            point = base.copy()
            continue
        samples.append({'state': x.tolist(), 'control': x[1:m, m].tolist()})
    return samples
