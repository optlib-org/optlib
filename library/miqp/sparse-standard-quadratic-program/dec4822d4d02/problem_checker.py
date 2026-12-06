import math
import random
import numpy as np

OBJECTIVE_SENSE = 'minimize'
ABS_TOL = 1e-6
REL_TOL = 1e-6


def _exceeds(left, right):
    tolerance = ABS_TOL + REL_TOL * max(abs(left), abs(right))
    return left - right > tolerance


def _check_sum(values, bound, equality, message, errors):
    if any(value is None for value in values):
        return
    try:
        total = math.fsum(values)
    except OverflowError:
        errors.append(message)
        return
    if _exceeds(total, bound) or (equality and _exceeds(bound, total)):
        errors.append(message)


def _read_vector(solution, field, n, errors):
    raw = solution.get(field)
    if isinstance(raw, np.ndarray) and raw.ndim == 1:
        raw = raw.tolist()
    if not isinstance(raw, (list, tuple)) or len(raw) != n:
        errors.append(f'{field} must be a vector of length {n}.')
        return [None] * n
    values = []
    for i, entry in enumerate(raw):
        value = None
        if isinstance(entry, (int, float, np.integer, np.floating, np.bool_)):
            try:
                number = float(entry)
                if math.isfinite(number):
                    value = number
            except OverflowError:
                pass
        if value is None:
            errors.append(f'{field}[{i}] must be a finite real number.')
        values.append(value)
    return values


def check_solution(data, solution):
    n = data['n']
    k = data['cardinality']
    if not isinstance(solution, dict):
        return ['The solution must supply the x and z vectors.']
    errors = []
    x = _read_vector(solution, 'x', n, errors)
    z = _read_vector(solution, 'z', n, errors)
    for i in range(n):
        weight, indicator = x[i], z[i]
        if weight is not None and _exceeds(0.0, weight):
            errors.append(f'x[{i}] must be nonnegative.')
        if indicator is not None:
            nearest = 0.0 if indicator <= 0.5 else 1.0
            if _exceeds(max(indicator, nearest), min(indicator, nearest)):
                errors.append(f'z[{i}] must be binary.')
        if weight is not None and indicator is not None and _exceeds(weight, indicator):
            errors.append(f'x[{i}] exceeds z[{i}].')
    _check_sum(x, 1.0, True, 'The weights must sum to one.', errors)
    _check_sum(z, k, False, f'The indicator sum exceeds {k}.', errors)
    return errors


def solution_objective(data, solution):
    n = data['n']
    q = data['q']
    x = [float(solution['x'][i]) for i in range(n)]
    support = [i for i in range(n) if x[i] != 0.0]
    return math.fsum(x[i] * q[i][j] * x[j] for i in support for j in support)


def random_solutions(data, seed, count):
    n = data['n']
    k = data['cardinality']
    rng = random.Random(seed)
    results = []
    if count <= 0:
        return results
    if k == 1:
        for i in rng.sample(range(n), min(n, count)):
            x = [0.0] * n
            z = [0] * n
            x[i], z[i] = 1.0, 1
            results.append({'x': x, 'z': z})
        return results

    seen = set()
    while len(results) < count:
        selected_count = rng.randint(1, k)
        selected = rng.sample(range(n), selected_count)
        support_size = rng.randint(1, selected_count)
        masses = [1.0 - rng.random() for _ in range(support_size)]
        total = math.fsum(masses)
        x = [0.0] * n
        z = [0] * n
        for i in selected:
            z[i] = 1
        for i, mass in zip(selected, masses):
            x[i] = mass / total
        key = (tuple(x), tuple(z))
        if key not in seen:
            seen.add(key)
            results.append({'x': x, 'z': z})
    return results
