import math
import random

import numpy as np


OBJECTIVE_SENSE = 'minimize'

# DIMACS-style relative errors, as the library measures an SDP solution: the linear requirements' violations,
# ||v||_2 / (1 + ||b||_1), and each semidefinite matrix's max(0, -smallest eigenvalue) / (1 + ||b||_1), with b the
# right-hand sides the requirements state (the entries of the n identity blocks, ||b||_1 = d n), must each be at most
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
        issues.append(f'{name} must be symmetric; its largest asymmetry |Z_uv - Z_vu| is {asymmetry:.3g}.')
    symmetric = (array + array.T) / 2.0
    smallest = float(np.linalg.eigvalsh(symmetric)[0]) if array.size else 0.0
    if max(0.0, -smallest) / scale > TOLERANCE:
        issues.append(f'{name} must be positive semidefinite; its smallest eigenvalue is {smallest:.6g} '
                      f'(relative error {max(0.0, -smallest) / scale:.3g} > {TOLERANCE:g}).')
    return symmetric


def check_solution(data, solution):
    d, n = int(data['dimension']), int(data['pose_count'])
    if not isinstance(solution, dict) or 'rotation_gram_matrix' not in solution:
        return ['The solution must be a dict with the key rotation_gram_matrix.']
    issues = []
    matrix = _square(solution['rotation_gram_matrix'], d * n, 'rotation_gram_matrix', issues)
    if matrix is None:
        return issues
    scale = 1.0 + d * n  # ||b||_1 of the identity blocks
    matrix = _symmetric_psd(matrix, 'rotation_gram_matrix', scale, issues)
    violations = np.array([np.abs(matrix[d * i:d * (i + 1), d * i:d * (i + 1)] - np.eye(d))[np.triu_indices(d)]
                           for i in range(n)])
    error = float(np.linalg.norm(violations)) / scale
    if error > TOLERANCE:
        worst = int(np.argmax(np.max(violations, axis=1)))
        issues.append(f'Every diagonal block Z_ii must equal I_{d}; relative error {error:.3g} > {TOLERANCE:g}, worst '
                      f'at pose {worst + 1} (largest entry deviation {float(np.max(violations[worst])):.6g}).')
    return issues


def _objective_matrix(data):
    """Q = L_rot + T^T Omega^(1/2) Pi Omega^(1/2) T, Pi the orthogonal projector onto the kernel of A Omega^(1/2)."""
    d, n = int(data['dimension']), int(data['pose_count'])
    edges = [(int(i) - 1, int(j) - 1) for i, j in data['measurement_edges']]
    m = len(edges)
    rotation = np.zeros((d * n, d * n))
    incidence = np.zeros((n, m))
    translation = np.zeros((m, d * n))
    for e, (i, j) in enumerate(edges):
        kappa = float(data['rotation_concentrations'][e])
        measured = np.array(data['relative_rotations'][e], dtype=float)
        rotation[d * i:d * (i + 1), d * i:d * (i + 1)] += kappa * np.eye(d)
        rotation[d * j:d * (j + 1), d * j:d * (j + 1)] += kappa * np.eye(d)
        rotation[d * i:d * (i + 1), d * j:d * (j + 1)] -= kappa * measured
        rotation[d * j:d * (j + 1), d * i:d * (i + 1)] -= kappa * measured.T
        incidence[i, e] = -1.0
        incidence[j, e] = 1.0
        translation[e, d * i:d * (i + 1)] = -np.array(data['relative_translations'][e], dtype=float)
    if m == 0:
        return rotation
    root = np.sqrt(np.array(data['translation_precisions'], dtype=float))
    weighted = incidence * root  # A Omega^(1/2)
    # The kernel's projector is I - V_r V_r^T, V_r the right singular vectors of the nonzero singular values (the
    # incidence matrix of a connected graph has rank n - 1; its zero singular value is cut off explicitly).
    _, singular, right = np.linalg.svd(weighted, full_matrices=False)
    rank = int(np.sum(singular > 1e-10 * float(singular[0]))) if singular.size else 0
    rows = right[:rank]
    projector = np.eye(m) - rows.T @ rows
    scaled = translation * root[:, None]  # Omega^(1/2) T
    return rotation + scaled.T @ projector @ scaled


def solution_objective(data, solution):
    """tr(Q Z)."""
    q = _objective_matrix(data)
    z = np.array(solution['rotation_gram_matrix'], dtype=float)
    return float(np.sum(q * z.T))


def _rotation(rng, d):
    """A random rotation: QR of a Gaussian matrix, signs fixed, determinant +1."""
    gauss = np.array([[rng.gauss(0.0, 1.0) for _ in range(d)] for _ in range(d)])
    q, r = np.linalg.qr(gauss)
    q = q * np.sign(np.where(np.diag(r) == 0.0, 1.0, np.diag(r)))
    if np.linalg.det(q) < 0:
        q[:, 0] = -q[:, 0]
    return q


def random_solutions(data, seed, count):
    """Gram matrices R^T R of random rotations R = [R_1, ..., R_n] (identity diagonal blocks, PSD), some averaged
    over several rotation assignments (a convex combination keeps both properties)."""
    d, n = int(data['dimension']), int(data['pose_count'])
    rng = random.Random(seed)
    solutions = []
    for _ in range(max(0, int(count))):
        terms = rng.randint(1, 3)
        weights = [rng.random() + 0.1 for _ in range(terms)]
        total = math.fsum(weights)
        matrix = np.zeros((d * n, d * n))
        for weight in weights:
            stacked = np.hstack([_rotation(rng, d) for _ in range(n)])
            matrix += (weight / total) * (stacked.T @ stacked)
        matrix = (matrix + matrix.T) / 2.0
        for i in range(n):
            matrix[d * i:d * (i + 1), d * i:d * (i + 1)] = np.eye(d)
        solutions.append({'rotation_gram_matrix': matrix.tolist()})
    return solutions
