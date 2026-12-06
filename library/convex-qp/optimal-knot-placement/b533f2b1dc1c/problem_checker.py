import math
import random
import numpy as np

OBJECTIVE_SENSE = 'minimize'


def _read_vector(solution, name, size, errors):
    values = [None] * size
    if not isinstance(solution, dict) or name not in solution:
        errors.append(f'Missing solution field {name}.')
        return values
    raw = solution[name]
    if not isinstance(raw, (list, tuple, np.ndarray)) or (isinstance(raw, np.ndarray) and raw.ndim != 1):
        errors.append(f'{name} must be a one-dimensional sequence.')
        return values
    if len(raw) != size:
        errors.append(f'{name} must contain {size} entries, received {len(raw)}.')
    for i in range(min(size, len(raw))):
        value = raw[i]
        if isinstance(value, (int, float, np.integer, np.floating)) and not isinstance(value, bool):
            try:
                number = float(value)
                if math.isfinite(number):
                    values[i] = number
                    continue
            except OverflowError:
                pass
        errors.append(f'{name}[{i}] must be a finite real number.')
    return values


def _tolerance(left, right):
    return 1e-6 + 1e-6 * max(abs(left), abs(right))


def _check_bounds(value, lower, upper, label, errors):
    if lower - value > _tolerance(value, lower):
        errors.append(f'{label} is {value}, below its lower bound {lower}.')
    if value - upper > _tolerance(value, upper):
        errors.append(f'{label} is {value}, above its upper bound {upper}.')


def _gap_bounds(endpoints, i):
    span = endpoints[i + 2] - endpoints[i]
    return 0.4 * span, 0.6 * span


def check_solution(data, solution):
    k = data['num_knots']
    endpoints = data['a']
    errors = []
    positions = _read_vector(solution, 'knot_positions', k, errors)
    spacings = _read_vector(solution, 'knot_spacings', k - 1, errors)
    for i, position in enumerate(positions):
        if position is not None:
            _check_bounds(position, endpoints[i], endpoints[i + 1], f'Knot {i + 1}', errors)
    for i, spacing in enumerate(spacings):
        if spacing is None:
            continue
        lower, upper = _gap_bounds(endpoints, i)
        _check_bounds(spacing, lower, upper, f'Spacing {i + 1}', errors)
        if positions[i] is not None and positions[i + 1] is not None:
            difference = positions[i + 1] - positions[i]
            if not math.isfinite(difference) or abs(spacing - difference) > _tolerance(spacing, difference):
                errors.append(f'Spacing {i + 1} is {spacing}, but the difference between knots {i + 1} and {i + 2} is {difference}.')
    return errors


def solution_objective(data, solution):
    errors = []
    spacings = _read_vector(solution, 'knot_spacings', data['num_knots'] - 1, errors)
    if errors:
        raise ValueError(' '.join(errors))
    changes = (spacings[i] - spacings[i - 1] for i in range(1, len(spacings)))
    return 0.5 * math.fsum(change * change for change in changes)


def random_solutions(data, seed, count):
    rng = random.Random(seed)
    k = data['num_knots']
    endpoints = data['a']
    gap_bounds = [_gap_bounds(endpoints, i) for i in range(k - 1)]
    solutions = []
    for _ in range(count):
        positions = [rng.uniform(endpoints[0], endpoints[1])]
        spacings = []
        for i, (lower, upper) in enumerate(gap_bounds):
            previous = positions[-1]
            left = max(endpoints[i + 1], previous + lower)
            right = min(endpoints[i + 2], previous + upper)
            position = rng.uniform(left, right)
            positions.append(position)
            spacings.append(position - previous)
        solutions.append({'knot_positions': positions, 'knot_spacings': spacings})
    return solutions
