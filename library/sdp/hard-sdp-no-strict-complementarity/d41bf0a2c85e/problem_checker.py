import random

import numpy as np


OBJECTIVE_SENSE = 'minimize'

# DIMACS-style relative errors, as the library measures an SDP solution: the linear requirements' violations,
# ||v||_2 / (1 + ||b||_1), with b the right-hand sides b_i of the equalities <A_i, X> = b_i, and X's
# max(0, -smallest eigenvalue) / min(1 + ||b||_1, 1 + ||X||_2) must each be at most TOLERANCE. The right-hand sides
# of these instances reach 1e7 and more while X's eigenvalues stay near 1 to 100, so the eigenvalue is also measured
# against X's own largest eigenvalue: 1 + ||b||_1 alone would accept an X far from semidefinite.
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
        issues.append(f'{name} must be symmetric; its largest asymmetry |X_jk - X_kj| is {asymmetry:.3g}.')
    symmetric = (array + array.T) / 2.0
    eigenvalues = np.linalg.eigvalsh(symmetric) if array.size else np.zeros(1)
    smallest = float(eigenvalues[0])
    scale = min(scale, 1.0 + float(np.max(np.abs(eigenvalues))))
    if max(0.0, -smallest) / scale > TOLERANCE:
        issues.append(f'{name} must be positive semidefinite; its smallest eigenvalue is {smallest:.6g} '
                      f'(relative error {max(0.0, -smallest) / scale:.3g} > {TOLERANCE:g}).')
    return symmetric


def check_solution(data, solution):
    n, m = int(data['n']), int(data['m'])
    if not isinstance(solution, dict) or 'primal_matrix' not in solution:
        return ['The solution must be a dict with the key primal_matrix.']
    issues = []
    matrix = _square(solution['primal_matrix'], n, 'primal_matrix', issues)
    if matrix is None:
        return issues
    targets = np.array(data['right_hand_sides'][:m], dtype=float)
    scale = 1.0 + float(np.sum(np.abs(targets)))  # 1 + ||b||_1
    matrix = _symmetric_psd(matrix, 'primal_matrix', scale, issues)
    coefficients = np.array(data['constraint_matrices'][:m], dtype=float)
    residuals = np.abs(np.einsum('ijk,jk->i', coefficients, matrix) - targets)
    error = float(np.linalg.norm(residuals)) / scale
    if error > TOLERANCE:
        worst = int(np.argmax(residuals))
        issues.append(f'Every equality <A_i, X> = b_i must hold; relative error {error:.3g} > {TOLERANCE:g}, worst at '
                      f'i = {worst} with residual {residuals[worst]:.6g}.')
    return issues


def solution_objective(data, solution):
    """<C, X> = trace(C X)."""
    cost = np.array(data['cost_matrix'], dtype=float)
    matrix = np.array(solution['primal_matrix'], dtype=float)
    return float(np.sum(cost * matrix.T))


def random_solutions(data, seed, count):
    """Finding a feasible point of a general SDP is itself an SDP; the instance carries a planted feasible matrix
    X_star = P S P^T (planted_primal_matrix). Solutions are X_star and P (S + t H) P^T for random symmetric H with
    <P^T A_i P, H> = 0 for every i and t small enough that S + t H stays positive definite; each is kept only when
    check_solution accepts it."""
    planted = data.get('planted_primal_matrix')
    n, m = int(data['n']), int(data['m'])
    if not planted or int(count) <= 0:
        return []
    planted = np.array(planted, dtype=float)
    if planted.shape != (n, n) or not np.all(np.isfinite(planted)):
        return []
    planted = (planted + planted.T) / 2.0
    values, vectors = np.linalg.eigh(planted)
    keep = values > 1e-9 * max(1.0, float(np.max(np.abs(values))))
    basis = vectors[:, keep]
    core = basis.T @ planted @ basis
    core = (core + core.T) / 2.0
    rank = basis.shape[1]
    rng = random.Random(seed)
    candidates = [planted]
    if rank and m:
        upper = np.triu_indices(rank)
        doubling = np.where(upper[0] == upper[1], 1.0, 2.0)
        reduced = [basis.T @ np.array(a, dtype=float) @ basis for a in data['constraint_matrices'][:m]]
        operator = np.array([b[upper] * doubling for b in reduced])
        _, singular, right = np.linalg.svd(operator, full_matrices=True)
        null = right[int(np.sum(singular > 1e-10 * float(singular[0]))):]
        smallest = float(np.linalg.eigvalsh(core)[0])
        for _ in range(int(count) - 1):
            if not len(null) or smallest <= 0.0:
                break
            packed = np.array([rng.gauss(0.0, 1.0) for _ in range(len(null))]) @ null
            direction = np.zeros((rank, rank))
            direction[upper] = packed
            direction = direction + np.triu(direction, 1).T
            step = rng.uniform(0.1, 0.9) * smallest / max(1e-300, float(np.linalg.norm(direction, 2)))
            moved = basis @ (core + step * direction) @ basis.T
            candidates.append((moved + moved.T) / 2.0)
    solutions = []
    for matrix in candidates[:int(count)]:
        solution = {'primal_matrix': matrix.tolist()}
        if not check_solution(data, solution):
            solutions.append(solution)
    return solutions
