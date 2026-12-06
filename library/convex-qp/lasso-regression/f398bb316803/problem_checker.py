import math
import random
import numpy as np


OBJECTIVE_SENSE = 'minimize'
ABS_TOL = 1e-6
REL_TOL = 1e-6


def _sequence(value):
    return isinstance(value, (list, tuple)) or (isinstance(value, np.ndarray) and value.ndim > 0)


def _size(data, field):
    value = data.get(field)
    if isinstance(value, (bool, np.bool_)) or not isinstance(value, (int, np.integer)) or value < 0:
        raise ValueError(f'{field} must be a nonnegative integer.')
    return int(value)


def _real(value):
    if isinstance(value, (bool, np.bool_)) or not isinstance(value, (int, float, np.integer, np.floating)):
        raise ValueError('Expected a finite real number.')
    try:
        value = float(value)
    except OverflowError as error:
        raise ValueError('Number exceeds the supported floating-point range.') from error
    if not math.isfinite(value):
        raise ValueError('Expected a finite real number.')
    return value


def _vector(value, size, name):
    if not _sequence(value) or len(value) != size or (isinstance(value, np.ndarray) and value.ndim != 1):
        raise ValueError(f'{name} must be a vector of length {size}.')
    try:
        return np.array([_real(item) for item in value], dtype=np.longdouble)
    except ValueError as error:
        raise ValueError(f'{name} must contain finite real numbers.') from error


def _bound(data):
    try:
        bound = _real(data.get('l1_bound'))
    except ValueError as error:
        raise ValueError('l1_bound must be a finite nonnegative real number.') from error
    if bound < 0:
        raise ValueError('l1_bound must be nonnegative.')
    return bound


def _exceeds(left, right):
    tolerance = ABS_TOL + REL_TOL * np.maximum(np.abs(left), np.abs(right))
    return left - right > tolerance


def _indices(mask):
    return ', '.join(str(int(j) + 1) for j in np.flatnonzero(mask))


def check_solution(data, solution):
    issues = []
    try:
        p = _size(data, 'n_predictors')
    except ValueError as error:
        return [str(error)]
    if not isinstance(solution, dict):
        return ['The solution must supply beta_plus, beta_minus and beta as named vectors.']
    vectors = {}
    for field in ('beta_plus', 'beta_minus', 'beta'):
        try:
            vectors[field] = _vector(solution.get(field), p, field)
        except ValueError as error:
            issues.append(str(error))
    for field in ('beta_plus', 'beta_minus'):
        if field in vectors:
            negative = _exceeds(0, vectors[field])
            if np.any(negative):
                issues.append(f'{field} violates nonnegativity at predictors {_indices(negative)}.')
    try:
        bound = _bound(data)
    except ValueError as error:
        issues.append(str(error))
        bound = None
    if 'beta_plus' in vectors and 'beta_minus' in vectors:
        plus, minus = vectors['beta_plus'], vectors['beta_minus']
        fitted = plus - minus
        if 'beta' in vectors:
            reported = vectors['beta']
            mismatch = _exceeds(reported, fitted) | _exceeds(fitted, reported)
            if np.any(mismatch):
                issues.append(f'beta differs from beta_plus minus beta_minus at predictors {_indices(mismatch)}.')
        if bound is not None:
            over = []
            if _exceeds(np.abs(fitted).sum(), bound):
                over.append('sum of absolute fitted coefficients')
            if _exceeds(plus.sum() + minus.sum(), bound):
                over.append('sum of both coefficient parts')
            if over:
                issues.append('l1_bound is exceeded by the ' + ' and the '.join(over) + '.')
    return issues


def solution_objective(data, solution):
    n = _size(data, 'n_observations')
    p = _size(data, 'n_predictors')
    plus = _vector(solution.get('beta_plus'), p, 'beta_plus')
    minus = _vector(solution.get('beta_minus'), p, 'beta_minus')
    fitted = plus - minus
    response = _vector(data.get('response'), n, 'response')
    rows = data.get('design_matrix')
    if not _sequence(rows) or len(rows) != n:
        raise ValueError(f'design_matrix must have {n} observation rows.')
    residuals = np.empty(n, dtype=np.longdouble)
    for i, row in enumerate(rows):
        predictors = _vector(row, p, f'design_matrix row {i + 1}')
        residuals[i] = response[i] - predictors @ fitted
    return float(residuals @ residuals)


def check_objects(data):
    issues = []
    rows = data.get('design_matrix')
    rows = rows if _sequence(rows) else ()
    widths = [len(row) if _sequence(row) else 0 for row in rows]
    try:
        n = _size(data, 'n_observations')
    except ValueError as error:
        issues.append(str(error))
        n = None
    try:
        p = _size(data, 'n_predictors')
    except ValueError as error:
        issues.append(str(error))
        p = None
    widest = max(widths, default=0)
    if p is not None and widest > p:
        issues.append(f'design_matrix contains predictor columns beyond the declared {p}.')
    for j in range(max(p or 0, widest)):
        name = f'Predictor column {j + 1}'
        if n is None or n == 0 or len(rows) != n or any(width <= j for width in widths):
            issues.append(f'{name} lacks the observation values required to verify zero mean and unit Euclidean length.')
            continue
        try:
            values = _vector([row[j] for row in rows], n, name)
        except ValueError:
            issues.append(f'{name} requires finite real entries to verify zero mean and unit Euclidean length.')
            continue
        failures = []
        if _exceeds(abs(values.mean()), 0):
            failures.append('zero sample mean')
        length = np.sqrt(values @ values)
        if _exceeds(length, 1) or _exceeds(1, length):
            failures.append('unit Euclidean length')
        if failures:
            issues.append(f'{name} violates ' + ' and '.join(failures) + '.')
    try:
        if n is None or n == 0:
            raise ValueError('A positive observation count is required to compute a mean.')
        response = _vector(data.get('response'), n, 'response')
    except ValueError as error:
        issues.append(f'The response vector cannot be checked for zero sample mean. {error}')
    else:
        if _exceeds(abs(response.mean()), 0):
            issues.append('The response vector violates zero sample mean.')
    return issues


def random_solutions(data, seed, count):
    if count <= 0:
        return []
    p = _size(data, 'n_predictors')
    bound = _bound(data)
    zero = {'beta_plus': [0.0] * p, 'beta_minus': [0.0] * p, 'beta': [0.0] * p}
    if p == 0 or bound == 0:
        return [zero]
    rng = random.Random(seed)
    samples = []
    seen = set()
    for attempt in range(4 * count + 8):
        plus = [0.0] * p
        minus = [0.0] * p
        support = rng.sample(range(p), rng.randint(1, p))
        weights = [rng.expovariate(1.0) for _ in support]
        total = math.fsum(weights)
        if total == 0:
            continue
        budget = bound if attempt % 3 == 1 else rng.random() * bound
        for j, weight in zip(support, weights):
            amount = budget * (weight / total)
            if attempt % 3 == 2:
                plus[j] = amount * rng.random()
                minus[j] = amount - plus[j]
            elif rng.getrandbits(1):
                plus[j] = amount
            else:
                minus[j] = amount
        key = (tuple(plus), tuple(minus))
        if key in seen:
            continue
        candidate = {'beta_plus': plus, 'beta_minus': minus, 'beta': [u - v for u, v in zip(plus, minus)]}
        if not check_solution(data, candidate):
            samples.append(candidate)
            seen.add(key)
            if len(samples) == count:
                break
    return samples or [zero]
