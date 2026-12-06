import math
import random
import numpy as np

OBJECTIVE_SENSE = 'minimize'


def _field(solution, name, shape):
    try:
        values = np.asarray(solution[name])
    except (KeyError, IndexError, TypeError, ValueError, OverflowError) as exc:
        raise ValueError(f'{name} must be a rectangular numeric array of shape {shape}.') from exc
    if values.shape != shape:
        raise ValueError(f'{name} has shape {values.shape}. Expected {shape}.')
    if values.dtype.kind not in 'iuf':
        raise ValueError(f'{name} must contain real numbers.')
    values = values.astype(float, copy=False)
    if not np.isfinite(values).all():
        raise ValueError(f'{name} must contain only finite numbers.')
    return values


def _tolerance(left, right):
    return 1e-6 + 1e-6 * np.maximum(np.abs(left), np.abs(right))


def _unequal(left, right):
    return (~np.isfinite(left) | ~np.isfinite(right) |
            (np.abs(left - right) > _tolerance(left, right)))


def _report(errors, label, mask, offsets):
    count = np.count_nonzero(mask)
    if count:
        first = np.unravel_index(np.argmax(mask), mask.shape)
        index = tuple(int(value) + offset for value, offset in zip(first, offsets))
        errors.append(f'{label} violated at {count} location(s), first at {index}.')


def _bounds(errors, name, values, lower, upper, offsets):
    _report(errors, name + ' lower bound', lower - values > _tolerance(lower, values), offsets)
    _report(errors, name + ' upper bound', values - upper > _tolerance(values, upper), offsets)


def _robin(boundary, near, far, spacing):
    return boundary + (3.0 * boundary - 4.0 * near + far) / (2.0 * spacing)


def check_solution(data, solution):
    n, m = data['n'], data['m']
    errors = []
    try:
        y = _field(solution, 'state', (m + 1, n + 1, n + 1))
    except ValueError as exc:
        errors.append(str(exc))
        y = None
    try:
        u = _field(solution, 'boundary_control', (m, n - 1))
    except ValueError as exc:
        errors.append(str(exc))
        u = None
    if u is not None:
        _bounds(errors, 'Control', u, data['control_lower_bound'], data['ua'], (1, 1))
    if y is None:
        return errors
    _bounds(errors, 'State', y, data['state_lower_bound'], data['sa'], (0, 0, 0))
    _report(errors, 'Initial state', _unequal(y[0], np.asarray(data['ic'])), (0, 0))
    if n < 2:
        return errors

    dx, dy, dt = data['dx'], data['dy'], data['dt']
    with np.errstate(over='ignore', invalid='ignore'):
        center = y[:, 1:-1, 1:-1]
        lap = (y[:, :-2, 1:-1] + y[:, 2:, 1:-1] + y[:, 1:-1, :-2]
               + y[:, 1:-1, 2:] - 4.0 * center) / (dx * dx)
        rate = (center[1:] - center[:-1]) / dt
        _report(errors, 'Crank-Nicolson equation (k, i, j)',
                _unequal(rate, 0.5 * (lap[:-1] + lap[1:])), (0, 1, 1))

        levels = y[1:]
        along_y = levels[:, 1:-1, :]
        along_x = levels.transpose(0, 2, 1)[:, 1:-1, :]
        if u is not None:
            top = _robin(along_y[:, :, -1], along_y[:, :, -2], along_y[:, :, -3], dy)
            _report(errors, 'Top Robin equation (k, i)', _unequal(top, u), (1, 1))
        bottom = _robin(along_y[:, :, 0], along_y[:, :, 1], along_y[:, :, 2], dy)
        left = _robin(along_x[:, :, 0], along_x[:, :, 1], along_x[:, :, 2], dx)
        right = _robin(along_x[:, :, -1], along_x[:, :, -2], along_x[:, :, -3], dx)
        _report(errors, 'Bottom Robin equation (k, i)', _unequal(bottom, 0.0), (1, 1))
        _report(errors, 'Left Robin equation (k, j)', _unequal(left, 0.0), (1, 1))
        _report(errors, 'Right Robin equation (k, j)', _unequal(right, 0.0), (1, 1))
    return errors


def solution_objective(data, solution):
    n, m = data['n'], data['m']
    y = _field(solution, 'state', (m + 1, n + 1, n + 1))
    u = _field(solution, 'boundary_control', (m, n - 1))
    weights = np.ones(n + 1)
    weights[0] = weights[-1] = 0.5
    squared_error = (y[-1] - np.asarray(data['yt'])) ** 2
    tracking = 0.5 * data['dx'] * data['dy'] * np.sum(weights[:, None] * squared_error * weights[None, :])
    energy = np.sum(u[:-1] ** 2) + 0.5 * np.sum(u[-1] ** 2)
    return float(tracking + 0.5 * data['a'] * data['dt'] * data['dx'] * energy)


