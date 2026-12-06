import itertools
import math

import numpy as np


OBJECTIVE_SENSE = 'maximize'

# DIMACS-style relative errors, as the library measures an SDP solution: the linear requirements' violations,
# ||v||_2 / (1 + ||b||_1), and each semidefinite matrix's max(0, -smallest eigenvalue) / (1 + ||b||_1), with b the
# right-hand sides the requirements state (zero for the centering, the squared input distances of the neighborhood
# edges), must each be at most TOLERANCE.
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
        issues.append(f'{name} must be symmetric; its largest asymmetry |K_ij - K_ji| is {asymmetry:.3g}.')
    symmetric = (array + array.T) / 2.0
    smallest = float(np.linalg.eigvalsh(symmetric)[0]) if array.size else 0.0
    if max(0.0, -smallest) / scale > TOLERANCE:
        issues.append(f'{name} must be positive semidefinite; its smallest eigenvalue is {smallest:.6g} '
                      f'(relative error {max(0.0, -smallest) / scale:.3g} > {TOLERANCE:g}).')
    return symmetric


def _edges(data):
    """The neighborhood edges from the points: each point with its k nearest other points (squared Euclidean
    distance over all coordinates, ties by increasing index) forms a clique; the union of the cliques' pairs, each
    once as (i, j) with i < j, with the squared input distance of each pair."""
    points = np.array(data['points'], dtype=float)
    k = int(data['num_neighbors'])
    pairs = set()
    for i in range(len(points)):
        delta = points - points[i]
        squared = np.sum(delta * delta, axis=1)
        squared[i] = math.inf
        nearest = np.argsort(squared, kind='stable')[:k].tolist()
        for a, b in itertools.combinations(sorted([i] + nearest), 2):
            pairs.add((a, b))
    pairs = sorted(pairs)
    distances = [float(np.sum((points[a] - points[b]) ** 2)) for a, b in pairs]
    return pairs, distances


def check_solution(data, solution):
    n = int(data['num_points'])
    if not isinstance(solution, dict) or 'gram_matrix' not in solution:
        return ['The solution must be a dict with the key gram_matrix.']
    issues = []
    matrix = _square(solution['gram_matrix'], n, 'gram_matrix', issues)
    if matrix is None:
        return issues
    pairs, distances = _edges(data)
    scale = 1.0 + math.fsum(abs(value) for value in distances)  # 1 + ||b||_1; the centering's side is 0
    matrix = _symmetric_psd(matrix, 'gram_matrix', scale, issues)
    center = abs(float(np.sum(matrix)))
    residuals = np.array([abs(matrix[a, a] + matrix[b, b] - 2.0 * matrix[a, b] - d)
                          for (a, b), d in zip(pairs, distances)])
    total = math.sqrt(center * center + float(np.sum(residuals * residuals))) / scale
    if total > TOLERANCE:
        reported = False
        if center / scale > TOLERANCE:
            issues.append(f'The embedding must be centered: the sum of all K[i,j] is {center:.6g} '
                          f'(relative error {center / scale:.3g} > {TOLERANCE:g}).')
            reported = True
        error = float(np.linalg.norm(residuals)) / scale if residuals.size else 0.0
        if error > TOLERANCE:
            worst = int(np.argmax(residuals))
            a, b = pairs[worst]
            issues.append(f'Every neighborhood edge (i,j) must keep K[i,i] + K[j,j] - 2K[i,j] equal to its squared '
                          f'input distance; relative error {error:.3g} > {TOLERANCE:g}, worst at edge ({a}, {b}) with '
                          f'residual {residuals[worst]:.6g}.')
            reported = True
        if not reported:
            issues.append(f'The centering and distance equalities together exceed the tolerance: relative error '
                          f'{total:.3g} > {TOLERANCE:g}.')
    return issues


def solution_objective(data, solution):
    """trace(K)."""
    return float(np.trace(np.array(solution['gram_matrix'], dtype=float)))


def random_solutions(data, seed, count):
    """The Gram matrix of the centered input points themselves, which preserves every distance. Other feasible
    embeddings (unfoldings) differ from it by flexes of the neighborhood graph that only solving the problem finds,
    and every rotation or reflection of the points has the same Gram matrix, so a single solution is returned."""
    if int(count) <= 0:
        return []
    points = np.array(data['points'], dtype=float)
    points = points - points.mean(axis=0)
    gram = points @ points.T
    return [{'gram_matrix': ((gram + gram.T) / 2.0).tolist()}]
