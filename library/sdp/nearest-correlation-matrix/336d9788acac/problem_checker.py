import random

import numpy as np


OBJECTIVE_SENSE = 'minimize'

# DIMACS-style relative errors, as the library measures an SDP solution: the linear requirements' violations,
# ||v||_2 / (1 + ||b||_1), and each semidefinite matrix's max(0, -smallest eigenvalue) / (1 + ||b||_1), with b the
# right-hand sides the requirements state (here the n unit diagonal entries of X), must each be at most TOLERANCE.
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
    n = int(data['num_stocks'])
    if not isinstance(solution, dict) or 'correlation_matrix' not in solution:
        return ['The solution must be a dict with the key correlation_matrix.']
    issues = []
    matrix = _square(solution['correlation_matrix'], n, 'correlation_matrix', issues)
    if matrix is None:
        return issues
    scale = 1.0 + n  # ||b||_1 of the n unit diagonal entries
    matrix = _symmetric_psd(matrix, 'correlation_matrix', scale, issues)
    violations = np.abs(np.diag(matrix) - 1.0)
    error = float(np.linalg.norm(violations)) / scale
    if error > TOLERANCE:
        worst = int(np.argmax(violations))
        issues.append(f'Every diagonal entry X[i,i] must equal 1; relative error {error:.3g} > {TOLERANCE:g}, '
                      f'worst at stock {worst} with X[i,i] = {matrix[worst, worst]:.6g}.')
    return issues


def _weight_root(weight):
    """The symmetric positive semidefinite square root of the symmetrized weight matrix."""
    weight = np.array(weight, dtype=float)
    values, vectors = np.linalg.eigh((weight + weight.T) / 2.0)
    return (vectors * np.sqrt(np.clip(values, 0.0, None))) @ vectors.T


def solution_objective(data, solution):
    """||W^(1/2) (A - X) W^(1/2)||_F."""
    root = _weight_root(data['weight_matrix'])
    residual = np.array(data['target_matrix'], dtype=float) - np.array(solution['correlation_matrix'], dtype=float)
    return float(np.linalg.norm(root @ residual @ root, 'fro'))


def random_solutions(data, seed, count):
    """Gram matrices of random unit vectors (unit diagonal, positive semidefinite), some mixed with the identity."""
    n = int(data['num_stocks'])
    rng = random.Random(seed)
    solutions = []
    for _ in range(max(0, int(count))):
        rank = rng.randint(1, n)
        vectors = np.array([[rng.gauss(0.0, 1.0) for _ in range(rank)] for _ in range(n)])
        norms = np.linalg.norm(vectors, axis=1)
        norms[norms == 0.0] = 1.0
        vectors /= norms[:, None]
        matrix = vectors @ vectors.T
        mix = rng.random()
        matrix = (1.0 - mix) * matrix + mix * np.eye(n)
        matrix = (matrix + matrix.T) / 2.0
        np.fill_diagonal(matrix, 1.0)
        solutions.append({'correlation_matrix': matrix.tolist()})
    return solutions
