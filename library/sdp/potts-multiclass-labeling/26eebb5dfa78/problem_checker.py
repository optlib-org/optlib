import math
import random

import numpy as np


OBJECTIVE_SENSE = 'minimize'

# DIMACS-style relative errors, as the library measures an SDP solution: the linear requirements' violations,
# ||v||_2 / (1 + ||b||_1), and the matrix's max(0, -smallest eigenvalue) / (1 + ||b||_1), with b the right-hand sides
# the requirements state (Y[0,0] = 1; the diagonal and one-label residuals are 0), must each be at most TOLERANCE.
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
        issues.append(f'{name} must be symmetric; its largest asymmetry |Y_ij - Y_ji| is {asymmetry:.3g}.')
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


def _sizes(data):
    pixels = int(data['grid_height']) * int(data['grid_width'])
    return pixels, int(data['num_labels'])


def check_solution(data, solution):
    pixels, labels = _sizes(data)
    order = 1 + pixels * labels
    if not isinstance(solution, dict) or 'lifted_label_matrix' not in solution:
        return ['The solution must be a dict with the key lifted_label_matrix.']
    issues = []
    matrix = _square(solution['lifted_label_matrix'], order, 'lifted_label_matrix', issues)
    if matrix is None:
        return issues
    scale = 2.0  # 1 + ||b||_1
    matrix = _symmetric_psd(matrix, 'lifted_label_matrix', scale, issues)
    diagonal = np.abs(np.diag(matrix)[1:] - matrix[0, 1:])
    residual = 0.0
    for p in range(pixels):
        first = 1 + p * labels
        block = slice(first, first + labels)
        residual += matrix[0, 0] - 2.0 * float(np.sum(matrix[0, block])) + float(np.sum(matrix[block, block]))
    _linear([
        ('The constant entry Y[0,0] must equal 1.', [abs(matrix[0, 0] - 1.0)], lambda k: f'Y[0,0] = {matrix[0, 0]:.6g}'),
        ('Every pixel-label index i must have Y[i,i] - Y[0,i] = 0.', diagonal,
         lambda k: f'pixel {k // labels}, label {k % labels}'),
        ('The lifted sum of squared one-label residuals sum_p a_p^T Y a_p must equal 0.', [abs(residual)],
         lambda k: f'the sum {residual:.6g}'),
    ], scale, issues)
    return issues


def _unary(data):
    """d[p][c], the sum of squared component differences between pixel p's observation and label c's prototype."""
    width = int(data['grid_width'])
    pixels, labels = _sizes(data)
    prototypes = data['label_prototypes']
    costs = []
    for p in range(pixels):
        features = data['pixel_features'][p // width][p % width]
        costs.append([sum((float(g) - float(u)) ** 2 for g, u in zip(features, prototypes[c])) for c in range(labels)])
    return costs


def solution_objective(data, solution):
    """sum_{p,c} d_pc Y[0,i(p,c)] + sum over edges e = (p, q) of w_e (Y[0,0] - sum_c Y[i(p,c), i(q,c)])."""
    pixels, labels = _sizes(data)
    matrix = np.array(solution['lifted_label_matrix'], dtype=float)
    total = 0.0
    for p, costs in enumerate(_unary(data)):
        for c, cost in enumerate(costs):
            total += cost * (matrix[0, 1 + p * labels + c] + matrix[1 + p * labels + c, 0]) / 2.0
    for (p, q), weight in zip(data['neighbor_pairs'], data['potts_weights']):
        same = sum((matrix[1 + p * labels + c, 1 + q * labels + c] + matrix[1 + q * labels + c, 1 + p * labels + c]) / 2.0
                   for c in range(labels))
        total += float(weight) * (matrix[0, 0] - same)
    return float(total)


def random_solutions(data, seed, count):
    """Rank-one lifts Y = v v^T of integral labellings, v = (1, x) with x_pc = 1 for the label of pixel p, and convex
    combinations of them: Y[0,0] = 1, Y[i,i] = Y[0,i], a_p^T v = 0 for every pixel, positive semidefinite."""
    pixels, labels = _sizes(data)
    order = 1 + pixels * labels
    rng = random.Random(seed)
    solutions = []
    for _ in range(max(0, int(count))):
        weights = [rng.random() + 0.1 for _ in range(rng.randint(1, 3))]
        total = sum(weights)
        matrix = np.zeros((order, order))
        for weight in weights:
            vector = np.zeros(order)
            vector[0] = 1.0
            for p in range(pixels):
                vector[1 + p * labels + rng.randrange(labels)] = 1.0
            matrix += (weight / total) * np.outer(vector, vector)
        solutions.append({'lifted_label_matrix': matrix.tolist()})
    return solutions
