import math
import random

import numpy as np


OBJECTIVE_SENSE = 'minimize'

# DIMACS-style relative errors, as the library measures an SDP solution: the linear requirements' violations,
# ||v||_2 / (1 + ||b||_1), and the matrix's max(0, -smallest eigenvalue) / (1 + ||b||_1), with b the right-hand sides
# the requirements state (the trace k and the N unit row sums; the nonnegativity bounds are 0), must each be at most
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
    size = int(data['num_points'])
    k = int(data['num_clusters'])
    if not isinstance(solution, dict) or 'clustering_matrix' not in solution:
        return ['The solution must be a dict with the key clustering_matrix.']
    issues = []
    matrix = _square(solution['clustering_matrix'], size, 'clustering_matrix', issues)
    if matrix is None:
        return issues
    scale = 1.0 + k + size  # 1 + ||b||_1
    matrix = _symmetric_psd(matrix, 'clustering_matrix', scale, issues)
    trace = float(np.trace(matrix))
    rows, columns = np.triu_indices(size)  # each unordered pair once; the matrix is symmetric
    _linear([
        ('The trace of X must equal k.', [abs(trace - k)], lambda r: f'the trace {trace:.6g}'),
        ('Every row of X must sum to 1.', np.abs(matrix.sum(axis=1) - 1.0), lambda r: f'point {r}'),
        ('Every entry X[i,j] must be nonnegative.', np.maximum(0.0, -matrix[rows, columns]),
         lambda r: f'entry ({rows[r]}, {columns[r]})'),
    ], scale, issues)
    return issues


def _squared_distances(points):
    coordinates = np.array(points, dtype=float)
    differences = coordinates[:, None, :] - coordinates[None, :, :]
    return np.sum(differences * differences, axis=2)


def solution_objective(data, solution):
    """Tr(D X), D the squared Euclidean distances between the points."""
    matrix = np.array(solution['clustering_matrix'], dtype=float)
    return float(np.sum(_squared_distances(data['points']) * matrix.T))


def random_solutions(data, seed, count):
    """Partition matrices of random partitions into k nonempty clusters (1/|C| within a cluster C, 0 across), and
    convex combinations of them: trace k, unit row sums, nonnegative and positive semidefinite."""
    size = int(data['num_points'])
    k = int(data['num_clusters'])
    if not 1 <= k <= size:
        return []
    rng = random.Random(seed)
    solutions = []
    for _ in range(max(0, int(count))):
        weights = [rng.random() + 0.1 for _ in range(rng.randint(1, 2))]
        total = sum(weights)
        matrix = np.zeros((size, size))
        for weight in weights:
            order = list(range(size))
            rng.shuffle(order)
            labels = [0] * size
            for position, point in enumerate(order):
                labels[point] = position if position < k else rng.randrange(k)
            for cluster in range(k):
                members = [point for point in range(size) if labels[point] == cluster]
                indicator = np.zeros(size)
                indicator[members] = 1.0
                matrix += (weight / total / len(members)) * np.outer(indicator, indicator)
        solutions.append({'clustering_matrix': matrix.tolist()})
    return solutions
