import math
import random

import numpy as np


OBJECTIVE_SENSE = 'minimize'

# DIMACS-style relative errors, as the library measures an SDP solution: the linear requirements' violations,
# ||v||_2 / (1 + ||b||_1), and each semidefinite matrix's max(0, -smallest eigenvalue) / (1 + ||b||_1), with b the
# right-hand sides the requirements state (the identity block's entries 1, 1, 0, every measured squared distance, and
# 0 for the surpluses' nonnegativity), must each be at most TOLERANCE.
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


def _vector(value, size, name, issues):
    try:
        array = np.array(value, dtype=float)
    except (TypeError, ValueError):
        issues.append(f'{name} must be a vector of {size} numbers.')
        return None
    if array.shape != (size,):
        issues.append(f'{name} must be a vector of {size} numbers; found shape {array.shape}.')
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
        issues.append(f'{name} must be symmetric; its largest asymmetry |Z_pq - Z_qp| is {asymmetry:.3g}.')
    symmetric = (array + array.T) / 2.0
    smallest = float(np.linalg.eigvalsh(symmetric)[0]) if array.size else 0.0
    if max(0.0, -smallest) / scale > TOLERANCE:
        issues.append(f'{name} must be positive semidefinite; its smallest eigenvalue is {smallest:.6g} '
                      f'(relative error {max(0.0, -smallest) / scale:.3g} > {TOLERANCE:g}).')
    return symmetric


def _residuals(data, lifted, pair_surplus, anchor_surplus):
    """The residuals of the two reading families, as the requirements state them."""
    n = int(data['num_sensors'])
    anchors = np.array(data['anchor_positions'], dtype=float).reshape(2, -1)
    pairs = [(int(i) - 1, int(j) - 1) for i, j in data['sensor_pairs']]
    links = [(int(j) - 1, int(k) - 1) for j, k in data['sensor_anchor_pairs']]
    pair_values = np.array(data['sensor_pair_squared_distances'], dtype=float)
    link_values = np.array(data['sensor_anchor_squared_distances'], dtype=float)
    pair_res = np.array([lifted[i, i] + lifted[j, j] - 2.0 * lifted[i, j] - u - b
                         for (i, j), u, b in zip(pairs, pair_surplus, pair_values)])
    link_res = []
    for (j, k), v, h in zip(links, anchor_surplus, link_values):
        a = anchors[:, k]
        position = lifted[n:n + 2, j]
        link_res.append(lifted[j, j] - 2.0 * float(a @ position) + float(a @ a) - v - h)
    return pair_res, np.array(link_res), pairs, links