def _horizontal_mode(n, dx, odd):
    # Reflection symmetry enforces the right Robin equation once the left one holds.
    wave = math.sin if odd else math.cos
    lo = math.pi / n if odd else 0.0
    hi = lo + math.pi / n
    for _ in range(55):
        theta = (lo + hi) / 2.0
        b, p, q = (wave(theta * (n / 2.0 - i)) for i in range(3))
        if (3.0 + 2.0 * dx) * b - 4.0 * p + q > 0.0:
            lo = theta
        else:
            hi = theta
    theta = (lo + hi) / 2.0
    x = np.array([wave(theta * (n / 2.0 - i)) for i in range(n + 1)])
    eigenvalue = 4.0 * (math.sin(theta / 2.0) / dx) ** 2
    return x, eigenvalue


def _vertical_response(data, eigenvalue, forcing):
    n, m = data['n'], data['m']
    r = data['dt'] / (2.0 * data['dx'] ** 2)
    s = data['dt'] * eigenvalue / 2.0
    diagonal = np.full(n + 1, 1.0 + s + 2.0 * r)
    lower = np.full(n + 1, -r)
    upper = lower.copy()
    # Add the adjacent interior equation divided by r to each Robin row.
    # This eliminates the second inward node, including on the n=2 grid.
    upper[0] = lower[n] = diagonal[1] / r - 4.0
    diagonal[0] = diagonal[n] = 2.0 + 2.0 * data['dy']
    for j in range(1, n + 1):
        lower[j] /= diagonal[j - 1]
        diagonal[j] -= lower[j] * upper[j - 1]

    v = np.zeros((m + 1, n + 1))
    for k in range(1, m + 1):
        prev, row = v[k - 1], v[k]
        row[1:-1] = (1.0 - s) * prev[1:-1] + r * (prev[:-2] - 2.0 * prev[1:-1] + prev[2:])
        row[0] = row[1] / r
        row[n] = row[n - 1] / r + 2.0 * data['dy'] * forcing[k - 1]
        for j in range(1, n + 1):
            row[j] -= lower[j] * row[j - 1]
        row[n] /= diagonal[n]
        for j in range(n - 1, -1, -1):
            row[j] = (row[j] - upper[j] * row[j + 1]) / diagonal[j]
    return v


def _forcing(rng, m, low, high):
    knots = min(m, 8)
    values = [rng.uniform(low, high) for _ in range(knots)]
    return np.interp(np.arange(m), np.linspace(0, m - 1, knots), values)


def random_solutions(data, seed, count):
    if count <= 0:
        return []
    n, m = data['n'], data['m']
    rng = random.Random(seed)
    modes = []
    if n >= 2:
        modes.append(_horizontal_mode(n, data['dx'], False))
    if n >= 3:
        modes.append(_horizontal_mode(n, data['dx'], True))
    samples = []
    for _ in range(count):
        y = np.zeros((m + 1, n + 1, n + 1))
        u = np.zeros((m, n - 1))
        for index, (x, eigenvalue) in enumerate(modes):
            forcing = _forcing(rng, m, 0.2, 1.0) if index == 0 else _forcing(rng, m, -0.15, 0.15)
            v = _vertical_response(data, eigenvalue, forcing)
            next_y = y + x[None, :, None] * v[:, None, :]
            next_u = u + forcing[:, None] * x[None, 1:-1]
            if np.min(next_y) >= -1e-13 and np.min(next_u) >= 0.0:
                y, u = next_y, next_u
        if modes and np.max(u) > 0.0 and np.max(y) > 0.0:
            scale = rng.uniform(0.1, 1.0) * min(data['sa'] / np.max(y), data['ua'] / np.max(u))
            y *= scale
            u *= scale

        # At positive times the corners occur only in box bounds and terminal tracking.
        for i in (0, n):
            for j in (0, n):
                y[1:, i, j] = [rng.uniform(data['state_lower_bound'], data['sa']) for _ in range(m)]
        candidate = {'state': y, 'boundary_control': u}
        if check_solution(data, candidate):
            # The zero trajectory with the same sampled corners is exactly feasible.
            y[:, 1:-1, :] = 0.0
            y[:, :, 1:-1] = 0.0
            u.fill(0.0)
        samples.append({'state': y.tolist(), 'boundary_control': u.tolist()})
    return samples