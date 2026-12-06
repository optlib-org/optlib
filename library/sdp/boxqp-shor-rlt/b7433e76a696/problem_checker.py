import random

import numpy as np


OBJECTIVE_SENSE = 'maximize'

# DIMACS-style relative errors, as the library measures an SDP solution: the linear requirements' violations,
# ||v||_2 / (1 + ||b||_1), and the moment matrix's max(0, -smallest eigenvalue) / (1 + ||b||_1), with b the
# right-hand sides the requirements state (Y_00 = 1 and the -1 of each lower McCormick row), must each be at most
# TOLERANCE.
TOLERANCE = 1e-5

SLACKS = (('nonnegativity_slacks', 'a'), ('upper_bound_slacks', 'b'), ('lower_bound_slacks', 'd'))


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
        issues.append(f'{name} must be symmetric; its largest asymmetry |Y_rs - Y_sr| is {asymmetry:.3g}.')
    symmetric = (array + array.T) / 2.0
    smallest = float(np.linalg.eigvalsh(symmetric)[0]) if array.size else 0.0
    if max(0.0, -smallest) / scale > TOLERANCE:
        issues.append(f'{name} must be positive semidefinite; its smallest eigenvalue is {smallest:.6g} '
                      f'(relative error {max(0.0, -smallest) / scale:.3g} > {TOLERANCE:g}).')
    return symmetric


def _pairs(n, kind):
    """The index pairs of a slack family: i <= j, or every ordered pair for the upper-bound slacks."""
    if kind == 'b':
        return [(i, j) for i in range(1, n + 1) for j in range(1, n + 1)]
    return [(i, j) for i in range(1, n + 1) for j in range(i, n + 1)]


def _slack_values(value, n, kind, field, issues):
    """A slack family as {(i, j): value}, from a dict keyed '<kind>_i_j' or an n x n nested list [i-1][j-1]."""
    pairs = _pairs(n, kind)
    found = {}
    for i, j in pairs:
        try:
            if isinstance(value, dict):
                item = value[f'{kind}_{i}_{j}']
            else:
                item = value[i - 1][j - 1]
            found[(i, j)] = float(item)
        except (KeyError, IndexError, TypeError, ValueError):
            issues.append(f'{field} must give the number {kind}_{i}_{j} (and every other {kind}_i_j).')
            return None
    if not all(np.isfinite(list(found.values()))):
        issues.append(f'{field} has values that are not finite numbers.')
        return None
    return found


