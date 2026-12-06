import math
import random

OBJECTIVE_SENSE = 'minimize'


def _dimensions(data):
    n = data.get('n')
    k = data.get('k')
    if type(n) is not int or type(k) is not int or min(n, k) < 1:
        raise ValueError('n and k must both be positive integers.')
    return n, k


def _finite_real(value):
    return type(value) is int or (isinstance(value, float) and math.isfinite(value))


def _scaled_integers(values):
    # Every finite binary float has a power-of-two denominator. A common
    # denominator lets signed binomial terms cancel exactly, even at high k.
    ratios = [value.as_integer_ratio() for value in values]
    denominator = max(d for _, d in ratios)
    return [p * (denominator // d) for p, d in ratios], denominator


def _coefficients(k):
    coefficient = -1 if k % 2 else 1
    result = [coefficient]
    for r in range(k):
        coefficient = -coefficient * (k - r) // (r + 1)
        result.append(coefficient)
    return result


def check_solution(data, solution):
    try:
        n, k = _dimensions(data)
    except ValueError as error:
        return [str(error)]
    size = n + k
    values = solution.get('fitted_values') if isinstance(solution, dict) else None
    if not isinstance(values, (list, tuple)):
        return [f'fitted_values must be an ordered sequence of {size} real values.']
    issues = []
    if len(values) != size:
        issues.append(f'Expected {size} fitted values, received {len(values)}.')
    usable = values[:size]
    valid = [_finite_real(value) for value in usable]
    for i, ok in enumerate(valid, 1):
        if not ok:
            issues.append(f'Fitted value {i} must be a finite real number.')
    if len(usable) <= k:
        return issues
    scaled, denominator = _scaled_integers([v if ok else 0 for v, ok in zip(usable, valid)])
    coefficients = _coefficients(k)
    for j in range(len(usable) - k):
        if not all(valid[j:j + k + 1]):
            continue
        difference = sum(a * v for a, v in zip(coefficients, scaled[j:j + k + 1]))
        # For a negative residual d, the allowed violation is
        # -d <= 1e-6 + 1e-6 * abs(d), equivalently 999999 * (-d) <= 1.
        if difference < 0 and 999999 * (-difference) > denominator:
            issues.append(f'Window {j + 1} through {j + k + 1} has a negative order-{k} forward difference beyond tolerance.')
    return issues


def solution_objective(data, solution):
    n, k = _dimensions(data)
    size = n + k
    fitted = solution['fitted_values']
    observed = data['ci']
    for values in (fitted, observed):
        if not isinstance(values, (list, tuple)) or len(values) != size:
            raise ValueError(f'The objective requires {size} fitted values and {size} observations.')
        if not all(_finite_real(v) for v in values):
            raise ValueError('The objective requires finite real fitted values and observations.')
    scaled, denominator = _scaled_integers([*fitted, *observed])
    squared_error = sum((scaled[i] - scaled[size + i]) ** 2 for i in range(size))
    try:
        return squared_error / (2 * denominator * denominator)
    except OverflowError:
        return math.inf


def check_objects(data):
    points = data.get('ti')
    if not isinstance(points, (list, tuple)):
        points = ()
    try:
        n, k = _dimensions(data)
    except ValueError as error:
        return [f'Sample point {i + 1} has an unverifiable grid coordinate because {error}' for i in range(len(points))] or [str(error)]
    size = n + k
    issues = []
    for i in range(max(size, len(points))):
        if i >= size:
            issues.append(f'Sample point {i + 1} is outside the prescribed grid of {size} points.')
        elif i >= len(points) or not _finite_real(points[i]):
            issues.append(f'Sample point {i + 1} lacks a finite real grid coordinate.')
        else:
            # Compare the actual coordinate p/q with the exact target i/(size-1).
            p, q = points[i].as_integer_ratio()
            actual = p * (size - 1)
            expected = i * q
            unit = q * (size - 1)
            if 1000000 * abs(actual - expected) > unit + max(abs(actual), expected):
                issues.append(f'Sample point {i + 1} must have grid coordinate {i}/{size - 1}.')
    return issues


def random_solutions(data, seed, count):
    n, k = _dimensions(data)
    rng = random.Random(seed)
    result = []
    for _ in range(count):
        # Start with nonnegative order-k differences. Each cumulative sum
        # restores one lower order with a freely chosen initial value.
        values = [rng.random() if rng.randrange(3) else 0.0 for _ in range(n)]
        for order in range(k, 0, -1):
            total = rng.uniform(-1.0, 1.0)
            integrated = [total]
            scale = rng.uniform(0.5, 2.0) / len(values)
            for value in values:
                total += scale * value
                integrated.append(total)
            values = integrated
        candidate = {'fitted_values': values}
        if check_solution(data, candidate):
            # High-order differencing can magnify rounding from integration.
            # An integer affine sequence plus a positive final increment gives
            # an exactly feasible alternative at every order.
            start = rng.randrange(-2**40, 2**40)
            slope = rng.randrange(1, 129) if k == 1 else rng.randrange(-128, 129)
            values = [start + slope * i for i in range(n + k)]
            values[-1] += rng.randrange(1, 129)
            candidate = {'fitted_values': values}
        result.append(candidate)
    return result
