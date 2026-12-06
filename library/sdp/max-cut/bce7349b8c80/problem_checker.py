import random

import numpy as np


OBJECTIVE_SENSE = 'maximize'

# DIMACS-style relative errors, as the library measures an SDP solution: the linear requirements' violations,
# ||v||_2 / (1 + ||b||_1), and each semidefinite matrix's max(0, -smallest eigenvalue) / (1 + ||b||_1), with b the
# right-hand sides the requirements state (here the n unit diagonal entries), must each be at most TOLERANCE.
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
    n = int(data['num_vertices'])
    if not isinstance(solution, dict) or 'gram_matrix' not in solution:
        return ['The solution must be a dict with the key gram_matrix.']
    issues = []
    matrix = _square(solution['gram_matrix'], n, 'gram_matrix', issues)
    if matrix is None:
        return issues
    scale = 1.0 + n  # ||b||_1 of the n unit diagonal entries
    matrix = _symmetric_psd(matrix, 'gram_matrix', scale, issues)
    violations = np.abs(np.diag(matrix) - 1.0)
    error = float(np.linalg.norm(violations)) / scale
    if error > TOLERANCE:
        worst = int(np.argmax(violations))
        issues.append(f'Every diagonal entry X_ii must equal 1 (unit vertex vectors); relative error {error:.3g}, '
                      f'worst at vertex {worst + 1} with X_ii = {matrix[worst, worst]:.6g}.')
    return issues


def solution_objective(data, solution):
    """One quarter of <L, X>: the sum over edges of w_ij (1 - X_ij) / 2, with X_ii as given."""
    matrix = np.array(solution['gram_matrix'], dtype=float)
    total = 0.0
    for (i, j), weight in zip(data['edges'], data['edge_weights']):
        a, b = int(i) - 1, int(j) - 1
        total += float(weight) * (matrix[a, a] + matrix[b, b] - matrix[a, b] - matrix[b, a]) / 4.0
    return total


def random_solutions(data, seed, count):
    """Convex combinations of cut matrices v v^T, v a random sign vector: unit diagonal and positive semidefinite."""
    n = int(data['num_vertices'])
    rng = random.Random(seed)
    solutions = []
    for _ in range(max(0, int(count))):
        terms = rng.randint(1, 3)
        weights = [rng.random() + 0.1 for _ in range(terms)]
        total = sum(weights)
        matrix = np.zeros((n, n))
        for weight in weights:
            signs = np.array([rng.choice((-1.0, 1.0)) for _ in range(n)])
            matrix += (weight / total) * np.outer(signs, signs)
        np.fill_diagonal(matrix, 1.0)
        solutions.append({'gram_matrix': matrix.tolist()})
    return solutions
