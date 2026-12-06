import math
import random

import numpy as np


OBJECTIVE_SENSE = 'minimize'

# DIMACS-style relative errors, as the library measures an SDP solution: the linear requirements' violations,
# ||v||_2 / (1 + ||b||_1), and the matrix's max(0, -smallest eigenvalue) / (1 + ||b||_1), with b the right-hand sides
# the requirements state (n unit diagonal entries and 1/(k-1) for every hard and soft pair; the slack bounds are 0),
# must each be at most TOLERANCE.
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


def _slacks(value, soft, issues):
    """The slack of each soft pair, in soft_interference_weights order, from a dict keyed s_i_j (or a list in that
    order); None with an issue when it is malformed."""
    if isinstance(value, dict):
        names = [f's_{i}_{j}' for i, j, _ in soft]
        missing = [name for name in names if name not in value]
        if missing:
            issues.append(f'separation_slack lacks {len(missing)} soft pairs, such as {missing[0]}.')
            return None
        raw = [value[name] for name in names]
    elif isinstance(value, (list, tuple)) and len(value) == len(soft):
        raw = list(value)
    else:
        issues.append('separation_slack must map s_i_j to the slack of each soft pair i < j.')
        return None
    try:
        slacks = np.array(raw, dtype=float)
    except (TypeError, ValueError):
        issues.append('separation_slack must hold numbers.')
        return None
    if slacks.shape != (len(soft),) or not np.all(np.isfinite(slacks)):
        issues.append('separation_slack must hold one finite number per soft pair.')
        return None
    return slacks


def check_solution(data, solution):
    n = int(data['num_transceivers'])
    k = int(data['num_channels'])
    distinct = -1.0 / (k - 1)
    hard = [(int(i), int(j)) for i, j in data['hard_pairs']]
    soft = [(int(i), int(j), float(w)) for i, j, w in data['soft_interference_weights']]
    if not isinstance(solution, dict) or 'correlation_matrix' not in solution or 'separation_slack' not in solution:
        return ['The solution must be a dict with the keys correlation_matrix and separation_slack.']
    issues = []
    matrix = _square(solution['correlation_matrix'], n, 'correlation_matrix', issues)
    slacks = _slacks(solution['separation_slack'], soft, issues)
    if matrix is None or slacks is None:
        return issues
    scale = 1.0 + n + (len(hard) + len(soft)) / (k - 1)  # 1 + ||b||_1
    matrix = _symmetric_psd(matrix, 'correlation_matrix', scale, issues)
    hard_values = np.array([matrix[i - 1, j - 1] for i, j in hard])
    soft_values = np.array([matrix[i - 1, j - 1] for i, j, _ in soft])
    _linear([
        ('Every diagonal entry X[i,i] must equal 1.', np.abs(np.diag(matrix) - 1.0),
         lambda r: f'transceiver {r + 1}'),
        ('Every hard pair must have X[i,j] = -1/(k-1).', np.abs(hard_values - distinct),
         lambda r: f'hard pair {list(hard[r])}'),
        ('Every soft pair must have X[i,j] - s[i,j] = -1/(k-1).', np.abs(soft_values - slacks - distinct),
         lambda r: f'soft pair {list(soft[r][:2])}'),
        ('Every soft-pair slack s[i,j] must be nonnegative (X[i,j] >= -1/(k-1)).', np.maximum(0.0, -slacks),
         lambda r: f'soft pair {list(soft[r][:2])}'),
    ], scale, issues)
    return issues


def solution_objective(data, solution):
    """<C, X> with C = (Diag(W e) + (k - 1) W) / (2k), W the soft interference weights."""
    k = int(data['num_channels'])
    matrix = np.array(solution['correlation_matrix'], dtype=float)
    total = 0.0
    for i, j, weight in data['soft_interference_weights']:
        a, b = int(i) - 1, int(j) - 1
        w = float(weight)
        total += w * (matrix[a, a] + matrix[b, b]) / (2 * k) + (k - 1) * w * (matrix[a, b] + matrix[b, a]) / (2 * k)
    return total


def _assignment(n, k, conflicts, rng):
    """A channel per transceiver with distinct channels on every hard pair (randomized greedy colouring by most
    constrained transceiver), or None."""
    channel = [None] * n
    saturation = [set() for _ in range(n)]
    uncoloured = list(range(n))
    rng.shuffle(uncoloured)
    while uncoloured:
        position = max(range(len(uncoloured)), key=lambda p: len(saturation[uncoloured[p]]))
        v = uncoloured.pop(position)
        free = [c for c in range(k) if c not in saturation[v]]
        if not free:
            return None
        channel[v] = rng.choice(free)
        for u in conflicts[v]:
            saturation[u].add(channel[v])
    return channel


def random_solutions(data, seed, count):
    """Convex combinations of channel assignments that separate every hard pair: X[i,j] = 1 for a shared channel and
    -1/(k-1) otherwise (the Gram matrix of simplex vertices), with each soft slack X[i,j] + 1/(k-1)."""
    n = int(data['num_transceivers'])
    k = int(data['num_channels'])
    distinct = -1.0 / (k - 1)
    soft = [(int(i), int(j)) for i, j, _ in data['soft_interference_weights']]
    conflicts = [set() for _ in range(n)]
    for i, j in data['hard_pairs']:
        conflicts[int(i) - 1].add(int(j) - 1)
        conflicts[int(j) - 1].add(int(i) - 1)
    rng = random.Random(seed)
    solutions = []
    for _ in range(max(0, int(count))):
        weights = [rng.random() + 0.1 for _ in range(rng.randint(1, 3))]
        total = sum(weights)
        matrix = np.zeros((n, n))
        for weight in weights:
            channel = None
            for _ in range(20):
                channel = _assignment(n, k, conflicts, rng)
                if channel is not None:
                    break
            if channel is None:
                return solutions
            labels = np.array(channel)
            matrix += (weight / total) * np.where(labels[:, None] == labels[None, :], 1.0, distinct)
        np.fill_diagonal(matrix, 1.0)
        slack = {f's_{i}_{j}': max(0.0, float(matrix[i - 1, j - 1]) - distinct) for i, j in soft}
        solutions.append({'correlation_matrix': matrix.tolist(), 'separation_slack': slack})
    return solutions
