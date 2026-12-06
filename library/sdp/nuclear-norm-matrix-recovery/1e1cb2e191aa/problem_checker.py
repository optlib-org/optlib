import random

import numpy as np


OBJECTIVE_SENSE = 'minimize'

# DIMACS-style relative errors, as the library measures an SDP solution: the linear requirements' violations,
# ||v||_2 / (1 + ||b||_1), and each semidefinite matrix's max(0, -smallest eigenvalue) / (1 + ||b||_1), with b the
# observations (the right-hand sides of A(X) = b), must each be at most TOLERANCE.
TOLERANCE = 1e-5


def _matrix(value, rows, cols, name, issues):
    """The solution's matrix as a float array of the given shape, or None with an issue."""
    try:
        array = np.array(value, dtype=float)
    except (TypeError, ValueError):
        issues.append(f'{name} must be a {rows} x {cols} matrix of numbers.')
        return None
    if array.shape != (rows, cols):
        issues.append(f'{name} must be a {rows} x {cols} matrix; found shape {array.shape}.')
        return None
    if not np.all(np.isfinite(array)):
        issues.append(f'{name} has entries that are not finite numbers.')
        return None
    return array


def _symmetric(array, name, issues):
    """Check symmetry; the symmetric part of the matrix."""
    magnitude = 1.0 + float(np.max(np.abs(array))) if array.size else 1.0
    asymmetry = float(np.max(np.abs(array - array.T))) if array.size else 0.0
    if asymmetry > TOLERANCE * magnitude:
        issues.append(f'{name} must be symmetric; its largest asymmetry is {asymmetry:.3g}.')
    return (array + array.T) / 2.0


def _psd(array, name, scale, issues):
    smallest = float(np.linalg.eigvalsh(array)[0]) if array.size else 0.0
    if max(0.0, -smallest) / scale > TOLERANCE:
        issues.append(f'{name} must be positive semidefinite; its smallest eigenvalue is {smallest:.6g} '
                      f'(relative error {max(0.0, -smallest) / scale:.3g} > {TOLERANCE:g}).')


def _measurements(data, vector):
    """A(X) for the column-major vector of X: one value per measurement."""
    count = int(data['measurement_count'])
    rows = data['measurement_coefficients'][:count]
    if count == 0:
        return np.zeros(0)
    if data['measurement_mode'] == 'entry':
        positions = np.array([int(row[0]) for row in rows], dtype=int)
        return vector[positions]
    return np.array(rows, dtype=float) @ vector


def check_solution(data, solution):
    m, n = int(data['num_rows']), int(data['num_cols'])
    keys = ('recovered_matrix', 'row_trace_matrix', 'column_trace_matrix')
    if not isinstance(solution, dict) or any(key not in solution for key in keys):
        return ['The solution must be a dict with the keys recovered_matrix, row_trace_matrix and column_trace_matrix.']
    issues = []
    recovered = _matrix(solution['recovered_matrix'], m, n, 'recovered_matrix', issues)
    rows = _matrix(solution['row_trace_matrix'], m, m, 'row_trace_matrix', issues)
    cols = _matrix(solution['column_trace_matrix'], n, n, 'column_trace_matrix', issues)
    if recovered is None or rows is None or cols is None:
        return issues
    observations = np.array(data['observations'][:int(data['measurement_count'])], dtype=float)
    scale = 1.0 + float(np.sum(np.abs(observations)))  # 1 + ||b||_1
    rows = _symmetric(rows, 'row_trace_matrix', issues)
    cols = _symmetric(cols, 'column_trace_matrix', issues)
    block = np.block([[rows, recovered], [recovered.T, cols]])
    _psd(block, 'The block matrix [[W1, X], [X^T, W2]]', scale, issues)
    residuals = np.abs(_measurements(data, recovered.flatten(order='F')) - observations)
    error = float(np.linalg.norm(residuals)) / scale
    if error > TOLERANCE:
        worst = int(np.argmax(residuals))
        issues.append(f'Every measurement must satisfy (A(X))_k = b_k; relative error {error:.3g} > {TOLERANCE:g}, '
                      f'worst at measurement {worst} with residual {residuals[worst]:.6g}.')
    return issues


def solution_objective(data, solution):
    """The nuclear norm of X: the sum of its singular values."""
    recovered = np.array(solution['recovered_matrix'], dtype=float)
    if recovered.size == 0:
        return 0.0
    return float(np.sum(np.linalg.svd(recovered, compute_uv=False)))


def random_solutions(data, seed, count):
    """Matrices meeting A(X) = b (a random matrix corrected onto the affine set by least squares, or random entries
    with the sampled ones fixed), each with W1 = c U S U^T + e1 I and W2 = V S V^T / c + e2 I from the SVD X = U S V^T,
    so that [[W1, X], [X^T, W2]] is positive semidefinite."""
    m, n = int(data['num_rows']), int(data['num_cols'])
    p = int(data['measurement_count'])
    observations = np.array(data['observations'][:p], dtype=float)
    rng = random.Random(seed)
    count = max(0, int(count))
    guesses = [np.array([rng.gauss(0.0, rng.uniform(0.2, 2.0)) for _ in range(m * n)]) for _ in range(count)]
    vectors = []
    if p and data['measurement_mode'] == 'entry':
        positions = [int(row[0]) for row in data['measurement_coefficients'][:p]]
        for guess in guesses:
            vector = guess.copy()
            vector[positions] = observations
            vectors.append(vector)
    elif p and guesses:
        operator = np.array(data['measurement_coefficients'][:p], dtype=float)
        targets = np.column_stack([observations - operator @ guess for guess in guesses])
        corrections = np.linalg.lstsq(operator, targets, rcond=None)[0]
        vectors = [guess + corrections[:, k] for k, guess in enumerate(guesses)]
    else:
        vectors = guesses
    solutions = []
    for vector in vectors:
        recovered = vector.reshape((n, m)).T  # column-major: entry (i, j) at i + m j
        left, singular, right = np.linalg.svd(recovered, full_matrices=False)
        factor = rng.uniform(0.5, 2.0)
        rows = factor * (left * singular) @ left.T + rng.uniform(0.0, 0.5) * np.eye(m)
        cols = (right.T * singular) @ right / factor + rng.uniform(0.0, 0.5) * np.eye(n)
        solutions.append({'recovered_matrix': recovered.tolist(),
                          'row_trace_matrix': ((rows + rows.T) / 2.0).tolist(),
                          'column_trace_matrix': ((cols + cols.T) / 2.0).tolist()})
    return solutions
