import math
import random

import numpy as np


OBJECTIVE_SENSE = 'minimize'

# DIMACS-style relative errors, as the library measures an SDP solution: the violations of the linear requirements
# (nonnegative volumes), ||v||_2 / (1 + ||b||_1), and the semidefinite condition's max(0, -smallest eigenvalue) /
# (1 + ||b||_1) must each be at most TOLERANCE. b holds the constants of the compliance matrix [[gamma, f^T], [f, K(t)]]:
# the compliance bound gamma and the load vector f.
TOLERANCE = 1e-5


def _vector(value, size, name, issues):
    """The solution's vector as a float array of the given length, or None with an issue."""
    try:
        array = np.array(value, dtype=float)
    except (TypeError, ValueError):
        issues.append(f'{name} must be a list of {size} numbers.')
        return None
    if array.shape != (size,):
        issues.append(f'{name} must be a list of {size} numbers; found shape {array.shape}.')
        return None
    if not np.all(np.isfinite(array)):
        issues.append(f'{name} has entries that are not finite numbers.')
        return None
    return array


def _bars(data):
    """Per candidate bar, E / l^2 and the free coordinates and components of its direction vector g."""
    coordinates = data['node_coordinates']
    fixed = {2 * int(node) + int(axis) for node, axis in data['fixed_dofs']}
    free = {}
    for coordinate in range(2 * len(coordinates)):
        if coordinate not in fixed:
            free[coordinate] = len(free)
    modulus = float(data['young_modulus'])
    bars = []
    for p, q in data['bar_endpoints']:
        p, q = int(p), int(q)
        dx = float(coordinates[q][0]) - float(coordinates[p][0])
        dy = float(coordinates[q][1]) - float(coordinates[p][1])
        length = math.hypot(dx, dy)
        direction = (dx / length, dy / length)
        indices, values = [], []
        for node, sign in ((p, -1.0), (q, 1.0)):
            for axis in range(2):
                index = free.get(2 * node + axis)
                if index is not None:
                    indices.append(index)
                    values.append(sign * direction[axis])
        bars.append((modulus / (length * length), indices, np.array(values)))
    return bars, len(free)


def _stiffness(bars, size, volumes):
    """K(t) = sum_i t_i (E / l_i^2) g_i g_i^T on the free coordinates."""
    matrix = np.zeros((size, size))
    for (factor, indices, values), volume in zip(bars, volumes):
        if indices:
            matrix[np.ix_(indices, indices)] += volume * factor * np.outer(values, values)
    return matrix


def check_solution(data, solution):
    if not isinstance(solution, dict) or 'bar_volumes' not in solution:
        return ['The solution must be a dict with the key bar_volumes.']
    issues = []
    volumes = _vector(solution['bar_volumes'], len(data['bar_endpoints']), 'bar_volumes', issues)
    if volumes is None:
        return issues
    bars, size = _bars(data)
    load = np.array(data['load_vector'], dtype=float)
    if load.shape != (size,):
        return [f'The load vector has {load.shape[0]} entries for {size} free coordinates.']
    gamma = float(data['compliance_bound'])
    scale = 1.0 + abs(gamma) + float(np.sum(np.abs(load)))
    negative = np.maximum(0.0, -volumes)
    error = float(np.linalg.norm(negative)) / scale
    if error > TOLERANCE:
        worst = int(np.argmax(negative))
        issues.append(f'Every bar volume must be at least 0; relative error {error:.3g}, worst bar {worst} with '
                      f'volume {volumes[worst]:.6g}.')
    matrix = np.zeros((size + 1, size + 1))
    matrix[0, 0] = gamma
    matrix[0, 1:] = load
    matrix[1:, 0] = load
    matrix[1:, 1:] = _stiffness(bars, size, volumes)
    smallest = float(np.linalg.eigvalsh(matrix)[0])
    if max(0.0, -smallest) / scale > TOLERANCE:
        issues.append(f'The load must be carried within the compliance bound: every eigenvalue of '
                      f'[[gamma, f^T], [f, K(t)]] must be at least 0, and its smallest is {smallest:.6g} (relative '
                      f'error {max(0.0, -smallest) / scale:.3g} > {TOLERANCE:g}).')
    return issues


def solution_objective(data, solution):
    """Total material volume sum_i t_i."""
    return float(math.fsum(float(value) for value in solution['bar_volumes']))


def random_solutions(data, seed, count):
    """Random positive volumes on every bar, which make K(t) positive definite, scaled so that the compliance
    f^T K(t)^-1 f (inversely proportional to the scale) lies at or below the bound gamma."""
    rng = random.Random(seed)
    bars, size = _bars(data)
    load = np.array(data['load_vector'], dtype=float)
    gamma = float(data['compliance_bound'])
    solutions = []
    for _ in range(max(0, int(count))):
        low = rng.choice((0.01, 0.1, 0.5))
        volumes = np.array([rng.uniform(low, 1.0) for _ in bars])
        stiffness = _stiffness(bars, size, volumes)
        try:
            displacement = np.linalg.solve(stiffness, load)
        except np.linalg.LinAlgError:
            continue
        compliance = float(load @ displacement)
        if not math.isfinite(compliance) or compliance < 0.0 or gamma <= 0.0:
            continue
        factor = max(compliance, 1e-12) / gamma * (1.0 + rng.uniform(0.001, 0.5))
        candidate = {'bar_volumes': (volumes * factor).tolist()}
        if not check_solution(data, candidate):
            solutions.append(candidate)
    return solutions
