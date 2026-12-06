import random

import numpy as np


OBJECTIVE_SENSE = 'minimize'

# DIMACS-style relative errors, as the library measures an SDP solution: the linear requirements' violations,
# ||v||_2 / (1 + ||b||_1), and the lifted matrix's max(0, -smallest eigenvalue) / (1 + ||b||_1), with b the
# right-hand sides the requirements state (here the n + 1 unit diagonal entries), must each be at most TOLERANCE.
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
        issues.append(f'{name} must be symmetric; its largest asymmetry |X_kl - X_lk| is {asymmetry:.3g}.')
    symmetric = (array + array.T) / 2.0
    smallest = float(np.linalg.eigvalsh(symmetric)[0]) if array.size else 0.0
    if max(0.0, -smallest) / scale > TOLERANCE:
        issues.append(f'{name} must be positive semidefinite; its smallest eigenvalue is {smallest:.6g} '
                      f'(relative error {max(0.0, -smallest) / scale:.3g} > {TOLERANCE:g}).')
    return symmetric


def _neighbours(height, width):
    """Horizontally and vertically adjacent pixel pairs (i, j), one-based row-major indices, each pair once."""
    pairs = []
    for r in range(height):
        for c in range(width):
            i = 1 + r * width + c
            if c + 1 < width:
                pairs.append((i, i + 1))
            if r + 1 < height:
                pairs.append((i, i + width))
    return pairs


def check_solution(data, solution):
    n = int(data['height']) * int(data['width'])
    if not isinstance(solution, dict) or 'lifted_matrix' not in solution:
        return ['The solution must be a dict with the key lifted_matrix.']
    issues = []
    matrix = _square(solution['lifted_matrix'], n + 1, 'lifted_matrix', issues)
    if matrix is None:
        return issues
    scale = 1.0 + (n + 1)  # 1 + ||b||_1 of the n + 1 unit diagonal entries
    matrix = _symmetric_psd(matrix, 'lifted_matrix', scale, issues)
    violations = np.abs(np.diag(matrix) - 1.0)
    error = float(np.linalg.norm(violations)) / scale
    if error > TOLERANCE:
        worst = int(np.argmax(violations))
        issues.append(f'Every diagonal entry X_kk, k = 0..n, must equal 1; relative error {error:.3g}, worst at '
                      f'k = {worst} with X_kk = {matrix[worst, worst]:.6g}.')
    return issues


def solution_objective(data, solution):
    """sum_i (1 + g_i^2 - 2 g_i X_0i) + lambda sum over neighbour pairs (1 - X_ij), from the symmetric part of X."""
    height, width = int(data['height']), int(data['width'])
    matrix = np.array(solution['lifted_matrix'], dtype=float)
    x = (matrix + matrix.T) / 2.0
    grey = np.array(data['noisy_grey_values'], dtype=float).reshape(height * width)
    weight = float(data['smoothness_weight'])
    total = float(np.sum(1.0 + grey ** 2 - 2.0 * grey * x[0, 1:]))
    total += weight * sum(1.0 - x[i, j] for i, j in _neighbours(height, width))
    return float(total)


def random_solutions(data, seed, count):
    """Convex combinations of lifted binary labelings [1; s][1; s]^T, s in {-1, 1}^n: random labelings and the
    thresholded observations with random flips; unit diagonal and positive semidefinite."""
    height, width = int(data['height']), int(data['width'])
    n = height * width
    grey = [float(g) for row in data['noisy_grey_values'] for g in row]
    rng = random.Random(seed)
    solutions = []
    for _ in range(max(0, int(count))):
        weights = [rng.random() + 0.1 for _ in range(rng.randint(1, 3))]
        total = sum(weights)
        lifted = np.zeros((n + 1, n + 1))
        for weight in weights:
            if rng.random() < 0.5:
                labels = [rng.choice((-1.0, 1.0)) for _ in range(n)]
            else:
                flip = rng.random() * 0.3
                labels = [(1.0 if g >= 0.0 else -1.0) * (-1.0 if rng.random() < flip else 1.0) for g in grey]
            v = np.array([1.0] + labels)
            lifted += (weight / total) * np.outer(v, v)
        np.fill_diagonal(lifted, 1.0)
        solutions.append({'lifted_matrix': lifted.tolist()})
    return solutions
