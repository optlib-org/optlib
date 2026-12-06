import random
import numpy as np

OBJECTIVE_SENSE = 'minimize'
ABS_TOL = 1e-6
REL_TOL = 1e-6


def _matrix(solution, field, nodes):
    try:
        values = np.asarray(solution[field])
    except (KeyError, IndexError, TypeError, ValueError, OverflowError):
        raise ValueError(f'{field} must be a real array with shape (3, {nodes}).') from None
    if values.shape != (3, nodes) or values.dtype.kind not in 'iuf':
        raise ValueError(f'{field} must be a real array with shape (3, {nodes}).')
    values = values.astype(float, copy=False)
    if not np.isfinite(values).all():
        raise ValueError(f'{field} must contain finite values at every axis and node.')
    return values


def _different(left, right):
    tolerance = ABS_TOL + REL_TOL * np.maximum(np.abs(left), np.abs(right))
    return (~np.isfinite(left)) | (~np.isfinite(right)) | (np.abs(left - right) > tolerance)


def _step(data):
    return (data['final_time'] - data['initial_time']) / (data['num_grid_points'] - 1)


def check_solution(data, solution):
    nodes = data['num_grid_points']
    h = _step(data)
    errors = []
    fields = {}
    for name in ('position', 'velocity', 'acceleration'):
        try:
            fields[name] = _matrix(solution, name, nodes)
        except ValueError as exc:
            errors.append(str(exc))

    with np.errstate(over='ignore', invalid='ignore'):
        for name in ('position', 'velocity'):
            if name in fields:
                state = fields[name]
                initial = np.asarray(data['initial_' + name], dtype=float)
                for axis in np.flatnonzero(_different(state[:, 0], initial)):
                    errors.append(f'Initial {name} on axis {axis} differs from its prescribed value.')
                for axis in np.flatnonzero(_different(state[:, -1], 0.0)):
                    errors.append(f'Final {name} on axis {axis} differs from zero.')

        for name, rate_name in (('position', 'velocity'), ('velocity', 'acceleration')):
            if name in fields and rate_name in fields:
                state = fields[name]
                rate = fields[rate_name]
                change = state[:, 1:] - state[:, :-1]
                expected = h * (0.5 * rate[:, :-1] + 0.5 * rate[:, 1:])
                for axis, start in np.argwhere(_different(change, expected)):
                    errors.append(f'Trapezoidal {name} update fails on axis {axis} from node {start} to {start + 1}.')

        if 'acceleration' in fields:
            control = fields['acceleration']
            lower = data['acceleration_lower_bound']
            upper = data['acceleration_upper_bound']
            for axis, node in np.argwhere((control < lower) & _different(control, lower)):
                errors.append(f'Acceleration on axis {axis} at node {node} is below the lower bound.')
            for axis, node in np.argwhere((control > upper) & _different(control, upper)):
                errors.append(f'Acceleration on axis {axis} at node {node} exceeds the upper bound.')
    return errors


def solution_objective(data, solution):
    control = _matrix(solution, 'acceleration', data['num_grid_points'])
    squares = np.square(control)
    endpoint_cost = 0.5 * (squares[:, 0].sum() + squares[:, -1].sum())
    return float(_step(data) * (endpoint_cost + squares[:, 1:-1].sum()))


def _integrate(control, p0, v0, h):
    velocity = np.empty_like(control)
    velocity[:, 0] = v0
    dv = (0.5 * h) * (control[:, :-1] + control[:, 1:])
    velocity[:, 1:] = v0[:, None] + np.cumsum(dv, axis=1)
    position = np.empty_like(control)
    position[:, 0] = p0
    dp = (0.5 * h) * (velocity[:, :-1] + velocity[:, 1:])
    position[:, 1:] = p0[:, None] + np.cumsum(dp, axis=1)
    return position, velocity


def random_solutions(data, seed, count):
    if count <= 0:
        return []
    rng = random.Random(seed)
    nodes = data['num_grid_points']
    duration = data['final_time'] - data['initial_time']
    h = _step(data)
    p0 = np.asarray(data['initial_position'], dtype=float)
    v0 = np.asarray(data['initial_velocity'], dtype=float)
    lower = data['acceleration_lower_bound']
    upper = data['acceleration_upper_bound']

    # For interval-average accelerations b, terminal velocity depends on mean(b).
    # The acceleration contribution to final position is T^2 * mean((1 + c) * b) / 2,
    # where c is the centered ramp evaluated at the interval midpoints.
    ramp = np.linspace(1.0, -1.0, nodes)
    c = 0.5 * (ramp[:-1] + ramp[1:])
    mean_square = np.mean(c * c)
    base = np.repeat((-v0 / duration)[:, None], nodes, axis=1)
    if nodes > 2:
        target_moment = -2.0 * p0 / duration**2 - v0 / duration
        base += (target_moment / mean_square)[:, None] * ramp

    # Each UBH1 axis has room on both sides of its affine feasible control.
    margin = np.maximum(0.0, np.minimum(base.min(axis=1) - lower, upper - base.max(axis=1)))
    samples = []
    for _ in range(count):
        direction = np.array([[rng.uniform(-1.0, 1.0) for _ in range(nodes)] for _ in range(3)])
        averages = 0.5 * (direction[:, :-1] + direction[:, 1:])
        direction -= averages.mean(axis=1)[:, None]
        if nodes > 2:
            moment = (averages * c).mean(axis=1)
            direction -= (moment / mean_square)[:, None] * ramp
        peak = np.max(np.abs(direction), axis=1)
        fraction = np.array([rng.uniform(0.01, 1.0) for _ in range(3)])
        scale = np.divide(fraction * margin, peak, out=np.zeros(3), where=peak > 0.0)
        control = base + scale[:, None] * direction
        position, velocity = _integrate(control, p0, v0, h)
        candidate = {'position': position.tolist(), 'velocity': velocity.tolist(), 'acceleration': control.tolist()}
        if not check_solution(data, candidate):
            samples.append(candidate)
    return samples
