import math
import random

import numpy as np


OBJECTIVE_SENSE = 'minimize'


def _targets(data):
    n = int(data['grid_resolution']) ** 3
    units = int(data['formula_units'])
    counts = [units * int(c) for c in data['formula_counts']]
    if len(counts) != len(data['elements']):
        raise ValueError('Each element needs a formula count.')
    return n, counts + [n - sum(counts)]


def _allocation(solution, n, width):
    try:
        matrix = np.asarray(solution['site_allocation'])
    except (KeyError, TypeError, ValueError, IndexError):
        raise ValueError('site_allocation must be a rectangular numeric matrix.') from None
    if matrix.shape != (n, width):
        raise ValueError(f'site_allocation has shape {matrix.shape}, expected {(n, width)}.')
    if matrix.dtype.kind not in 'biuf':
        raise ValueError('site_allocation entries must be real numbers.')
    return matrix.astype(float, copy=False)


def check_solution(data, solution):
    n, targets = _targets(data)
    try:
        x = _allocation(solution, n, len(targets))
    except ValueError as error:
        return [str(error)]

    errors = []
    binary = np.isclose(x, 0.0, atol=1e-6, rtol=1e-6) | np.isclose(x, 1.0, atol=1e-6, rtol=1e-6)
    for p, label in np.argwhere(~binary):
        errors.append(f'site_allocation[{p}][{label}] must be binary, received {x[p, label]}.')

    with np.errstate(invalid='ignore', over='ignore'):
        row_sums = x.sum(axis=1)
        column_sums = x.sum(axis=0)
    for p in np.flatnonzero(~np.isclose(row_sums, 1.0, atol=1e-6, rtol=1e-6)):
        errors.append(f'Site {p} must select exactly one label, received a row sum of {row_sums[p]}.')
    names = list(data['elements']) + ['void']
    for label in np.flatnonzero(~np.isclose(column_sums, targets, atol=1e-6, rtol=1e-6)):
        errors.append(f'Column {label} ({names[label]}) must total {targets[label]}, received {column_sums[label]}.')
    return errors


def solution_objective(data, solution):
    n, targets = _targets(data)
    x = _allocation(solution, n, len(targets))[:, :-1]
    active = [(int(p), int(t), float(x[p, t])) for p, t in np.argwhere(x != 0)]
    alpha = data['pair_energy_coefficients']
    return math.fsum(float(alpha[p][q][t][u]) * xp * xq
                     for p, t, xp in active for q, u, xq in active)


def random_solutions(data, seed, count):
    n, targets = _targets(data)
    if count <= 0 or any(c < 0 for c in targets):
        return []
    rng = random.Random(seed)
    population = 1
    remaining = n
    for c in targets:
        population *= math.comb(remaining, c)
        remaining -= c

    # Sample distinct multiset-permutation ranks, even when the population exceeds machine integer range.
    ranks = []
    selected = set()
    for upper in range(population - min(count, population), population):
        draw = rng.randrange(upper + 1)
        rank = upper if draw in selected else draw
        selected.add(rank)
        ranks.append(rank)
    rng.shuffle(ranks)

    solutions = []
    for rank in ranks:
        counts = targets.copy()
        completions = population
        matrix = []
        for remaining in range(n, 0, -1):
            for label, available in enumerate(counts):
                block = completions * available // remaining
                if rank < block:
                    row = [0] * len(counts)
                    row[label] = 1
                    matrix.append(row)
                    counts[label] -= 1
                    completions = block
                    break
                rank -= block
        solutions.append({'site_allocation': matrix})
    return solutions


def _grid_point(position, g):
    try:
        coords = np.asarray(position)
    except (ValueError, TypeError, OverflowError):
        return None
    if coords.shape != (3,) or coords.dtype.kind not in 'biuf':
        return None
    indices = []
    for coordinate in coords:
        value = float(coordinate)
        if not math.isfinite(value) or value < -1e-6 or value > 1.0 + 2e-6:
            return None
        index = min(g - 1, max(0, round(value * g)))
        expected = index / g
        if abs(value - expected) > 1e-6 + 1e-6 * abs(expected):
            return None
        indices.append(index)
    return tuple(indices)


def check_objects(data):
    positions = data.get('fractional_positions')
    if not isinstance(positions, (list, tuple, np.ndarray)) or (isinstance(positions, np.ndarray) and positions.ndim == 0):
        return ['Candidate lattice sites require a fractional_positions array of coordinate triples.']
    g = data.get('grid_resolution')
    if isinstance(g, (bool, np.bool_)) or not isinstance(g, (int, np.integer)) or g <= 0:
        message = 'Grid membership and completeness require a positive integer grid_resolution.'
        return [f'Candidate lattice site {p}. {message}' for p in range(len(positions))] or [message]
    g = int(g)
    errors = []
    if len(positions) != g ** 3:
        errors.append(f'fractional_positions contains {len(positions)} candidate sites, expected {g ** 3}.')
    sites_by_point = {}
    for p, position in enumerate(positions):
        point = _grid_point(position, g)
        if point is None:
            errors.append(f'Candidate lattice site {p} must have three fractional grid coordinates with indices from 0 through {g - 1}.')
        else:
            sites_by_point.setdefault(point, []).append(p)
    for point, sites in sites_by_point.items():
        if len(sites) > 1:
            for p in sites:
                errors.append(f'Candidate lattice site {p} violates uniqueness. Grid point {point} occurs {len(sites)} times.')
    return errors
