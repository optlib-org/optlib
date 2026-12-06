import itertools
import random

import numpy as np


OBJECTIVE_SENSE = 'minimize'
ABS_TOL = 1e-6
REL_TOL = 1e-6


def _assignment(data, solution):
    n = data['n']
    try:
        matrix = np.asarray(solution['assignment'])
    except (KeyError, IndexError, TypeError, ValueError, OverflowError):
        raise ValueError('Supply assignment as a rectangular numeric matrix.') from None
    if matrix.shape != (n, n):
        raise ValueError(f'Assignment must have {n} rows and {n} columns. Received shape {matrix.shape}.')
    if matrix.dtype.kind not in 'biuf':
        raise ValueError('Assignment entries must be real numbers.')
    return matrix.astype(float, copy=False)


def check_solution(data, solution):
    try:
        assignment = _assignment(data, solution)
    except ValueError as error:
        return [str(error)]

    errors = []
    near_zero = np.isclose(assignment, 0.0, atol=ABS_TOL, rtol=REL_TOL)
    near_one = np.isclose(assignment, 1.0, atol=ABS_TOL, rtol=REL_TOL)
    for i, k in np.argwhere(~(near_zero | near_one)):
        errors.append(f'Assignment for facility {i + 1} at location {k + 1} must be binary. Received {assignment[i, k]}.')

    with np.errstate(invalid='ignore', over='ignore'):
        row_sums = assignment.sum(axis=1)
        column_sums = assignment.sum(axis=0)
    for i in np.flatnonzero(~np.isclose(row_sums, 1.0, atol=ABS_TOL, rtol=REL_TOL)):
        errors.append(f'Facility {i + 1} must occupy exactly one location. Its row sums to {row_sums[i]}.')
    for k in np.flatnonzero(~np.isclose(column_sums, 1.0, atol=ABS_TOL, rtol=REL_TOL)):
        errors.append(f'Location {k + 1} must hold exactly one facility. Its column sums to {column_sums[k]}.')
    return errors


def solution_objective(data, solution):
    assignment = _assignment(data, solution)
    flow = np.asarray(data['flow'], dtype=float)
    distance = np.asarray(data['distance'], dtype=float)
    facility_distances = assignment @ distance @ assignment.T
    return float(np.sum(flow * facility_distances))


def random_solutions(data, seed, count):
    if count <= 0:
        return []
    n = data['n']
    rng = random.Random(seed)
    locations = list(range(n))
    rng.shuffle(locations)
    tail = list(range(1, n))
    rng.shuffle(tail)
    solutions = []

    # Fix the first facility at position zero, then rotate all positions together.
    # Each permutation has a unique rotation that puts its first position at zero.
    for ordering in itertools.permutations(tail):
        positions = (0,) + ordering
        for shift in range(n):
            assignment = [[0] * n for _ in range(n)]
            for i, position in enumerate(positions):
                k = locations[(position + shift) % n]
                assignment[i][k] = 1
            solutions.append({'assignment': assignment})
            if len(solutions) == count:
                return solutions
    return solutions