def check_solution(data, solution):
    n = int(data['num_sensors'])
    keys = ('lifted_matrix', 'sensor_pair_surpluses', 'sensor_anchor_surpluses')
    if not isinstance(solution, dict) or any(key not in solution for key in keys):
        return ['The solution must be a dict with the keys lifted_matrix, sensor_pair_surpluses and '
                'sensor_anchor_surpluses.']
    issues = []
    lifted = _square(solution['lifted_matrix'], n + 2, 'lifted_matrix', issues)
    pair_surplus = _vector(solution['sensor_pair_surpluses'], len(data['sensor_pairs']), 'sensor_pair_surpluses',
                           issues)
    anchor_surplus = _vector(solution['sensor_anchor_surpluses'], len(data['sensor_anchor_pairs']),
                             'sensor_anchor_surpluses', issues)
    if lifted is None or pair_surplus is None or anchor_surplus is None:
        return issues
    sides = (2.0 + math.fsum(abs(float(b)) for b in data['sensor_pair_squared_distances'])
             + math.fsum(abs(float(h)) for h in data['sensor_anchor_squared_distances']))
    scale = 1.0 + sides  # 1 + ||b||_1
    lifted = _symmetric_psd(lifted, 'lifted_matrix', scale, issues)
    identity = np.array([lifted[n, n] - 1.0, lifted[n + 1, n + 1] - 1.0, lifted[n, n + 1]])
    pair_res, link_res, pairs, links = _residuals(data, lifted, pair_surplus, anchor_surplus)
    negative = np.concatenate([np.maximum(0.0, -pair_surplus), np.maximum(0.0, -anchor_surplus)])
    groups = [
        ('The trailing 2 x 2 block of Z must equal the identity', np.abs(identity),
         lambda t: ['Z[n,n] = 1', 'Z[n+1,n+1] = 1', 'Z[n,n+1] = 0'][t]),
        ('Every sensor pair reading must satisfy Y_ii + Y_jj - 2Y_ij - u_t = its squared distance', np.abs(pair_res),
         lambda t: f'sensor pair row {t} {tuple(i + 1 for i in pairs[t])}'),
        ('Every sensor-anchor reading must satisfy Y_jj - 2a_k^T x_j + a_k^T a_k - v_t = its squared distance',
         np.abs(link_res), lambda t: f'sensor-anchor row {t} {(links[t][0] + 1, links[t][1] + 1)}'),
        ('Every surplus must be nonnegative', negative,
         lambda t: f'sensor_pair_surpluses[{t}]' if t < len(pair_surplus)
         else f'sensor_anchor_surpluses[{t - len(pair_surplus)}]'),
    ]
    total = math.sqrt(sum(float(np.sum(v * v)) for _, v, _ in groups)) / scale
    if total > TOLERANCE:
        reported = False
        for statement, violations, where in groups:
            error = float(np.linalg.norm(violations)) / scale if violations.size else 0.0
            if error > TOLERANCE:
                worst = int(np.argmax(violations))
                issues.append(f'{statement}; relative error {error:.3g} > {TOLERANCE:g}, worst at {where(worst)} '
                              f'(violation {violations[worst]:.6g}).')
                reported = True
        if not reported:
            issues.append(f'The equalities and surplus bounds together exceed the tolerance: relative error '
                          f'{total:.3g} > {TOLERANCE:g}.')
    return issues


def solution_objective(data, solution):
    """The sum of all surpluses, each measured edge once with weight one."""
    return math.fsum(float(u) for u in solution['sensor_pair_surpluses']) + \
        math.fsum(float(v) for v in solution['sensor_anchor_surpluses'])


def random_solutions(data, seed, count):
    """Random planar positions X with Y = X^T X + lam I + G G^T, lam at least the largest measured squared distance
    (half of it for sensor pairs), so that every lifted squared distance exceeds its reading and the surpluses the
    equalities define are nonnegative; Z = [[Y, X^T], [X, I]] is PSD because Y - X^T X is."""
    n = int(data['num_sensors'])
    anchors = np.array(data['anchor_positions'], dtype=float).reshape(2, -1)
    pair_values = [float(b) for b in data['sensor_pair_squared_distances']]
    link_values = [float(h) for h in data['sensor_anchor_squared_distances']]
    floor = max([b / 2.0 for b in pair_values] + link_values + [0.0])
    rng = random.Random(seed)
    solutions = []
    for _ in range(max(0, int(count))):
        positions = np.array([[rng.uniform(-0.5, 0.5) for _ in range(n)] for _ in range(2)])
        lam = floor * (1.0 + rng.random()) + 1e-9
        rank = rng.randint(0, 3)
        spread = np.array([[rng.gauss(0.0, 0.1) for _ in range(rank)] for _ in range(n)]).reshape(n, rank)
        gram = positions.T @ positions + lam * np.eye(n) + spread @ spread.T
        lifted = np.zeros((n + 2, n + 2))
        lifted[:n, :n] = gram
        lifted[n:, :n] = positions
        lifted[:n, n:] = positions.T
        lifted[n:, n:] = np.eye(2)
        lifted = (lifted + lifted.T) / 2.0
        pair_surplus = [lifted[i - 1, i - 1] + lifted[j - 1, j - 1] - 2.0 * lifted[i - 1, j - 1] - b
                        for (i, j), b in zip(data['sensor_pairs'], pair_values)]
        anchor_surplus = []
        for (j, k), h in zip(data['sensor_anchor_pairs'], link_values):
            a = anchors[:, k - 1]
            anchor_surplus.append(lifted[j - 1, j - 1] - 2.0 * float(a @ positions[:, j - 1]) + float(a @ a) - h)
        solutions.append({'lifted_matrix': lifted.tolist(),
                          'sensor_pair_surpluses': [float(u) for u in pair_surplus],
                          'sensor_anchor_surpluses': [float(v) for v in anchor_surplus]})
    return solutions
