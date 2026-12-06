import random
import numpy as np

OBJECTIVE_SENSE = 'minimize'


def _field(solution, name, shape, errors):
    try:
        values = np.asarray(solution[name])
        if values.shape != shape:
            errors.append(f'{name} must have shape {shape}, received {values.shape}.')
            return None
        if values.dtype.kind in 'iuf':
            values = values.astype(float, copy=False)
            if np.isfinite(values).all():
                return values
    except (KeyError, IndexError, TypeError, ValueError, OverflowError):
        pass
    errors.append(f'{name} must contain finite real numbers with shape {shape}.')
    return None


def _close(left, right):
    tolerance = 1e-6 + 1e-6 * np.maximum(np.abs(left), np.abs(right))
    return np.isfinite(left) & np.isfinite(right) & (np.abs(left - right) <= tolerance)


def _report(errors, label, valid, offsets, axes):
    failed = ~valid
    count = int(np.count_nonzero(failed))
    if count:
        first = np.unravel_index(np.argmax(failed), failed.shape)
        location = ', '.join(f'{axis}={index + offset}' for axis, index, offset in zip(axes, first, offsets))
        errors.append(f'{label} fails at {count} grid location(s), first at {location}.')


def check_solution(data, solution):
    n, m = data['n'], data['m']
    dx, dt = data['dx'], data['dt']
    errors = []
    y = _field(solution, 'state', (m + 1, n + 1), errors)
    u = _field(solution, 'boundary_control', (m,), errors)
    with np.errstate(over='ignore', invalid='ignore'):
        if u is not None:
            lo, hi = data['control_lower_bound'], data['control_upper_bound']
            within = ((u >= lo) | _close(u, lo)) & ((u <= hi) | _close(u, hi))
            _report(errors, 'Control bound', within, (1,), ('i',))
        if y is not None:
            _report(errors, 'Initial condition', _close(y[0], data['ic']), (0,), ('j',))
            curvature = (y[:, :-2] - y[:, 1:-1]) + (y[:, 2:] - y[:, 1:-1])
            rate = (y[1:, 1:-1] - y[:-1, 1:-1]) / dt
            diffusion = (curvature[:-1] + curvature[1:]) / (2.0 * dx * dx)
            _report(errors, 'Crank-Nicolson equation', _close(rate, diffusion), (1, 1), ('i', 'j'))
            row = y[1:]
            left = 3.0 * (row[:, 0] - row[:, 1]) + (row[:, 2] - row[:, 1])
            _report(errors, 'Left Neumann condition', _close(left, 0.0), (1,), ('i',))
            if u is not None:
                numerator = 3.0 * (row[:, -1] - row[:, -2]) + (row[:, -3] - row[:, -2])
                right = numerator / (2.0 * dx) + row[:, -1]
                _report(errors, 'Right Robin condition', _close(right, u), (1,), ('i',))
    return errors


def solution_objective(data, solution):
    terminal = np.asarray(solution['state'][-1], dtype=float)
    error_sq = np.square(terminal - data['yt'])
    control_sq = np.square(np.asarray(solution['boundary_control'], dtype=float))
    tracking = data['dx'] * (error_sq[0] + 2.0 * error_sq[1:-1].sum() + error_sq[-1])
    effort = data['a'] * data['dt'] * (2.0 * control_sq[:-1].sum() + control_sq[-1])
    return float(0.25 * (tracking + effort))


def _step_factors(n, dx, r):
    # Add the neighboring interior equation divided by r to each boundary
    # equation. This cancels the second off-diagonal, even when n equals 2.
    edge = 1.0 / r - 2.0
    diagonal = [2.0] + [1.0 + 2.0 * r] * (n - 1) + [2.0 + 2.0 * dx]
    upper = [edge] + [-r] * (n - 1)
    lower = [0.0] + [-r] * (n - 1) + [edge]
    for j in range(1, n + 1):
        lower[j] /= diagonal[j - 1]
        diagonal[j] -= lower[j] * upper[j - 1]
    return lower, diagonal, upper


def random_solutions(data, seed, count):
    if count <= 0:
        return []
    rng = random.Random(seed)
    n, m = data['n'], data['m']
    dx = data['dx']
    r = data['dt'] / (2.0 * dx * dx)
    lower, diagonal, upper = _step_factors(n, dx, r)
    lo, hi = data['control_lower_bound'], data['control_upper_bound']
    results = []
    for _ in range(count):
        controls = [rng.uniform(lo, hi) for _ in range(m)]
        state = [list(data['ic'])]
        for control in controls:
            previous = state[-1]
            row = [0.0] * (n + 1)
            for j in range(1, n):
                curvature = (previous[j - 1] - previous[j]) + (previous[j + 1] - previous[j])
                row[j] = previous[j] + r * curvature
            row[0] = row[1] / r
            row[n] = 2.0 * dx * control + row[n - 1] / r
            for j in range(1, n + 1):
                row[j] -= lower[j] * row[j - 1]
            row[n] /= diagonal[n]
            for j in range(n - 1, -1, -1):
                row[j] = (row[j] - upper[j] * row[j + 1]) / diagonal[j]
            state.append(row)
        results.append({'state': state, 'boundary_control': controls})
    return results