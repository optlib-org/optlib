import itertools
import math

import numpy as np


OBJECTIVE_SENSE = 'maximize'

# DIMACS-style relative errors, as the library measures an SDP solution: the linear requirements' violations,
# ||v||_2 / (1 + ||b||_1), and the Gram matrix's max(0, -smallest eigenvalue) / (1 + ||b||_1), with b the right-hand
# sides the requirements state (here the polynomial's coefficients), must each be at most TOLERANCE.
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
        issues.append(f'{name} must be symmetric; its largest asymmetry |Q_jk - Q_kj| is {asymmetry:.3g}.')
    symmetric = (array + array.T) / 2.0
    smallest = float(np.linalg.eigvalsh(symmetric)[0]) if array.size else 0.0
    if max(0.0, -smallest) / scale > TOLERANCE:
        issues.append(f'{name} must be positive semidefinite; its smallest eigenvalue is {smallest:.6g} '
                      f'(relative error {max(0.0, -smallest) / scale:.3g} > {TOLERANCE:g}).')
    return symmetric


def _scalar(value):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    value = float(value)
    return value if math.isfinite(value) else None


def _polynomial(data):
    """The terms of p with nonzero coefficient: exponent rows and coefficients."""
    n = int(data['num_variables'])
    exponents, coefficients = [], []
    for row, coefficient in zip(data['polynomial_exponents'], data['polynomial_coefficients']):
        if float(coefficient) != 0.0:
            exponents.append([int(value) for value in row])
            coefficients.append(float(coefficient))
    return n, np.array(exponents, dtype=np.int64).reshape(len(exponents), n), np.array(coefficients, dtype=float)


def _basis(n, exponents):
    """Exponent vectors a with total degree at most floor(deg(p)/2) and a_i at most floor(deg_i(p)/2), by increasing
    total degree and then ascending lexicographic order."""
    half = int(exponents.sum(axis=1).max()) // 2 if len(exponents) else 0
    caps = exponents.max(axis=0) // 2 if len(exponents) else np.zeros(n, dtype=np.int64)
    basis = []
    for degree in range(half + 1):
        level = set()
        for combination in itertools.combinations_with_replacement(range(n), degree):
            vector = [0] * n
            for i in combination:
                vector[i] += 1
            if all(vector[i] <= caps[i] for i in range(n)):
                level.add(tuple(vector))
        basis += sorted(level)
    return np.array(basis, dtype=np.int64).reshape(len(basis), n)


def _keys(vectors, base, chunk):
    """Integer keys of exponent vectors, one column per chunk of coordinates; additive while entries stay below base."""
    n = vectors.shape[1]
    columns = []
    for start in range(0, max(n, 1), chunk):
        part = vectors[:, start:start + chunk]
        weights = np.array([base ** i for i in range(part.shape[1])], dtype=np.int64)
        columns.append(part @ weights if part.shape[1] else np.zeros(len(vectors), dtype=np.int64))
    return np.stack(columns, axis=1)


def _coefficient_rows(data, gram, gamma):
    """For every exponent u in p, in a product of two basis monomials or the constant: the Gram coefficient (sum of
    Q[a,b] over ordered pairs with a+b = u, plus gamma at u = 0) and the coefficient of p at u."""
    n, exponents, coefficients = _polynomial(data)
    basis = _basis(n, exponents)
    degree = int(exponents.sum(axis=1).max()) if len(exponents) else 0
    base = degree + 2
    chunk = max(1, int(62 / math.log2(base)))
    basis_keys = _keys(basis, base, chunk)
    pair_keys = (basis_keys[:, None, :] + basis_keys[None, :, :]).reshape(-1, basis_keys.shape[1])
    term_keys = _keys(exponents, base, chunk)
    zero_key = np.zeros((1, basis_keys.shape[1]), dtype=np.int64)
    every = np.concatenate([pair_keys, term_keys, zero_key])
    unique, inverse = np.unique(every, axis=0, return_inverse=True)
    inverse = inverse.reshape(-1)
    pairs = len(pair_keys)
    lhs = np.bincount(inverse[:pairs], weights=gram.reshape(-1), minlength=len(unique))
    lhs[inverse[-1]] += gamma
    rhs = np.zeros(len(unique))
    np.add.at(rhs, inverse[pairs:pairs + len(term_keys)], coefficients)
    return lhs, rhs


def check_solution(data, solution):
    if not isinstance(solution, dict) or any(key not in solution for key in
                                             ('gram_matrix', 'gamma_positive', 'gamma_negative')):
        return ['The solution must be a dict with the keys gram_matrix, gamma_positive and gamma_negative.']
    n, exponents, coefficients = _polynomial(data)
    size = len(_basis(n, exponents))
    issues = []
    gram = _square(solution['gram_matrix'], size, 'gram_matrix', issues)
    gamma_positive = _scalar(solution['gamma_positive'])
    gamma_negative = _scalar(solution['gamma_negative'])
    if gamma_positive is None or gamma_negative is None:
        issues.append('gamma_positive and gamma_negative must be finite numbers.')
    if gram is None or gamma_positive is None or gamma_negative is None:
        return issues
    scale = 1.0 + float(np.abs(coefficients).sum())  # 1 + ||b||_1, b the coefficients of p
    gram = _symmetric_psd(gram, 'gram_matrix', scale, issues)
    lhs, rhs = _coefficient_rows(data, gram, gamma_positive - gamma_negative)
    mismatch = np.abs(lhs - rhs)
    signs = np.array([max(0.0, -gamma_positive), max(0.0, -gamma_negative)])
    groups = [('Every coefficient of z(x)^T Q z(x) + gamma_positive - gamma_negative must equal the coefficient of p '
               'at the same exponent', mismatch),
              ('gamma_positive and gamma_negative must be nonnegative', signs)]
    total = float(np.linalg.norm(np.concatenate([mismatch, signs]))) / scale
    reported = False
    for label, violations in groups:
        error = float(np.linalg.norm(violations)) / scale
        if error > TOLERANCE:
            issues.append(f'{label}: relative error {error:.3g} > {TOLERANCE:g} (largest violation '
                          f'{float(violations.max()):.3g}).')
            reported = True
    if total > TOLERANCE and not reported:
        issues.append(f'The linear requirements together exceed the tolerance: relative error {total:.3g}.')
    return issues


def solution_objective(data, solution):
    """The certified lower bound gamma = gamma_positive - gamma_negative."""
    return float(solution['gamma_positive']) - float(solution['gamma_negative'])


def random_solutions(data, seed, count):
    # A feasible point is an SOS decomposition of p - gamma for some gamma: whether one exists, and finding one, is
    # itself a semidefinite feasibility problem (p bounded below need not make p - gamma SOS for any gamma), so no
    # construction from the polynomial's coefficients alone yields one.
    return []
