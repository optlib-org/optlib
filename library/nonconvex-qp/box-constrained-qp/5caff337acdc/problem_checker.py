import math
import random
import numpy as np


OBJECTIVE_SENSE = 'maximize'
ABS_TOL = 1e-6
REL_TOL = 1e-6


def _integer(value):
    return isinstance(value, (int, np.integer)) and not isinstance(value, (bool, np.bool_))


def _finite_real(value):
    return _integer(value) or (isinstance(value, (float, np.floating)) and bool(np.isfinite(value)))


def _sequence(value):
    return isinstance(value, (list, tuple)) or (isinstance(value, np.ndarray) and value.ndim >= 1)


def _dimension(data):
    n = data.get('n')
    if not _integer(n) or n < 0:
        raise ValueError('n must be a nonnegative integer coordinate count.')
    return int(n)


def check_solution(data, solution):
    try:
        n = _dimension(data)
    except ValueError as error:
        return [str(error)]
    x = solution.get('x') if isinstance(solution, dict) else None
    if not _sequence(x) or (isinstance(x, np.ndarray) and x.ndim != 1):
        return [f'x must be a vector of {n} real coordinates.']
    errors = []
    if len(x) != n:
        errors.append(f'x has {len(x)} coordinates, but n is {n}.')
    for i, value in enumerate(x[:n]):
        if not _finite_real(value):
            errors.append(f'x[{i}] must be a finite real number.')
        elif value < -ABS_TOL:
            errors.append(f'x[{i}] is below its lower bound of 0.')
        elif value > 1.0 + (ABS_TOL + REL_TOL):
            errors.append(f'x[{i}] exceeds its upper bound of 1.')
    return errors


def solution_objective(data, solution):
    n = _dimension(data)
    x = np.asarray(solution['x'], dtype=float)
    q = np.asarray(data['quadratic_coefficients'], dtype=float)
    c = np.asarray(data['linear_coefficients'], dtype=float)
    if x.shape != (n,) or c.shape != (n,) or q.shape != (n, n):
        raise ValueError('The dimensions of x, c and Q must agree with n.')
    return float(0.5 * (x @ q @ x) + c @ x)


def random_solutions(data, seed, count):
    n = _dimension(data)
    if count <= 0:
        return []
    if n == 0:
        return [{'x': []}]
    rng = random.Random(seed)
    solutions = [{'x': []} for _ in range(count)]
    for _ in range(n):
        values = [(k + rng.random()) / count for k in range(count)]
        if count >= 2:
            values[0] = 0.0
            values[-1] = 1.0
        rng.shuffle(values)
        for solution, value in zip(solutions, values):
            solution['x'].append(value)
    return solutions


def _as_ratio(value):
    if _integer(value):
        return int(value), 1
    return value.as_integer_ratio()


def _symmetric_indefinite(q):
    size = len(q)
    positive = any(q[i][i] > 0 for i in range(size))
    negative = any(q[i][i] < 0 for i in range(size))
    if positive and negative:
        return True
    if not positive and not negative:
        # A nonzero off-diagonal gives a two-coordinate restriction with both signs.
        return any(q[i][j] != 0 for i in range(size) for j in range(i))

    # Orient the matrix to have a positive diagonal entry. It already has a
    # positive direction, so it is indefinite exactly when the PSD test fails.
    sign = 1 if positive else -1
    ratios = [[_as_ratio(value) for value in row] for row in q]
    # Binary floating-point denominators are powers of two.
    scale = max(den for row in ratios for _, den in row)
    a = [[sign * num * (scale // den) for num, den in row] for row in ratios]
    previous = 1
    for k in range(size):
        pivot = a[k][k]
        if pivot < 0:
            return True
        if pivot == 0:
            if any(a[k][j] != 0 for j in range(k + 1, size)):
                return True
            continue
        # Fraction-free symmetric elimination preserves the signs of the
        # remaining Schur complement because every accepted pivot is positive.
        for i in range(k + 1, size):
            for j in range(i, size):
                a[i][j] = (pivot * a[i][j] - a[k][i] * a[k][j]) // previous
        previous = pivot
    return False


def check_objects(data):
    field = 'quadratic_coefficients'
    q = data.get(field)
    structure = f'{field} must be a real symmetric n-by-n matrix.'
    spectrum = f'{field} must have a strictly positive and a strictly negative eigenvalue.'
    if not _sequence(q) or (isinstance(q, np.ndarray) and q.ndim != 2):
        return [structure, spectrum + ' The matrix is missing or malformed.']
    size = len(q)
    for row in q:
        if not _sequence(row) or len(row) != size or not all(_finite_real(v) for v in row):
            return [structure, spectrum + ' A finite real square matrix is required to check the spectrum.']
    symmetric = all(q[i][j] == q[j][i] for i in range(size) for j in range(i))
    errors = []
    n = data.get('n')
    if not _integer(n) or size != n:
        errors.append(structure + f' Its order is {size} and the declared n is {n!r}.')
    elif not symmetric:
        errors.append(structure + ' Opposite off-diagonal entries differ.')
    if symmetric:
        indefinite = _symmetric_indefinite(q)
    else:
        # A malformed asymmetric matrix can still have real eigenvalues of both signs.
        try:
            eigenvalues = np.linalg.eigvals(np.asarray(q, dtype=float))
            real_values = eigenvalues.real[eigenvalues.imag == 0.0]
            indefinite = bool(np.any(real_values < 0) and np.any(real_values > 0))
        except (ValueError, OverflowError, np.linalg.LinAlgError):
            errors.append(spectrum + ' Its spectrum could not be evaluated.')
            return errors
    if not indefinite:
        errors.append(spectrum)
    return errors