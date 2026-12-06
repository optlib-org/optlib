import math
import random
import numpy as np


OBJECTIVE_SENSE = 'minimize'
ABS_TOL = 1e-6
REL_TOL = 1e-6


def _dimension(data):
    n = data.get('n') if isinstance(data, dict) else None
    if isinstance(n, (bool, np.bool_)) or not isinstance(n, (int, np.integer)) or n < 1:
        raise ValueError('n must be a positive integer.')
    return int(n)


def _close(a, b):
    return abs(a - b) <= ABS_TOL + REL_TOL * max(abs(a), abs(b))


def _weights(solution, n):
    x = solution.get('x') if isinstance(solution, dict) else None
    if not isinstance(x, (list, tuple, np.ndarray)) or np.ndim(x) != 1 or len(x) != n:
        raise ValueError(f'x must be a vector of {n} weights.')
    return x


def check_solution(data, solution):
    try:
        n = _dimension(data)
        x = _weights(solution, n)
    except (TypeError, ValueError):
        return ['x must be a vector with one weight for each of the n coordinates.']

    issues = []
    values = []
    for i, raw in enumerate(x):
        if isinstance(raw, (bool, np.bool_)) or not isinstance(raw, (int, float, np.integer, np.floating)):
            issues.append(f'x[{i}] must be a finite real weight.')
            continue
        try:
            value = float(raw)
        except OverflowError:
            value = math.inf
        if not math.isfinite(value):
            issues.append(f'x[{i}] must be a finite real weight.')
            continue
        values.append(value)
        if value < 0.0 and not _close(value, 0.0):
            issues.append(f'x[{i}] is below zero.')
        if value > 1.0 and not _close(value, 1.0):
            issues.append(f'x[{i}] exceeds one.')

    if len(values) != n:
        issues.append('The unit-sum equality requires a finite weight at every coordinate.')
    else:
        try:
            total = math.fsum(values)
            unit_sum = _close(total, 1.0)
        except OverflowError:
            # Binary floats admit an exact common denominator, even if partial sums overflow.
            ratios = [value.as_integer_ratio() for value in values]
            denominator = max(d for _, d in ratios)
            numerator = sum(p * (denominator // d) for p, d in ratios)
            unit_sum = abs(numerator) <= 2 * denominator and _close(numerator / denominator, 1.0)
        if not unit_sum:
            issues.append('The weights must sum to one.')
    return issues


def _matrix(data, n):
    q = np.asarray(data.get('quadratic_coefficients'))
    if q.shape != (n, n) or q.dtype.kind not in 'iuf':
        raise ValueError(f'Expected an {n} by {n} real matrix.')
    q = np.asarray(q, dtype=float)
    if not np.isfinite(q).all():
        raise ValueError('Every coefficient must be finite.')
    return q


def solution_objective(data, solution):
    n = _dimension(data)
    q = _matrix(data, n)
    x = np.asarray(_weights(solution, n), dtype=float)
    return float(x @ (q @ x))


def check_objects(data):
    name = 'Quadratic coefficient matrix (quadratic_coefficients)'
    try:
        n = _dimension(data)
        q = _matrix(data, n)
    except (TypeError, ValueError, OverflowError) as error:
        return [f'{name}: symmetry cannot be checked. {error}',
                f'{name}: indefiniteness cannot be checked. {error}']

    issues = []
    with np.errstate(over='ignore'):
        differences = np.abs(q - q.T)
        allowance = ABS_TOL + REL_TOL * np.maximum(np.abs(q), np.abs(q.T))
        mismatches = differences > allowance
    symmetric = not mismatches.any()
    if not symmetric:
        i, j = np.unravel_index(np.argmax(mismatches), q.shape)
        issues.append(f'{name}: symmetry fails at [{i},{j}] and [{j},{i}].')

    # Opposite diagonal signs give two explicit curvature witnesses for symmetric Q.
    diagonal = q.diagonal()
    if symmetric and diagonal.min() < 0.0 < diagonal.max():
        return issues
    scale = float(np.max(np.abs(q)))
    scaled = q / scale if scale else q
    try:
        if symmetric:
            eigenvalues = np.linalg.eigvalsh((scaled + scaled.T) * 0.5)
        else:
            spectrum = np.linalg.eigvals(scaled)
            eigenvalues = spectrum.real[spectrum.imag == 0.0]
    except np.linalg.LinAlgError:
        issues.append(f'{name}: the eigenvalue computation could not verify indefiniteness.')
        return issues
    if eigenvalues.size:
        roundoff = n * np.finfo(float).eps * np.max(np.abs(eigenvalues))
        if eigenvalues.min() < -roundoff and eigenvalues.max() > roundoff:
            return issues
    issues.append(f'{name}: indefiniteness requires both a positive and a negative eigenvalue.')
    return issues


def random_solutions(data, seed, count):
    n = _dimension(data)
    if count <= 0:
        return []
    if n == 1:
        return [{'x': [1.0]}]
    rng = random.Random(seed)
    vertices = list(range(n))
    rng.shuffle(vertices)
    solutions = []
    seen = set()
    while len(solutions) < count:
        mode = len(solutions) % 3
        x = [0.0] * n
        if mode == 0 and vertices:
            x[vertices.pop()] = 1.0
        else:
            size = n if mode == 1 else rng.randint(2, n)
            support = rng.sample(range(n), size)
            masses = [-math.log1p(-rng.random()) for _ in support]
            total = math.fsum(masses)
            if total == 0.0:
                continue
            for i, mass in zip(support, masses):
                x[i] = mass / total
        key = tuple(x)
        if key not in seen:
            seen.add(key)
            solutions.append({'x': x})
    return solutions
