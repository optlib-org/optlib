import math
import random
import numpy as np


OBJECTIVE_SENSE = 'minimize'


def _sequence(value):
    if isinstance(value, np.ndarray):
        return value.ndim > 0
    return isinstance(value, (list, tuple))


def _read_vector(value, size, label, errors):
    result = [None] * size
    if not _sequence(value):
        errors.append(f'{label} must be a sequence of length {size}.')
        return result
    if len(value) != size:
        errors.append(f'{label} has length {len(value)}. Expected {size}.')
    for i in range(min(size, len(value))):
        entry = value[i]
        if isinstance(entry, (int, float, np.integer, np.floating)) and not isinstance(entry, (bool, np.bool_)):
            try:
                number = float(entry)
                if math.isfinite(number):
                    result[i] = number
                    continue
            except OverflowError:
                pass
        errors.append(f'{label}[{i}] must be a finite real number.')
    return result


def _trajectory(data, solution):
    n = data['num_periods']
    errors = []
    if not isinstance(solution, dict):
        return [], [], ['The solution must contain state and control arrays.']
    rows = solution.get('state')
    if not _sequence(rows):
        rows = []
    if len(rows) != n:
        errors.append(f'state must contain {n} periods. Found {len(rows)}.')
    states = [_read_vector(rows[t], 2, f'state[{t}]', errors) for t in range(min(n, len(rows)))]
    controls = _read_vector(solution.get('control'), n - 1, 'control', errors)
    return states, controls, errors


def _check_equal(actual, expected, label, errors):
    tolerance = 1e-6 + 1e-6 * max(abs(actual), abs(expected))
    if not math.isfinite(expected) or abs(actual - expected) > tolerance:
        errors.append(f'{label} has value {actual!r}, expected {expected!r}.')


def check_solution(data, solution):
    states, controls, errors = _trajectory(data, solution)
    if not states:
        return errors
    for i, value in enumerate(states[0]):
        if value is not None:
            _check_equal(value, data['initial_state'][i], f'Initial state component {i + 1}', errors)
    h = data['step_size']
    for t in range(len(states) - 1):
        first, second = states[t]
        if first is None or second is None:
            continue
        next_first, next_second = states[t + 1]
        if next_first is not None:
            _check_equal(next_first, first + h * second, f'Period {t + 2} component 1', errors)
        if next_second is not None and controls[t] is not None:
            expected = second - h * first + h * controls[t]
            _check_equal(next_second, expected, f'Period {t + 2} component 2', errors)
    return errors


def solution_objective(data, solution):
    states, controls, errors = _trajectory(data, solution)
    if errors:
        raise ValueError(' '.join(errors))
    scale = data['stage_cost_multiplier']
    first_weight, second_weight = (scale * w for w in data['state_cost_weights'])
    control_weight = scale * data['control_cost_weight']
    try:
        return math.fsum(
            first_weight * first * first + second_weight * second * second + control_weight * action * action
            for (first, second), action in zip(states[1:], controls)
        )
    except OverflowError:
        return math.inf


def random_solutions(data, seed, count):
    rng = random.Random(seed)
    n = data['num_periods']
    h = data['step_size']
    solutions = []
    for _ in range(min(count, 1) if n == 1 else count):
        states = [list(data['initial_state'])]
        controls = []
        bias = rng.uniform(-20.0, 20.0)
        amplitude = rng.uniform(0.0, 20.0)
        for t in range(n - 1):
            action = bias + amplitude * rng.uniform(-1.0, 1.0)
            first, second = states[t]
            controls.append(action)
            states.append([first + h * second, second - h * first + h * action])
        solutions.append({'state': states, 'control': controls})
    return solutions
