import random
import numpy as np


OBJECTIVE_SENSE = 'minimize'


def _dimension(data):
    n = data.get('n')
    if isinstance(n, (bool, np.bool_)) or not isinstance(n, (int, np.integer)) or n < 1:
        raise ValueError('The ambiguity dimension n must be a positive integer.')
    return int(n)


def _sequence(value):
    return isinstance(value, (list, tuple)) or (isinstance(value, np.ndarray) and value.ndim > 0)


def _ratio(value):
    if isinstance(value, (int, np.integer)) and not isinstance(value, (bool, np.bool_)):
        return int(value), 1
    if isinstance(value, (float, np.floating)) and np.isfinite(value):
        return value.as_integer_ratio()
    raise ValueError('A finite real number is required.')


def check_solution(data, solution):
    try:
        n = _dimension(data)
    except ValueError as error:
        return [str(error)]
    counts = solution.get('a') if isinstance(solution, dict) else None
    if not _sequence(counts) or len(counts) != n:
        return [f'The vector a must assign one integer cycle count to each of the {n} ambiguities.']
    invalid = []
    for i, value in enumerate(counts):
        try:
            numerator, denominator = _ratio(value)
            lower, remainder = divmod(numerator, denominator)
            nearest = lower + int(2 * remainder > denominator)
            distance = abs(numerator - nearest * denominator)
            magnitude = max(abs(numerator), abs(nearest * denominator))
            if 1000000 * distance <= denominator + magnitude:
                continue
        except ValueError:
            pass
        invalid.append(str(i + 1))
    if invalid:
        return ['An integer cycle count is required at ambiguity indices ' + ', '.join(invalid) + '.']
    return []


def _scaled_covariance(data, n):
    matrix = data.get('covariance_matrix')
    if not _sequence(matrix) or len(matrix) != n or any(not _sequence(row) or len(row) != n for row in matrix):
        raise ValueError(f'The ambiguity covariance matrix must be a real {n}-by-{n} matrix to check symmetry and positive definiteness.')
    try:
        ratios = [[_ratio(value) for value in row] for row in matrix]
    except ValueError as error:
        raise ValueError('The ambiguity covariance matrix requires finite real entries to check symmetry and positive definiteness.') from error
    scale = max(den for row in ratios for _, den in row)
    work = [[num * (scale // den) for num, den in row] for row in ratios]
    for i in range(n):
        work[i][i] *= 2
        for j in range(i + 1, n):
            upper, lower = work[i][j], work[j][i]
            if 1000000 * abs(upper - lower) > scale + max(abs(upper), abs(lower)):
                raise ValueError(f'The ambiguity covariance matrix violates symmetry at indices {i + 1} and {j + 1}.')
            work[i][j] = work[j][i] = upper + lower
    return work, 2 * scale


def _eliminate(work, n):
    # Fraction-free elimination computes successive leading principal minors.
    previous = 1
    size = len(work)
    for k in range(n):
        pivot = work[k][k]
        if pivot <= 0:
            raise ValueError(f'The ambiguity covariance matrix violates positive definiteness at leading principal minor {k + 1}.')
        for i in range(k + 1, size):
            cross = work[k][i]
            for j in range(i, size):
                work[i][j] = (pivot * work[i][j] - cross * work[k][j]) // previous
        previous = pivot
    return previous


def check_objects(data):
    try:
        n = _dimension(data)
    except ValueError:
        return ['Checking the ambiguity covariance matrix dimensions requires a positive integer n.']
    try:
        work, _ = _scaled_covariance(data, n)
        _eliminate(work, n)
    except ValueError as error:
        return [str(error)]
    return []


def solution_objective(data, solution):
    n = _dimension(data)
    work, matrix_scale = _scaled_covariance(data, n)
    counts = solution['a']
    estimate = data['real_vector']
    if not _sequence(counts) or not _sequence(estimate) or len(counts) != n or len(estimate) != n:
        raise ValueError(f'Both a and real_vector must have length {n}.')
    residuals = []
    for count, center in zip(counts, estimate):
        a_num, a_den = _ratio(count)
        c_num, c_den = _ratio(center)
        den = max(a_den, c_den)
        residuals.append((a_num * (den // a_den) - c_num * (den // c_den), den))
    residual_scale = max(den for _, den in residuals)
    border = [num * (residual_scale // den) for num, den in residuals]
    for row, value in zip(work, border):
        row.append(value)
    work.append(border + [0])
    determinant = _eliminate(work, n)
    # The bordered determinant divided by the covariance determinant gives
    # the negative squared Mahalanobis distance after undoing the two scales.
    try:
        return (-work[n][n] * matrix_scale) / (determinant * residual_scale ** 2)
    except OverflowError:
        return float('inf')


def random_solutions(data, seed, count):
    if count <= 0:
        return []
    n = _dimension(data)
    center = [int(round(value)) for value in data['real_vector']]
    rng = random.Random(seed)
    seen = set()
    solutions = []
    for _ in range(count):
        radius = 1
        while True:
            candidate = tuple(center[i] + rng.randint(-radius, radius) for i in range(n))
            if candidate not in seen:
                break
            radius *= 2
        seen.add(candidate)
        solutions.append({'a': list(candidate)})
    return solutions
