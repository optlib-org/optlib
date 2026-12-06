import itertools
import math
import random

import numpy as np


OBJECTIVE_SENSE = 'maximize'

# DIMACS-style relative errors, as the library measures an SDP solution: the linear requirements' violations,
# ||v||_2 / (1 + ||b||_1), and each semidefinite matrix's max(0, -smallest eigenvalue) / (1 + ||b||_1), with b the
# constants the requirements state (the constant moment 1 and the capacity, the constant entry c * y_0 of the knapsack
# block; the binary residuals are 0), must each be at most TOLERANCE.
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


def _monomials(n, low, high):
    """Monomials of total degree low..high as sorted tuples of item labels 1..n, ordered by degree and then
    lexicographically, with repetition."""
    return [labels for d in range(low, high + 1) for labels in itertools.combinations_with_replacement(range(1, n + 1), d)]


def _psd(matrix, name, scale, issues):
    smallest = float(np.linalg.eigvalsh(matrix)[0])
    if max(0.0, -smallest) / scale > TOLERANCE:
        issues.append(f'{name} must be positive semidefinite; its smallest eigenvalue is {smallest:.6g} '
                      f'(relative error {max(0.0, -smallest) / scale:.3g} > {TOLERANCE:g}).')


def _full(n, values):
    """The moment sequence with the constant y_0 = 1 first, and its index by sorted label tuple."""
    order = [()] + _monomials(n, 1, 4)
    return np.concatenate(([1.0], values)), {labels: k for k, labels in enumerate(order)}


def check_solution(data, solution):
    n = int(data['n'])
    count = math.comb(n + 4, 4) - 1
    if not isinstance(solution, dict) or 'moments' not in solution:
        return ['The solution must be a dict with the key moments.']
    try:
        values = np.array(solution['moments'], dtype=float)
    except (TypeError, ValueError):
        return ['moments must be a list of numbers.']
    if values.shape != (count,):
        return [f'moments must list {count} values, one per nonconstant monomial of degree at most 4; '
                f'found shape {values.shape}.']
    if not np.all(np.isfinite(values)):
        return ['moments has entries that are not finite numbers.']
    y, index = _full(n, values)  # the constant moment is fixed at 1, so the normalization holds
    weights = [float(w) for w in data['weights']]
    capacity = float(data['capacity'])
    issues = []
    scale = 2.0 + abs(capacity)  # 1 + ||b||_1
    basis2 = _monomials(n, 0, 2)
    basis1 = _monomials(n, 0, 1)
    moment = np.array([[y[index[tuple(sorted(a + b))]] for b in basis2] for a in basis2])
    _psd(moment, 'The moment matrix M_2(y)', scale, issues)
    knapsack = np.array([[capacity * y[index[tuple(sorted(a + b))]]
                          - sum(w * y[index[tuple(sorted(a + b + (i,)))]] for i, w in enumerate(weights, 1))
                          for b in basis1] for a in basis1])
    _psd(knapsack, 'The knapsack localizing block c y - sum_i w_i x_i y', scale, issues)
    residuals, labels = [], []
    for i in range(1, n + 1):
        for p, a in enumerate(basis1):
            for b in basis1[p:]:
                base = a + b
                residuals.append(abs(y[index[tuple(sorted(base + (i, i)))]] - y[index[tuple(sorted(base + (i,)))]]))
                labels.append((i, a, b))
    _linear([
        ('Every binary localizer residual y[a+b+2e_i] - y[a+b+e_i] must equal 0.', residuals,
         lambda k: f'item {labels[k][0]}, a = {list(labels[k][1])}, b = {list(labels[k][2])}'),
    ], scale, issues)
    return issues


def solution_objective(data, solution):
    """sum over 1 <= i <= j <= n of profits[i,j] * y[e_i + e_j]."""
    n = int(data['n'])
    y, index = _full(n, np.array(solution['moments'], dtype=float))
    pairs = itertools.combinations_with_replacement(range(1, n + 1), 2)
    return float(sum(float(profit) * y[index[pair]] for pair, profit in zip(pairs, data['profits'])))


def random_solutions(data, seed, count):
    """Moments of feasible packings and their convex combinations: for a 0/1 vector x with sum_i w_i x_i <= c,
    y[alpha] = x^alpha (1 when every item of alpha is packed); M_2 = v v^T, the knapsack block is (c - w x) v1 v1^T
    and every binary residual vanishes."""
    n = int(data['n'])
    weights = [float(w) for w in data['weights']]
    capacity = float(data['capacity'])
    order = _monomials(n, 1, 4)
    rng = random.Random(seed)
    solutions = []
    for _ in range(max(0, int(count))):
        mix = [rng.random() + 0.1 for _ in range(rng.randint(1, 3))]
        total = sum(mix)
        y = np.zeros(len(order))
        for share in mix:
            items = list(range(1, n + 1))
            rng.shuffle(items)
            packed, load = set(), 0.0
            for item in items[:rng.randint(0, n)]:
                if load + weights[item - 1] <= capacity:
                    packed.add(item)
                    load += weights[item - 1]
            y += (share / total) * np.array([1.0 if set(labels) <= packed else 0.0 for labels in order])
        solutions.append({'moments': y.tolist()})
    return solutions