def check_solution(data, solution):
    n = int(data['n'])
    if not isinstance(solution, dict) or any(key not in solution for key in
                                             ['moment_matrix'] + [field for field, _ in SLACKS]):
        return ['The solution must be a dict with the keys moment_matrix, nonnegativity_slacks, upper_bound_slacks '
                'and lower_bound_slacks.']
    issues = []
    matrix = _square(solution['moment_matrix'], n + 1, 'moment_matrix', issues)
    slacks = {kind: _slack_values(solution[field], n, kind, field, issues) for field, kind in SLACKS}
    if matrix is None or any(values is None for values in slacks.values()):
        return issues
    scale = 1.0 + 1.0 + n * (n + 1) / 2.0  # 1 + ||b||_1: Y_00 = 1 and the -1 of each lower McCormick row
    y = _symmetric_psd(matrix, 'moment_matrix', scale, issues)
    x = y[0, 1:]
    X = y[1:, 1:]
    groups = []
    groups.append(('The normalization Y_00 must equal 1', [abs(y[0, 0] - 1.0)]))
    groups.append(('Each x_i = Y_i0 must lie in [0, 1]',
                   [max(0.0, -x[i], x[i] - 1.0) for i in range(n)]))
    pairs = _pairs(n, 'a')
    ordered = _pairs(n, 'b')
    groups.append(('McCormick: X_ij >= 0 for each pair i <= j', [max(0.0, -X[i - 1, j - 1]) for i, j in pairs]))
    groups.append(('McCormick: X_ij - x_i - x_j >= -1 for each pair i <= j',
                   [max(0.0, -(1.0 - x[i - 1] - x[j - 1] + X[i - 1, j - 1])) for i, j in pairs]))
    groups.append(('McCormick: X_ij - x_i <= 0 for each ordered pair i, j',
                   [max(0.0, X[i - 1, j - 1] - x[i - 1]) for i, j in ordered]))
    expressions = {
        'a': lambda i, j: X[i - 1, j - 1],
        'b': lambda i, j: x[i - 1] - X[i - 1, j - 1],
        'd': lambda i, j: 1.0 - x[i - 1] - x[j - 1] + X[i - 1, j - 1],
    }
    texts = {'a': 'X_ij', 'b': 'x_i - X_ij', 'd': '1 - x_i - x_j + X_ij'}
    for field, kind in SLACKS:
        values = slacks[kind]
        groups.append((f'Each slack {kind}_i_j of {field} must be nonnegative',
                       [max(0.0, -value) for value in values.values()]))
        groups.append((f'Each slack {kind}_i_j of {field} must equal {texts[kind]}',
                       [abs(value - expressions[kind](i, j)) for (i, j), value in values.items()]))
    every = []
    reported = False
    for label, violations in groups:
        violations = np.array(violations, dtype=float)
        every.append(violations)
        error = float(np.linalg.norm(violations)) / scale
        if error > TOLERANCE:
            issues.append(f'{label}: relative error {error:.3g} > {TOLERANCE:g} (largest violation '
                          f'{float(violations.max()):.3g}).')
            reported = True
    total = float(np.linalg.norm(np.concatenate(every))) / scale
    if total > TOLERANCE and not reported:
        issues.append(f'The linear requirements together exceed the tolerance: relative error {total:.3g}.')
    return issues


def solution_objective(data, solution):
    """(1/2) sum_i Q_ii X_ii + sum_{i<j} Q_ij X_ij + sum_i c_i x_i, read from the symmetric part of Y."""
    n = int(data['n'])
    matrix = np.array(solution['moment_matrix'], dtype=float)
    y = (matrix + matrix.T) / 2.0
    q = np.array(data['quadratic_coefficients'], dtype=float).reshape(n, n)
    q = (q + q.T) / 2.0
    c = np.array(data['linear_coefficients'], dtype=float)
    return float(0.5 * np.sum(q * y[1:, 1:]) + c @ y[0, 1:])


def random_solutions(data, seed, count):
    """Convex combinations of lifted box points [1; x][1; x]^T, x in [0, 1]^n (vertices, interior points or a mix),
    with the slacks they determine: every McCormick product holds for each point and so for the combination."""
    n = int(data['n'])
    rng = random.Random(seed)
    solutions = []
    for _ in range(max(0, int(count))):
        weights = [rng.random() + 0.1 for _ in range(rng.randint(1, 3))]
        total = sum(weights)
        y = np.zeros((n + 1, n + 1))
        for weight in weights:
            style = rng.random()
            if style < 0.4:
                x = [float(rng.randint(0, 1)) for _ in range(n)]
            elif style < 0.7:
                x = [rng.random() for _ in range(n)]
            else:
                x = [float(rng.randint(0, 1)) if rng.random() < 0.5 else rng.random() for _ in range(n)]
            v = np.array([1.0] + x)
            y += (weight / total) * np.outer(v, v)
        x = y[0, 1:]
        X = y[1:, 1:]
        solution = {'moment_matrix': y.tolist()}
        solution['nonnegativity_slacks'] = {f'a_{i}_{j}': float(X[i - 1, j - 1]) for i, j in _pairs(n, 'a')}
        solution['upper_bound_slacks'] = {f'b_{i}_{j}': float(x[i - 1] - X[i - 1, j - 1]) for i, j in _pairs(n, 'b')}
        solution['lower_bound_slacks'] = {f'd_{i}_{j}': float(1.0 - x[i - 1] - x[j - 1] + X[i - 1, j - 1])
                                          for i, j in _pairs(n, 'a')}
        solutions.append(solution)
    return solutions
