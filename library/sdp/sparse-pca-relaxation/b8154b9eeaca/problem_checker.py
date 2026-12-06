import math
import random

import numpy as np


OBJECTIVE_SENSE = 'maximize'

# DIMACS-style relative errors, as the library measures an SDP solution: the linear requirements' violations,
# ||v||_2 / (1 + ||b||_1), and each semidefinite matrix's max(0, -smallest eigenvalue) / (1 + ||b||_1), with b the
# right-hand sides the requirements state (the unit trace and the budget k, ||b||_1 = 1 + k), must each be at most
# TOLERANCE.
TOLERANCE = 1e-5


def _square(value, size, name, issues):
    """The solution's matrix as a float array of the given order, or None with an issue."""
    try:
        array = np.array(value, dtype=float)
    except (TypeError, ValueError):
        issues.append(f'{name} must be a {size} x {size} matrix of numbers.')
        return None
    if array.shape != (size, size):
        issues.append(f'{name} must be a {size} x {size} matrix; found shape {array.shape}.')
        return None
    if not np.all(np.isfinite(array)):
        issues.append(f'{name} has entries that are not finite numbers.')
        return None
    return array


def _symmetric_psd(array, name, scale, issues):
    """Check symmetry and positive semidefiniteness; the symmetric part of the matrix."""
    magnitude = 1.0 + float(np.max(np.abs(array))) if array.size else 1.0
    asymmetry = float(np.max(np.abs(array - array.T))) if array.size else 0.0
    if asymmetry > TOLERANCE * magnitude:
        issues.append(f'{name} must be symmetric; its largest asymmetry |X_ij - X_ji| is {asymmetry:.3g}.')
    symmetric = (array + array.T) / 2.0
    smallest = float(np.linalg.eigvalsh(symmetric)[0]) if array.size else 0.0
    if max(0.0, -smallest) / scale > TOLERANCE:
        issues.append(f'{name} must be positive semidefinite; its smallest eigenvalue is {smallest:.6g} '
                      f'(relative error {max(0.0, -smallest) / scale:.3g} > {TOLERANCE:g}).')
    return symmetric


def check_solution(data, solution):
    n, k = int(data['n']), float(data['k'])
    if not isinstance(solution, dict) or 'component_matrix' not in solution:
        return ['The solution must be a dict with the key component_matrix.']
    issues = []
    matrix = _square(solution['component_matrix'], n, 'component_matrix', issues)
    if matrix is None:
        return issues
    scale = 1.0 + 1.0 + abs(k)  # 1 + ||b||_1 of the trace and the budget
    matrix = _symmetric_psd(matrix, 'component_matrix', scale, issues)
    trace = float(np.trace(matrix))
    absolute = float(np.sum(np.abs(matrix)))
    trace_violation = abs(trace - 1.0)
    budget_violation = max(0.0, absolute - k)
    total = math.hypot(trace_violation, budget_violation) / scale
    if total > TOLERANCE:
        reported = False
        if trace_violation / scale > TOLERANCE:
            issues.append(f'The trace of component_matrix must equal 1; it is {trace:.9g} '
                          f'(relative error {trace_violation / scale:.3g} > {TOLERANCE:g}).')
            reported = True
        if budget_violation / scale > TOLERANCE:
            issues.append(f'The sum of the absolute values of all entries must be at most k = {k:g}; it is '
                          f'{absolute:.9g} (relative error {budget_violation / scale:.3g} > {TOLERANCE:g}).')
            reported = True
        if not reported:
            issues.append(f'The trace and budget requirements together exceed the tolerance: relative error '
                          f'{total:.3g} > {TOLERANCE:g}.')
    return issues


def solution_objective(data, solution):
    """Tr(AX): the sum of covariance_matrix[i][j] * component_matrix[i][j] over all ordered pairs."""
    covariance = np.array(data['covariance_matrix'], dtype=float)
    matrix = np.array(solution['component_matrix'], dtype=float)
    return float(np.sum(covariance * matrix.T))


def random_solutions(data, seed, count):
    """Convex combinations of x x^T for unit vectors x with at most k nonzero entries: trace one, PSD, and
    sum |x_i x_j| = ||x||_1^2 <= (number of nonzeros) <= k, which a convex combination keeps."""
    n, k = int(data['n']), int(data['k'])
    rng = random.Random(seed)
    solutions = []
    for _ in range(max(0, int(count))):
        terms = rng.randint(1, 3)
        weights = [rng.random() + 0.1 for _ in range(terms)]
        total = math.fsum(weights)
        matrix = np.zeros((n, n))
        for weight in weights:
            support = rng.sample(range(n), rng.randint(1, max(1, min(k, n))))
            vector = np.zeros(n)
            for i in support:
                vector[i] = rng.gauss(0.0, 1.0) or 1.0
            vector /= np.linalg.norm(vector)
            matrix += (weight / total) * np.outer(vector, vector)
        matrix = (matrix + matrix.T) / 2.0
        matrix /= np.trace(matrix)
        solutions.append({'component_matrix': matrix.tolist()})
    return solutions
