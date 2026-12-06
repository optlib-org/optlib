import math
import random
import numpy as np

OBJECTIVE_SENSE = 'minimize'
ATOL = 1e-6
RTOL = 1e-6


def _size(data):
    n = data.get('cells_per_axis')
    if isinstance(n, (bool, np.bool_)) or not isinstance(n, (int, np.integer)) or n < 1:
        raise ValueError('cells_per_axis must be a positive integer.')
    return int(n)


def _grid(record, field, n):
    try:
        values = np.asarray(record[field])
        if values.shape != (n + 1, n + 1) or values.dtype.kind not in 'iuf':
            raise ValueError
        values = values.astype(float, copy=False)
        if not np.all(np.isfinite(values)):
            raise ValueError
    except (KeyError, TypeError, ValueError, OverflowError, IndexError):
        raise ValueError(f'{field} must contain a finite real coefficient at every node of the {n + 1} by {n + 1} grid.') from None
    return values


def _tolerance(a, b):
    return ATOL + RTOL * np.maximum(np.abs(a), np.abs(b))


def _bounds(n):
    axis = np.arange(1, n, dtype=float) / n
    x, y = axis[:, None], axis[None, :]
    return 0.1 * (2.0 - x) * np.exp(-x*x - y*y), np.where(y <= 0.5, 0.6, 0.9)


def _interior_stiffness(u):
    axial = u[:-2, 1:-1] + u[2:, 1:-1] + u[1:-1, :-2] + u[1:-1, 2:]
    diagonal = u[:-2, :-2] + u[:-2, 2:] + u[2:, :-2] + u[2:, 2:]
    return (8.0 * u[1:-1, 1:-1] - axial - diagonal) / 3.0


def _interior_mass(f, n):
    rows = f[:-2, :] + 4.0 * f[1:-1, :] + f[2:, :]
    return (rows[:, :-2] + 4.0 * rows[:, 1:-1] + rows[:, 2:]) / (36.0 * n*n)


def _report(errors, mask, offset, message):
    for i, j in np.argwhere(mask):
        errors.append(f'Node [{i + offset},{j + offset}] {message}.')


def check_solution(data, solution):
    try:
        n = _size(data)
    except ValueError as error:
        return [str(error)]
    errors = []
    fields = {}
    for record, name in ((solution, 'state'), (solution, 'control'), (data, 'target_state')):
        try:
            fields[name] = _grid(record, name, n)
        except ValueError as error:
            errors.append(str(error))
    u, f, target = (fields.get(key) for key in ('state', 'control', 'target_state'))
    boundary = np.ones((n + 1, n + 1), dtype=bool)
    boundary[1:-1, 1:-1] = False
    if u is not None and target is not None:
        _report(errors, boundary & (np.abs(u - target) > _tolerance(u, target)), 0, 'violates the prescribed boundary state')
    if f is not None:
        _report(errors, boundary & (np.abs(f) > _tolerance(f, 0.0)), 0, 'violates the zero boundary control')
        interior = f[1:-1, 1:-1]
        lower, upper = _bounds(n)
        _report(errors, lower - interior > _tolerance(interior, lower), 1, 'has control below its lower bound')
        _report(errors, interior - upper > _tolerance(interior, upper), 1, 'has control above its upper bound')
    if u is not None and f is not None:
        with np.errstate(over='ignore', invalid='ignore'):
            ku, mf = _interior_stiffness(u), _interior_mass(f, n)
            satisfied = np.isfinite(ku) & np.isfinite(mf) & (np.abs(ku - mf) <= _tolerance(ku, mf))
        _report(errors, ~satisfied, 1, 'violates the discrete Poisson equation')
    return errors


def _mass_axis(values, n):
    # Assemble the interval mass matrices h/6 * [[2, 1], [1, 2]] along axis zero.
    result = np.zeros_like(values)
    result[:-1] = 2.0 * values[:-1] + values[1:]
    result[1:] += values[:-1] + 2.0 * values[1:]
    return result / (6.0 * n)


def _squared_norm(values, n):
    product = _mass_axis(_mass_axis(values, n).T, n).T
    return float(np.sum(values * product))


def solution_objective(data, solution):
    n = _size(data)
    error = _grid(solution, 'state', n) - _grid(data, 'target_state', n)
    control = _grid(solution, 'control', n)
    return 0.5 * _squared_norm(error, n) + float(data['beta']) * _squared_norm(control, n)


