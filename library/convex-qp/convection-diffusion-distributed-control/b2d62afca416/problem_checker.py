import random
import numpy as np


OBJECTIVE_SENSE = 'minimize'
ABS_TOL = 1e-6
REL_TOL = 1e-6


def _field(record, name, shape):
    try:
        value = np.asarray(record[name])
    except (KeyError, TypeError, ValueError, OverflowError) as exc:
        raise ValueError(f'{name} is missing or unreadable.') from exc
    if shape == (0, 0) and value.shape == (0,):
        value = value.reshape(shape)
    if value.shape != shape:
        raise ValueError(f'{name} must have shape {shape}, received {value.shape}.')
    if value.dtype.kind not in 'iuf':
        raise ValueError(f'{name} must contain real numbers.')
    value = value.astype(float, copy=False)
    if not np.isfinite(value).all():
        raise ValueError(f'{name} must contain finite values.')
    return value


def _grid_size(data):
    n = data.get('nodes_per_axis')
    if isinstance(n, bool) or not isinstance(n, (int, np.integer)) or n < 2:
        raise ValueError('nodes_per_axis must be an integer of at least two to include both endpoints.')
    return int(n)


def _diffusion(data):
    epsilon = float(_field(data, 'epsilon', ()))
    if epsilon <= 0.0:
        raise ValueError('epsilon must be strictly positive.')
    return epsilon


def check_objects(data):
    errors = []
    try:
        _diffusion(data)
    except ValueError as exc:
        errors.append(f'Diffusion coefficient must be a positive scalar. {exc}')
    try:
        _field(data, 'convection_direction', (2,))
    except ValueError as exc:
        errors.append(f'Convection vector must specify one constant pair for the entire grid. {exc}')
    return errors


def _apply_operator(state, epsilon, direction):
    inv_h = state.shape[0] - 1
    center = state[1:-1, 1:-1]
    x_back = center - state[:-2, 1:-1]
    x_forward = state[2:, 1:-1] - center
    y_back = center - state[1:-1, :-2]
    y_forward = state[1:-1, 2:] - center
    diffusion = epsilon * inv_h**2 * ((x_back - x_forward) + (y_back - y_forward))
    c1, c2 = direction
    dx = x_back if c1 >= 0.0 else x_forward
    dy = y_back if c2 >= 0.0 else y_forward
    return diffusion + inv_h * (c1 * dx + c2 * dy)


def _equal(a, b):
    scale = np.maximum(np.abs(a), np.abs(b))
    return np.isfinite(a) & np.isfinite(b) & (np.abs(a - b) <= ABS_TOL + REL_TOL * scale)


def check_solution(data, solution):
    try:
        n = _grid_size(data)
    except ValueError as exc:
        return [str(exc)]
    interior = (n - 2, n - 2)
    errors = []
    state = None
    control = None
    try:
        state = _field(solution, 'state', (n, n))
    except ValueError as exc:
        errors.append(str(exc))
    try:
        control = _field(solution, 'control', interior)
    except ValueError as exc:
        errors.append(str(exc))
    if state is None:
        return errors
    edges = (state[0, :], state[-1, :], state[1:-1, 0], state[1:-1, -1])
    bad_boundary = sum(int(np.count_nonzero(~_equal(edge, 0.0))) for edge in edges)
    if bad_boundary:
        errors.append(f'The zero Dirichlet condition fails at {bad_boundary} boundary nodes.')
    if control is None:
        return errors
    try:
        epsilon = _diffusion(data)
        direction = _field(data, 'convection_direction', (2,))
        forcing = _field(data, 'right_hand_side', interior)
    except ValueError as exc:
        return errors + [str(exc)]
    with np.errstate(over='ignore', invalid='ignore'):
        lhs = _apply_operator(state, epsilon, direction)
        rhs = forcing + control
        failed = ~_equal(lhs, rhs)
    count = int(np.count_nonzero(failed))
    if count:
        i, j = np.unravel_index(int(np.argmax(failed)), failed.shape)
        errors.append(f'The state equation fails at {count} interior nodes. At grid node ({i + 1}, {j + 1}), the operator gives {lhs[i, j]:.12g} and forcing plus control gives {rhs[i, j]:.12g}.')
    return errors


def solution_objective(data, solution):
    n = _grid_size(data)
    interior = (n - 2, n - 2)
    state = _field(solution, 'state', (n, n))
    control = _field(solution, 'control', interior)
    target = _field(data, 'desired_state', interior)
    tracking_error = state[1:-1, 1:-1] - target
    h = 1.0 / (n - 1)
    return float(0.5 * h**2 * (np.sum(tracking_error**2) + np.sum(control**2)))


def random_solutions(data, seed, count):
    if count <= 0:
        return []
    rng = random.Random(seed)
    n = _grid_size(data)
    m = n - 2
    epsilon = _diffusion(data)
    direction = _field(data, 'convection_direction', (2,))
    forcing = _field(data, 'right_hand_side', (m, m))
    results = []
    for _ in range(count if m else 1):
        state = np.zeros((n, n), dtype=float)
        if m:
            # Use a smooth mode and independent nodal perturbations to vary both scales.
            coords = np.arange(1, n - 1) * (np.pi / (n - 1))
            k = rng.randint(1, min(4, m))
            ell = rng.randint(1, min(4, m))
            mode = np.outer(np.sin(k * coords), np.sin(ell * coords))
            noise = np.fromiter((rng.uniform(-1.0, 1.0) for _ in range(m * m)), dtype=float, count=m * m)
            state[1:-1, 1:-1] = rng.uniform(-1.0, 1.0) * mode + noise.reshape(m, m) / (n - 1)**2
        control = _apply_operator(state, epsilon, direction) - forcing
        candidate = {'state': state.tolist(), 'control': control.tolist()}
        if not check_solution(data, candidate):
            results.append(candidate)
    if not results:
        # The zero state gives an exact fallback even when forcing dominates the stencil numerically.
        results.append({'state': np.zeros((n, n)).tolist(), 'control': (-forcing).tolist()})
    return results
