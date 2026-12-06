import itertools
import math
import random

import numpy as np


OBJECTIVE_SENSE = None

# DIMACS-style relative errors, as the library measures an SDP solution: the linear requirements' violations,
# ||v||_2 / (1 + ||b||_1), and the Gram matrix's max(0, -smallest eigenvalue) / (1 + ||b||_1), with b the right-hand
# sides the requirements state (here the coefficients of (sum_k x_k^2)(sum_ij M_ij x_i^2 x_j^2)), must each be at most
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
        issues.append(f'{name} must be symmetric; its largest asymmetry |Q_pq - Q_qp| is {asymmetry:.3g}.')
    symmetric = (array + array.T) / 2.0
    smallest = float(np.linalg.eigvalsh(symmetric)[0]) if array.size else 0.0
    if max(0.0, -smallest) / scale > TOLERANCE:
        issues.append(f'{name} must be positive semidefinite; its smallest eigenvalue is {smallest:.6g} '
                      f'(relative error {max(0.0, -smallest) / scale:.3g} > {TOLERANCE:g}).')
    return symmetric


def _basis(n):
    """Exponent vectors of the cubic monomials x_a x_b x_c, 1 <= a <= b <= c <= n, in lexicographic order."""
    rows = []
    for triple in itertools.combinations_with_replacement(range(n), 3):
        vector = [0] * n
        for i in triple:
            vector[i] += 1
        rows.append(vector)
    return np.array(rows, dtype=np.int64).reshape(len(rows), n)


def _keys(vectors):
    """Integer keys of exponent vectors (entries at most 6), one column per chunk of coordinates; keys add as the
    vectors do."""
    n = vectors.shape[1]
    columns = []
    for start in range(0, max(n, 1), 20):
        part = vectors[:, start:start + 20]
        weights = np.array([7 ** i for i in range(part.shape[1])], dtype=np.int64)
        columns.append(part @ weights if part.shape[1] else np.zeros(len(vectors), dtype=np.int64))
    return np.stack(columns, axis=1)


def _matrix(data):
    n = int(data['n'])
    return n, np.array(data['matrix_entries'], dtype=float).reshape(n, n)


def _targets(n, matrix):
    """Exponent vectors of the sextic monomials and their coefficients in (sum_k x_k^2)(sum_ij M_ij x_i^2 x_j^2):
    M_ij summed over ordered triples (k, i, j) with 2e_k + 2e_i + 2e_j the exponent."""
    vectors, values = [], []
    for k in range(n):
        for i in range(n):
            for j in range(n):
                vector = [0] * n
                for index in (k, i, j):
                    vector[index] += 2
                vectors.append(vector)
                values.append(matrix[i, j])
    return np.array(vectors, dtype=np.int64).reshape(len(vectors), n), np.array(values, dtype=float)


def _coefficient_rows(n, matrix, gram):
    """For every degree-6 exponent: the Gram coefficient (Q[a,b] summed over ordered cubic pairs with a+b equal to it)
    and its target coefficient."""
    basis = _basis(n)
    basis_keys = _keys(basis)
    pair_keys = (basis_keys[:, None, :] + basis_keys[None, :, :]).reshape(-1, basis_keys.shape[1])
    vectors, values = _targets(n, matrix)
    every = np.concatenate([pair_keys, _keys(vectors)])
    unique, inverse = np.unique(every, axis=0, return_inverse=True)
    inverse = inverse.reshape(-1)
    pairs = len(pair_keys)
    lhs = np.bincount(inverse[:pairs], weights=gram.reshape(-1), minlength=len(unique))
    rhs = np.bincount(inverse[pairs:], weights=values, minlength=len(unique))
    return lhs, rhs


def check_solution(data, solution):
    if not isinstance(solution, dict) or 'gram_matrix' not in solution:
        return ['The solution must be a dict with the key gram_matrix.']
    n, matrix = _matrix(data)
    size = math.comb(n + 2, 3)
    issues = []
    gram = _square(solution['gram_matrix'], size, 'gram_matrix', issues)
    if gram is None:
        return issues
    lhs, rhs = _coefficient_rows(n, matrix, gram)  # sums over ordered pairs see only the symmetric part
    scale = 1.0 + float(np.abs(rhs).sum())  # 1 + ||b||_1, b the target coefficients
    _symmetric_psd(gram, 'gram_matrix', scale, issues)
    mismatch = np.abs(lhs - rhs)
    error = float(np.linalg.norm(mismatch)) / scale
    if error > TOLERANCE:
        issues.append('Every degree-6 coefficient of z(x)^T Q z(x) must equal that of '
                      f'(sum_k x_k^2)(sum_ij M_ij x_i^2 x_j^2): relative error {error:.3g} > {TOLERANCE:g} (largest '
                      f'mismatch {float(mismatch.max()):.3g}).')
    return issues


def solution_objective(data, solution):
    """A feasibility problem: every certificate has objective 0."""
    return 0.0


def _gram(n, psd_part, square_part):
    """Gram matrix of (sum_k x_k^2)(v^T P v) + (sum_k x_k^2)(v^T N v), v_i = x_i^2: P placed on the positions
    (x_k x_i^2, x_k x_j^2), an SOS sum_k (x_k q(x))^2, and N >= 0 entrywise on the diagonal of the squares
    (x_k x_i x_j)^2."""
    basis = [tuple(row) for row in _basis(n)]
    index = {row: position for position, row in enumerate(basis)}
    gram = np.zeros((len(basis), len(basis)))

    def position(*coordinates):
        vector = [0] * n
        for c in coordinates:
            vector[c] += 1
        return index[tuple(vector)]

    for k in range(n):
        rows = [position(k, i, i) for i in range(n)]
        gram[np.ix_(rows, rows)] += psd_part
        for i in range(n):
            for j in range(n):
                if square_part[i, j] != 0.0:
                    p = position(k, i, j)
                    gram[p, p] += square_part[i, j]
    return gram


def random_solutions(data, seed, count):
    """Certificates from a split M = P + N with P positive semidefinite and N entrywise nonnegative: M itself as P
    or as N, or P = M less a random share of its nonnegative entries, and convex combinations of those found.
    Whether any certificate exists is the question the SDP answers, so a matrix without such a split gives none."""
    n, matrix = _matrix(data)
    matrix = (matrix + matrix.T) / 2.0
    rng = random.Random(seed)
    candidates = []
    positive = np.where(matrix > 0.0, matrix, 0.0)
    shares = [0.0, 1.0] + [rng.random() for _ in range(3)]
    for share in shares:
        square_part = share * positive
        psd_part = matrix - square_part
        smallest = float(np.linalg.eigvalsh(psd_part)[0])
        if smallest >= -1e-12 * (1.0 + float(np.abs(matrix).max())):
            candidates.append(_gram(n, psd_part, square_part))
    if not candidates:
        return []
    solutions = []
    for _ in range(max(0, int(count))):
        weights = [rng.random() for _ in candidates]
        total = sum(weights)
        gram = sum((w / total) * c for w, c in zip(weights, candidates))
        solution = {'gram_matrix': gram.tolist()}
        if not check_solution(data, solution):
            solutions.append(solution)
    return solutions
