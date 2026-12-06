import math
import random

import numpy as np


OBJECTIVE_SENSE = 'minimize'

# DIMACS-style relative errors, as the library measures an SDP solution: the linear requirements' violations,
# ||v||_2 / (1 + ||b||_1), and the matrix's max(0, -smallest eigenvalue) / (1 + ||b||_1), with b the right-hand sides
# the requirements state (the n unit diagonal entries; the balance has right-hand side 0), must each be at most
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


def _linear(groups, scale, issues):
    """groups: [(statement, violations, label)], violations nonnegative and label(k) naming row k. One issue per
    requirement whose own error ||v||_2 / scale exceeds TOLERANCE; one for all of them when only their total does."""
    total = 0.0
    found = False
    for statement, violations, label in groups:
        values = np.asarray(violations, dtype=float).ravel()
        if values.size == 0:
            continue
        norm = float(np.linalg.norm(values))
        total += norm * norm
        if norm / scale > TOLERANCE:
            worst = int(np.argmax(values))
            issues.append(f'{statement} Relative error {norm / scale:.3g} > {TOLERANCE:g}; worst at {label(worst)} '
                          f'(violation {values[worst]:.3g}).')
            found = True
    if not found and math.sqrt(total) / scale > TOLERANCE:
        issues.append(f'The linear requirements together are violated: relative error '
                      f'{math.sqrt(total) / scale:.3g} > {TOLERANCE:g}.')


def check_solution(data, solution):
    n = int(data['num_vertices'])
    if not isinstance(solution, dict) or 'vertex_gram_matrix' not in solution:
        return ['The solution must be a dict with the key vertex_gram_matrix.']
    issues = []
    matrix = _square(solution['vertex_gram_matrix'], n, 'vertex_gram_matrix', issues)
    if matrix is None:
        return issues
    scale = 1.0 + n  # 1 + ||b||_1
    matrix = _symmetric_psd(matrix, 'vertex_gram_matrix', scale, issues)
    diagonal = np.abs(np.diag(matrix) - 1.0)
    balance = float(np.sum(matrix))
    _linear([
        ('Every diagonal entry X[i,i] must equal 1.', diagonal, lambda k: f'vertex {k + 1}'),
        ('The sum of all entries of X must equal 0.', [abs(balance)], lambda k: f'the sum {balance:.6g}'),
    ], scale, issues)
    return issues


def solution_objective(data, solution):
    """<L, X> / 4 with L = Diag(A e) - A: each edge (i, j, w) contributes w (X_ii + X_jj - X_ij - X_ji) / 4."""
    matrix = np.array(solution['vertex_gram_matrix'], dtype=float)
    total = 0.0
    for i, j, weight in data['edge_weights']:
        a, b = int(i) - 1, int(j) - 1
        total += float(weight) * (matrix[a, a] + matrix[b, b] - matrix[a, b] - matrix[b, a]) / 4.0
    return total


def random_solutions(data, seed, count):
    """Convex combinations of v v^T for random bisection vectors v (n/2 entries +1, n/2 entries -1): unit diagonal,
    sum of entries (sum v)^2 = 0, positive semidefinite. The graph has an even number of vertices; for an odd one,
    (n I - J) / (n - 1) alone."""
    n = int(data['num_vertices'])
    if n % 2:
        return [{'vertex_gram_matrix': ((n * np.eye(n) - np.ones((n, n))) / (n - 1)).tolist()}][:max(0, int(count))]
    rng = random.Random(seed)
    solutions = []
    for _ in range(max(0, int(count))):
        weights = [rng.random() + 0.1 for _ in range(rng.randint(1, 3))]
        total = sum(weights)
        matrix = np.zeros((n, n))
        for weight in weights:
            signs = [1.0] * (n // 2) + [-1.0] * (n // 2)
            rng.shuffle(signs)
            vector = np.array(signs)
            matrix += (weight / total) * np.outer(vector, vector)
        np.fill_diagonal(matrix, 1.0)
        solutions.append({'vertex_gram_matrix': matrix.tolist()})
    return solutions