def _sine_axis(values):
    # The imaginary Fourier coefficients of the zero-padded rows give their sine coefficients.
    n = values.shape[1] + 1
    padded = np.zeros((values.shape[0], n))
    padded[:, 1:] = values
    spectrum = np.fft.rfft(padded, n=2*n, axis=1)
    return -math.sqrt(2.0 / n) * spectrum[:, 1:n].imag


def _sine_grid(values):
    return _sine_axis(_sine_axis(values).T).T


def random_solutions(data, seed, count):
    if count <= 0:
        return []
    n = _size(data)
    rng = random.Random(seed)
    boundary_state = _grid(data, 'target_state', n).copy()
    boundary_state[1:-1, 1:-1] = 0.0
    control = np.zeros_like(boundary_state)
    if n == 1:
        return [{'state': boundary_state.tolist(), 'control': control.tolist()}]
    lower, upper = _bounds(n)
    theta = np.arange(1, n, dtype=float) * (math.pi / n)
    stiffness = 4.0 * np.sin(theta / 2.0)**2
    mass = (2.0 + np.cos(theta)) / 3.0
    eigenvalues = stiffness[:, None] * mass[None, :] + mass[:, None] * stiffness[None, :]
    boundary_load = _interior_stiffness(boundary_state)
    results = []
    for _ in range(count):
        size = (n - 1)**2
        draws = np.fromiter((rng.random() for _ in range(size)), dtype=float, count=size)
        control[1:-1, 1:-1] = lower + (upper - lower) * draws.reshape(n - 1, n - 1)
        load = _interior_mass(control, n) - boundary_load
        state = boundary_state.copy()
        state[1:-1, 1:-1] = _sine_grid(_sine_grid(load) / eigenvalues)
        results.append({'state': state.tolist(), 'control': control.tolist()})
    return results


def _length(value):
    if isinstance(value, (list, tuple, np.ndarray)):
        try:
            return len(value)
        except TypeError:
            pass
    return 0


def _entries(grid, side):
    # Visit the union of the required and supplied indices, even for ragged rows.
    rows = _length(grid)
    for i in range(max(side, rows)):
        row = grid[i] if i < rows else None
        columns = _length(row)
        for j in range(max(side if i < side else 0, columns)):
            yield i, j, row[j] if j < columns else None


def _valid_point(point, i, j, n):
    if _length(point) != 2:
        return False
    for actual, expected in zip(point, (i / n, j / n)):
        if isinstance(actual, (bool, np.bool_)) or not isinstance(actual, (int, float, np.integer, np.floating)):
            return False
        try:
            actual = float(actual)
        except (OverflowError, ValueError):
            return False
        if not math.isfinite(actual) or abs(actual - expected) > ATOL + RTOL * max(abs(actual), abs(expected)):
            return False
    return True


def _valid_reference(pair, expected):
    if _length(pair) != 2:
        return False
    return all(isinstance(value, (int, np.integer)) and not isinstance(value, (bool, np.bool_)) and int(value) == index for value, index in zip(pair, expected))


def check_objects(data):
    try:
        n = _size(data)
    except ValueError as error:
        return [str(error)]
    errors = []
    valid_nodes = np.zeros((n + 1, n + 1), dtype=bool)
    for i, j, point in _entries(data.get('node_coordinates'), n + 1):
        if i > n or j > n:
            errors.append(f'Mesh node [{i},{j}] is outside the mesh index range.')
        elif _valid_point(point, i, j, n):
            valid_nodes[i, j] = True
        else:
            errors.append(f'Mesh node [{i},{j}] lacks the required coordinates ({i/n}, {j/n}).')
    for i, j, cell in _entries(data.get('elements'), n):
        if i >= n or j >= n:
            errors.append(f'Element [{i},{j}] is outside the cell index range.')
            continue
        corners = ((i, j), (i, j+1), (i+1, j), (i+1, j+1))
        if _length(cell) != 4 or not all(_valid_reference(pair, corner) for pair, corner in zip(cell, corners)):
            errors.append(f'Element [{i},{j}] lacks its four adjacent node references in the required local order.')
        elif not all(valid_nodes[corner] for corner in corners):
            errors.append(f'Element [{i},{j}] lacks four correctly positioned mesh nodes forming its square.')
    return errors
