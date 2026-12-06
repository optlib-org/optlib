import itertools
import math
import random

import numpy as np


OBJECTIVE_SENSE = 'minimize'

# DIMACS-style relative errors, as the library measures an SDP solution: the linear requirements' violations,
# ||v||_2 / (1 + ||b||_1), and each semidefinite matrix's max(0, -smallest eigenvalue) / (1 + ||b||_1), with b the
# right-hand sides the requirements state (the constant moment 1; the simplex residuals are 0), must each be at most
# TOLERANCE.
TOLERANCE = 1e-5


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


def _monomials(n, degree):
    """Monomials of total degree at most `degree` as sorted tuples of vertex labels 1..n, ordered by degree and then
    lexicographically, with repetition."""
    return [labels for d in range(degree + 1) for labels in itertools.combinations_with_replacement(range(1, n + 1), d)]


def _structure(n):
    """The moment order, its index, and the index arrays of M_2(y) and the localizers M_1(x_i y)."""
    order = _monomials(n, 4)
    index = {labels: k for k, labels in enumerate(order)}
    basis2 = _monomials(n, 2)
    basis1 = _monomials(n, 1)
    moment = np.array([[index[tuple(sorted(b + c))] for c in basis2] for b in basis2], dtype=int)
    local = [np.array([[index[tuple(sorted(b + c + (i,)))] for c in basis1] for b in basis1], dtype=int)
             for i in range(1, n + 1)]
    return order, index, basis2, moment, local


def _psd(matrix, name, scale, issues):
    smallest = float(np.linalg.eigvalsh(matrix)[0])
    if max(0.0, -smallest) / scale > TOLERANCE:
        issues.append(f'{name} must be positive semidefinite; its smallest eigenvalue is {smallest:.6g} '
                      f'(relative error {max(0.0, -smallest) / scale:.3g} > {TOLERANCE:g}).')


def check_solution(data, solution):
    n = int(data['vertex_count'])
    order, index, basis2, moment, local = _structure(n)
    if not isinstance(solution, dict) or 'moments' not in solution:
        return ['The solution must be a dict with the key moments.']
    try:
        y = np.array(solution['moments'], dtype=float)
    except (TypeError, ValueError):
        return ['moments must be a list of numbers.']
    if y.shape != (len(order),):
        return [f'moments must list {len(order)} values, one per monomial of degree at most 4 including the constant; '
                f'found shape {y.shape}.']
    if not np.all(np.isfinite(y)):
        return ['moments has entries that are not finite numbers.']
    issues = []
    scale = 2.0  # 1 + ||b||_1
    _psd(y[moment], 'The moment matrix M_2(y)', scale, issues)
    for i in range(n):
        _psd(y[local[i]], f'The localizing matrix M_1(x_{i + 1} y)', scale, issues)
    residuals = [abs(sum(y[index[tuple(sorted(delta + (i,)))]] for i in range(1, n + 1)) - y[index[delta]])
                 for delta in basis2]
    _linear([
        ('The constant moment y_0 must equal 1.', [abs(y[0] - 1.0)], lambda k: f'y_0 = {y[0]:.6g}'),
        ('Every simplex residual sum_i y_(delta+e_i) - y_delta must equal 0 for |delta| <= 2.', residuals,
         lambda k: f'delta = {list(basis2[k])}'),
    ], scale, issues)
    return issues


def solution_objective(data, solution):
    """L_y(x^T (I + A) x) = sum_i y_(2 e_i) + 2 sum over edges of y_(e_i + e_j)."""
    n = int(data['vertex_count'])
    index = {labels: k for k, labels in enumerate(_monomials(n, 4))}
    y = solution['moments']
    total = sum(float(y[index[(i, i)]]) for i in range(1, n + 1))
    total += sum(2.0 * float(y[index[tuple(sorted((int(i), int(j))))]]) for i, j in data['edges'])
    return total


def random_solutions(data, seed, count):
    """Moments of probability measures on the simplex: convex combinations of y_alpha = x^alpha for random points x
    with x >= 0 and sum x = 1, which meet the normalization, the moment and localizing semidefiniteness and the
    simplex residuals."""
    n = int(data['vertex_count'])
    order = _monomials(n, 4)
    rng = random.Random(seed)
    solutions = []
    for _ in range(max(0, int(count))):
        weights = [rng.random() + 0.1 for _ in range(rng.randint(1, 3))]
        total = sum(weights)
        y = np.zeros(len(order))
        for weight in weights:
            support = rng.sample(range(n), rng.randint(1, n))
            point = [0.0] * n
            for v in support:
                point[v] = rng.expovariate(1.0)
            mass = sum(point)
            point = [value / mass for value in point]
            y += (weight / total) * np.array([math.prod(point[v - 1] for v in labels) for labels in order])
        solutions.append({'moments': y.tolist()})
    return solutions
