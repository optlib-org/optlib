import math
import random

import numpy as np


OBJECTIVE_SENSE = 'maximize'
ATOL = 1e-6
RTOL = 1e-6


def _matrix(record, field, rows, columns):
    try:
        values = np.asarray(record[field])
    except (KeyError, TypeError, ValueError, OverflowError) as exc:
        raise ValueError(f'{field} must supply a rectangular {rows} by {columns} array.') from exc
    if values.shape != (rows, columns):
        raise ValueError(f'{field} must have shape ({rows}, {columns}), received {values.shape}.')
    if values.dtype.kind not in 'biuf':
        raise ValueError(f'{field} must contain real numeric entries.')
    return values.astype(float, copy=False)


def _close(values, target):
    return np.isclose(values, target, atol=ATOL, rtol=RTOL)


def check_objects(data):
    n = data.get('num_nodes')
    if isinstance(n, (bool, np.bool_)) or not isinstance(n, (int, np.integer)) or n < 0:
        return ['The weighted graph needs an integer node count to identify its adjacency rows and columns.']
    try:
        adjacency = _matrix(data, 'adjacency_matrix', n, n)
    except ValueError as exc:
        return [f'The weighted graph is invalid. {exc}']

    issues = []
    finite = np.isfinite(adjacency)
    bad_weights = np.argwhere(~finite)
    if bad_weights.size:
        i, h = bad_weights[0] + 1
        issues.append(f'The weighted graph needs a finite weight for node pair ({i}, {h}).')
    diagonal = adjacency.diagonal()
    loops = np.flatnonzero(np.isfinite(diagonal) & ~_close(diagonal, 0.0))
    if loops.size:
        issues.append(f'The weighted graph has nonzero self-adjacency at node {loops[0] + 1}.')
    unequal = finite & finite.T & ~_close(adjacency, adjacency.T) & ~_close(adjacency.T, adjacency)
    mismatches = np.argwhere(np.triu(unequal, k=1))
    if mismatches.size:
        i, h = mismatches[0] + 1
        issues.append(f'The weighted graph gives different weights to the two directions of edge ({i}, {h}).')
    return issues


def check_solution(data, solution):
    n = data['num_nodes']
    k = data['max_communities']
    try:
        x = _matrix(solution, 'membership', n, k)
    except ValueError as exc:
        return [str(exc)]

    issues = []
    binary = _close(x, 0.0) | _close(x, 1.0)
    for i, j in np.argwhere(~binary):
        issues.append(f'Membership of node {i + 1} in label {j + 1} must be binary.')
    for i, row in enumerate(x):
        if not np.isfinite(row).all() or not _close(row.sum(), 1.0):
            issues.append(f'The memberships of node {i + 1} must sum to one.')
    return issues


def solution_objective(data, solution):
    n = data['num_nodes']
    adjacency = _matrix(data, 'adjacency_matrix', n, n)
    x = _matrix(solution, 'membership', n, data['max_communities'])
    if not np.isfinite(adjacency).all() or not np.isfinite(x).all():
        raise ValueError('Objective evaluation requires finite edge weights and memberships.')
    degrees = adjacency.sum(axis=1)
    total_degree = float(degrees.sum())
    if total_degree == 0.0:
        raise ValueError('The modularity matrix is undefined when total degree is zero.')

    observed = np.sum(x * (adjacency @ x))
    label_degrees = degrees @ x
    expected = np.dot(label_degrees / total_degree, label_degrees)
    deviations = x.sum(axis=1) - 1.0
    penalty = data['penalty_strength'] * np.dot(deviations, deviations)
    return float(observed - expected - penalty)


def random_solutions(data, seed, count):
    if count <= 0:
        return []
    rng = random.Random(seed)
    n = int(data['num_nodes'])
    k = int(data['max_communities'])
    population = k ** n
    target = min(count, population)
    assignments = []
    seen = set()

    # Cover different numbers of occupied labels, including unused-label cases.
    sizes = range(1, min(n, k) + 1)
    for size in rng.sample(sizes, min(len(sizes), target)):
        occupied = rng.sample(range(k), size)
        labels = occupied + rng.choices(occupied, k=n - size)
        rng.shuffle(labels)
        assignment = tuple(labels)
        assignments.append(assignment)
        seen.add(assignment)

    if len(assignments) < target:
        # A coprime stride visits each base-k assignment exactly once.
        rank = rng.randrange(population)
        stride = rng.randrange(1, population + 1)
        while math.gcd(stride, population) != 1:
            stride = rng.randrange(1, population + 1)
        while len(assignments) < target:
            value = rank
            labels = []
            for _ in range(n):
                value, label = divmod(value, k)
                labels.append(label)
            assignment = tuple(labels)
            if assignment not in seen:
                seen.add(assignment)
                assignments.append(assignment)
            rank = (rank + stride) % population

    return [{'membership': [[int(label == j) for j in range(k)] for label in assignment]}
            for assignment in assignments]
