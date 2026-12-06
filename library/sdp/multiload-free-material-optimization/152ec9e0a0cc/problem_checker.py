import math
import random

import numpy as np


OBJECTIVE_SENSE = 'minimize'

# DIMACS-style relative errors, as the library measures an SDP solution: the violations of the scalar requirements
# (nu >= 0 and lambda_1 + lambda_2 <= 1), ||v||_2 / (1 + ||b||_1), and each element block's max(0, -smallest
# eigenvalue) / (1 + ||b||_1) must each be at most TOLERANCE; b is the unit load-weight budget, ||b||_1 = 1.
TOLERANCE = 1e-5


def _array(value, shape, name, issues):
    """The solution's array as floats of the given shape, or None with an issue."""
    try:
        array = np.array(value, dtype=float)
    except (TypeError, ValueError):
        issues.append(f'{name} must be numbers of shape {shape}.')
        return None
    if array.shape != tuple(shape):
        issues.append(f'{name} must have shape {tuple(shape)}; found {array.shape}.')
        return None
    if not np.all(np.isfinite(array)):
        issues.append(f'{name} has entries that are not finite numbers.')
        return None
    return array


def _free_index(data):
    """Free coordinate of (node, axis): ascending unsupported nodes, x then y; -1 for a supported coordinate."""
    fixed = {int(node) for node in data['fixed_nodes']}
    index = np.full((int(data['num_nodes']), 2), -1, dtype=int)
    count = 0
    for node in range(int(data['num_nodes'])):
        if node not in fixed:
            index[node] = (count, count + 1)
            count += 2
    return index, count


def _strains(data, displacement):
    """Z_e(v) for every element: column g is sqrt(q_eg / omega_e) times the Mandel strain at Gauss point g."""
    index, _ = _free_index(data)
    full = np.append(displacement, 0.0)  # position -1 reads a supported coordinate's zero displacement
    cells = np.array(data['element_nodes'], dtype=int)
    local = full[index[cells].reshape(len(cells), 8)]  # corner order, x then y
    operators = np.array(data['strain_operators'], dtype=float)  # [e, g, r, p]
    weights = np.array(data['quadrature_weights'], dtype=float)
    areas = np.array(data['element_areas'], dtype=float)
    strain = np.einsum('egrp,ep->erg', operators, local)
    return strain * np.sqrt(weights / areas[:, None])[:, None, :]


def _blocks(data, displacements, nu, weights):
    """The order-11 element blocks [[nu I3, Z1, Z2], [Z1^T, lambda1 I4, 0], [Z2^T, 0, lambda2 I4]]."""
    count = len(data['element_nodes'])
    blocks = np.zeros((count, 11, 11))
    blocks[:, range(3), range(3)] = nu
    for case in range(2):
        strain = _strains(data, displacements[case])
        columns = slice(3 + 4 * case, 7 + 4 * case)
        blocks[:, 0:3, columns] = strain
        blocks[:, columns, 0:3] = np.transpose(strain, (0, 2, 1))
        blocks[:, range(3 + 4 * case, 7 + 4 * case), range(3 + 4 * case, 7 + 4 * case)] = weights[case]
    return blocks


def check_solution(data, solution):
    keys = ('scaled_displacements', 'nu', 'load_weights')
    if not isinstance(solution, dict) or any(key not in solution for key in keys):
        return ['The solution must be a dict with the keys scaled_displacements, nu and load_weights.']
    _, size = _free_index(data)
    issues = []
    displacements = _array(solution['scaled_displacements'], (2, size), 'scaled_displacements', issues)
    nu = _array(solution['nu'], (), 'nu', issues)
    weights = _array(solution['load_weights'], (2,), 'load_weights', issues)
    if issues:
        return issues
    nu = float(nu)
    scale = 2.0  # 1 + ||b||_1 for the unit load-weight budget
    if max(0.0, -nu) / scale > TOLERANCE:
        issues.append(f'The budget multiplier nu must be at least 0; it is {nu:.6g}.')
    excess = max(0.0, float(weights[0] + weights[1]) - 1.0)
    if excess / scale > TOLERANCE:
        issues.append(f'The load weights must sum to at most 1; lambda_1 + lambda_2 = {weights[0] + weights[1]:.9g}.')
    total = math.hypot(max(0.0, -nu), excess) / scale
    if total > TOLERANCE and max(0.0, -nu) / scale <= TOLERANCE and excess / scale <= TOLERANCE:
        issues.append(f'The scalar requirements together exceed the tolerance: relative error {total:.3g}.')
    smallest = np.linalg.eigvalsh(_blocks(data, displacements, nu, weights))[:, 0]
    failing = np.flatnonzero(np.maximum(0.0, -smallest) / scale > TOLERANCE)
    if failing.size:
        worst = int(failing[np.argmin(smallest[failing])])
        issues.append(f'Every element block must be positive semidefinite; {failing.size} are not, the worst element '
                      f'{worst} with smallest eigenvalue {smallest[worst]:.6g}.')
    return issues


def solution_objective(data, solution):
    """alpha nu - 2 (f_1^T v_1 + f_2^T v_2)."""
    loads = np.array(data['load_vectors'], dtype=float)
    displacements = np.array(solution['scaled_displacements'], dtype=float)
    return float(data['alpha']) * float(solution['nu']) - 2.0 * float(np.sum(loads * displacements))


def random_solutions(data, seed, count):
    """Random positive load weights with sum at most 1 and random displacements (some zero), with nu the smallest
    value making every element block positive semidefinite (the Schur complement nu I3 - sum_l Z_l Z_l^T / lambda_l
    being positive semidefinite) times a random margin."""
    rng = random.Random(seed)
    _, size = _free_index(data)
    solutions = []
    for _ in range(max(0, int(count))):
        total = rng.uniform(0.2, 1.0)
        share = rng.uniform(0.1, 0.9)
        weights = np.array([total * share, total * (1.0 - share)])
        magnitude = rng.choice((0.0, 0.01, 0.1, 1.0))
        displacements = np.array([[rng.gauss(0.0, magnitude) for _ in range(size)] for _ in range(2)])
        schur = np.zeros((len(data['element_nodes']), 3, 3))
        for case in range(2):
            strain = _strains(data, displacements[case])
            schur += np.einsum('erg,esg->ers', strain, strain) / weights[case]
        largest = float(np.max(np.linalg.eigvalsh(schur)[:, -1]))
        nu = max(0.0, largest) * (1.0 + rng.uniform(0.01, 0.5)) + rng.uniform(0.0, 0.1)
        candidate = {'scaled_displacements': displacements.tolist(), 'nu': nu, 'load_weights': weights.tolist()}
        if not check_solution(data, candidate):
            solutions.append(candidate)
    return solutions
