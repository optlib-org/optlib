import math
import random
import numpy as np

OBJECTIVE_SENSE = 'maximize'
ABS_TOL = 1e-6
REL_TOL = 1e-6


def _game(data):
    shape = (data['m'], data['n'])
    a = np.asarray(data['row_payoffs'], dtype=np.longdouble)
    b = np.asarray(data['column_payoffs'], dtype=np.longdouble)
    if a.shape != shape or b.shape != shape:
        raise ValueError('Both payoff matrices must have shape (m, n).')
    return a, b


def _field(solution, name, shape):
    value = np.asarray(solution[name])
    if value.shape != shape or value.dtype.kind not in 'iuf' or not np.all(np.isfinite(value)):
        raise ValueError(name)
    value = value.astype(np.longdouble, copy=False)
    return value[()] if shape == () else value


def _exceeds(left, right):
    tolerance = ABS_TOL + REL_TOL * np.maximum(np.abs(left), np.abs(right))
    return left - right > tolerance


def check_solution(data, solution):
    a, b = _game(data)
    m, n = a.shape
    errors = []
    fields = {}
    for name, shape in (('x', (m,)), ('y', (n,)), ('alpha', ()), ('beta', ())):
        try:
            fields[name] = _field(solution, name, shape)
        except (KeyError, IndexError, TypeError, ValueError, OverflowError):
            expected = f'a vector of {shape[0]} finite real numbers' if shape else 'a finite real scalar'
            errors.append(f'{name} must be {expected}.')

    for name in ('x', 'y'):
        if name in fields:
            weights = fields[name]
            for index in np.flatnonzero(_exceeds(0, weights)):
                errors.append(f'{name}[{index + 1}] is negative.')
            total = np.sum(weights)
            if _exceeds(total, 1) or _exceeds(1, total):
                errors.append(f'The probabilities in {name} must sum to one.')

    if 'y' in fields and 'alpha' in fields:
        row_values = a @ fields['y']
        for i in np.flatnonzero(_exceeds(row_values, fields['alpha'])):
            errors.append(f'The payoff of row {i + 1} against y exceeds alpha.')
    if 'x' in fields and 'beta' in fields:
        column_values = b.T @ fields['x']
        for j in np.flatnonzero(_exceeds(column_values, fields['beta'])):
            errors.append(f'The payoff of column {j + 1} against x exceeds beta.')
    return errors


def solution_objective(data, solution):
    a, b = _game(data)
    m, n = a.shape
    x = _field(solution, 'x', (m,))
    y = _field(solution, 'y', (n,))
    alpha = _field(solution, 'alpha', ())
    beta = _field(solution, 'beta', ())
    return float(x @ ((a + b) @ y) - (alpha + beta))


def _strategy(size, rng):
    support_size = rng.choice((1, rng.randint(1, size), size))
    support = rng.sample(range(size), support_size)
    weights = [rng.expovariate(1.0) for _ in support]
    total = math.fsum(weights)
    strategy = [0.0] * size
    if total == 0:
        strategy[support[0]] = 1.0
    else:
        for index, weight in zip(support, weights):
            strategy[index] = weight / total
    return strategy


def _bound(best, loose, rng):
    best = float(best)
    if loose:
        value = best + rng.uniform(0.125, 1.0) * max(1.0, abs(best))
        if math.isfinite(value):
            return value
    return best


def random_solutions(data, seed, count):
    if count <= 0:
        return []
    a, b = _game(data)
    m, n = a.shape
    rng = random.Random(seed)
    results = []
    seen = set()
    for attempt in range(4 * count + 4):
        x = _strategy(m, rng)
        y = _strategy(n, rng)
        alpha = _bound(np.max(a @ y), attempt % 4 in (1, 3), rng)
        beta = _bound(np.max(b.T @ x), attempt % 4 in (2, 3), rng)
        key = (tuple(x), tuple(y), alpha, beta)
        if key in seen:
            continue
        candidate = {'x': x, 'y': y, 'alpha': alpha, 'beta': beta}
        if not check_solution(data, candidate):
            seen.add(key)
            results.append(candidate)
            if len(results) == count:
                break
    return results
