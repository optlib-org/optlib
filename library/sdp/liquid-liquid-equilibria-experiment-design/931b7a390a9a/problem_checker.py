import math
import random

import numpy as np


OBJECTIVE_SENSE = 'minimize'

# DIMACS-style relative errors, as the library measures an SDP solution: the violations of the linear requirements
# (weight bounds 0 <= w_i <= 1 and total effort 1), ||v||_2 / (1 + ||b||_1), with b the right-hand side of the effort
# equality (||b||_1 = 1), must be at most TOLERANCE. The response information matrices B[p,j] and the
# global matrix M are built from the weights and the data's elemental Fisher information, so their semidefinite
# conditions are measured as max(0, -smallest eigenvalue) / (1 + ||b||_1 + largest |entry| of M).
TOLERANCE = 1e-5


def _vector(value, size, name, issues):
    """The solution's vector as a float array of the given length, or None with an issue."""
    try:
        array = np.array(value, dtype=float)
    except (TypeError, ValueError):
        issues.append(f'{name} must be a list of {size} numbers.')
        return None
    if array.shape != (size,):
        issues.append(f'{name} must be a list of {size} numbers; found shape {array.shape}.')
        return None
    if not np.all(np.isfinite(array)):
        issues.append(f'{name} has entries that are not finite numbers.')
        return None
    return array


def _information(data):
    """Elemental information H[i, r, k, l] for candidate i and response r = 2 p + j."""
    information = np.array(data['elemental_information'], dtype=float)
    count = len(data['candidate_grid_indices'])
    d = len(data['estimated_parameters'])
    return information.reshape(count, 4, d, d)


def _global(data, weights):
    """M = sum over the four responses of B[p,j] = sum_i w_i H[i,p,j]."""
    information = _information(data)
    responses = np.einsum('i,irkl->rkl', weights, information)
    return responses, responses.sum(axis=0)


def check_solution(data, solution):
    count = len(data['candidate_grid_indices'])
    if not isinstance(solution, dict) or 'design_weights' not in solution:
        return ['The solution must be a dict with the key design_weights.']
    issues = []
    weights = _vector(solution['design_weights'], count, 'design_weights', issues)
    if weights is None:
        return issues
    scale = 2.0  # 1 + ||b||_1 for the unit total effort
    below = np.maximum(0.0, -weights)
    above = np.maximum(0.0, weights - 1.0)
    effort = abs(float(math.fsum(weights)) - 1.0)
    bounds_error = float(np.linalg.norm(np.concatenate([below, above]))) / scale
    if bounds_error > TOLERANCE:
        worst = int(np.argmax(np.maximum(below, above)))
        issues.append(f'Every design weight must lie between 0 and 1; relative error {bounds_error:.3g}, worst '
                      f'candidate {worst} with weight {weights[worst]:.6g}.')
    if effort / scale > TOLERANCE:
        issues.append(f'The design weights must sum to 1; they sum to {math.fsum(weights):.9g} (relative error '
                      f'{effort / scale:.3g}).')
    total = math.sqrt(float(np.sum(below ** 2) + np.sum(above ** 2)) + effort ** 2) / scale
    if total > TOLERANCE and bounds_error <= TOLERANCE and effort / scale <= TOLERANCE:
        issues.append(f'The linear requirements together exceed the tolerance: relative error {total:.3g}.')
    responses, matrix = _global(data, weights)
    eigen_scale = scale + float(np.max(np.abs(matrix))) if matrix.size else scale
    labels = ['B[1,1]', 'B[1,2]', 'B[2,1]', 'B[2,2]']
    for label, block in zip(labels + ['M'], list(responses) + [matrix]):
        smallest = float(np.linalg.eigvalsh((block + block.T) / 2.0)[0])
        if max(0.0, -smallest) / eigen_scale > TOLERANCE:
            issues.append(f'The information matrix {label} must be positive semidefinite; its smallest eigenvalue is '
                          f'{smallest:.6g} (relative error {max(0.0, -smallest) / eigen_scale:.3g}).')
    return issues


def solution_objective(data, solution):
    """A: tr(M^-1), infinite for a singular M; E: -lambda_min(M)."""
    weights = np.array(solution['design_weights'], dtype=float)
    _, matrix = _global(data, weights)
    matrix = (matrix + matrix.T) / 2.0
    eigenvalues = np.linalg.eigvalsh(matrix)
    if data['criterion'] == 'A':
        if eigenvalues[0] <= 0.0:
            return float('inf')
        return float(np.sum(1.0 / eigenvalues))
    return float(-eigenvalues[0])


def random_solutions(data, seed, count):
    """Random points of the simplex: exponential shares on all candidates or on a random subset of them."""
    size = len(data['candidate_grid_indices'])
    rng = random.Random(seed)
    solutions = []
    for _ in range(max(0, int(count))):
        support = list(range(size))
        if rng.random() < 0.5 and size > 1:
            support = rng.sample(support, rng.randint(max(1, size // 2), size))
        weights = [0.0] * size
        for i in support:
            weights[i] = rng.expovariate(1.0) + 1e-3
        total = math.fsum(weights)
        candidate = {'design_weights': [value / total for value in weights]}
        if not check_solution(data, candidate):
            solutions.append(candidate)
    return solutions
