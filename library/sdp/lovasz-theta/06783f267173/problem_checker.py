import math
import random

import numpy as np


OBJECTIVE_SENSE = 'maximize'

# DIMACS-style relative errors, as the library measures an SDP solution: the linear requirements' violations,
# ||v||_2 / (1 + ||b||_1), and the matrix's max(0, -smallest eigenvalue) / (1 + ||b||_1), with b the right-hand sides
# the requirements state (the unit trace; every edge entry has right-hand side 0), must each be at most TOLERANCE.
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


def check_solution(data, solution):
    vertices = list(data['vertices'])
    n = len(vertices)
    if not isinstance(solution, dict) or 'x' not in solution:
        return ['The solution must be a dict with the key x.']
    issues = []
    matrix = _square(solution['x'], n, 'x', issues)
    if matrix is None:
        return issues
    scale = 2.0  # 1 + ||b||_1
    matrix = _symmetric_psd(matrix, 'x', scale, issues)
    position = {vertex: k for k, vertex in enumerate(vertices)}
    edges = [(position[i], position[j]) for i, j in data['edges']]
    trace = float(np.trace(matrix))
    _linear([
        ('The sum of the diagonal entries of x must equal 1.', [abs(trace - 1.0)],
         lambda k: f'the trace {trace:.6g}'),
        ('Every edge {i, j} must have x[i][j] = 0.', [abs(matrix[a, b]) for a, b in edges],
         lambda k: f'edge {list(data["edges"][k])}'),
    ], scale, issues)
    return issues


def solution_objective(data, solution):
    """The sum of all entries of x over ordered vertex pairs."""
    return float(np.sum(np.array(solution['x'], dtype=float)))


def _stable_set(n, neighbours, rng):
    order = list(range(n))
    rng.shuffle(order)
    chosen = []
    blocked = set()
    for v in order:
        if v not in blocked:
            chosen.append(v)
            blocked.add(v)
            blocked.update(neighbours[v])
    return chosen


def random_solutions(data, seed, count):
    """Convex combinations of (1/|S|) 1_S 1_S^T for random maximal stable sets S: trace one, zero on every edge
    (no edge lies inside a stable set) and positive semidefinite."""
    vertices = list(data['vertices'])
    n = len(vertices)
    position = {vertex: k for k, vertex in enumerate(vertices)}
    neighbours = [set() for _ in range(n)]
    for i, j in data['edges']:
        a, b = position[i], position[j]
        neighbours[a].add(b)
        neighbours[b].add(a)
    rng = random.Random(seed)
    solutions = []
    for _ in range(max(0, int(count))):
        weights = [rng.random() + 0.1 for _ in range(rng.randint(1, 3))]
        total = sum(weights)
        matrix = np.zeros((n, n))
        for weight in weights:
            members = _stable_set(n, neighbours, rng)
            indicator = np.zeros(n)
            indicator[members] = 1.0
            matrix += (weight / total / len(members)) * np.outer(indicator, indicator)
        solutions.append({'x': matrix.tolist()})
    return solutions
