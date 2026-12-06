import random
from itertools import combinations

import numpy as np


OBJECTIVE_SENSE = 'minimize'
ABS_TOL = 1e-6
REL_TOL = 1e-6


def _pair_counts(data):
    counts = [{} for _ in range(data['num_exams'])]
    for student in range(data['num_students']):
        exams = sorted(set(data['student_exams'][student]))
        for first, second in combinations(exams, 2):
            row = counts[first]
            row[second] = row.get(second, 0) + 1
    return counts


def _assignment(data, solution):
    try:
        matrix = np.asarray(solution['exam_timeslot_assignment'])
    except (KeyError, TypeError, ValueError, IndexError):
        raise ValueError('Provide an exam_timeslot_assignment matrix.') from None
    shape = (data['num_exams'], data['num_timeslots'])
    if matrix.shape != shape:
        raise ValueError(f'The assignment matrix must have shape {shape}. Received {matrix.shape}.')
    if matrix.dtype.kind not in 'biuf':
        raise ValueError('Assignment entries must be real numbers.')
    return matrix.astype(float, copy=False)


def check_solution(data, solution):
    try:
        matrix = _assignment(data, solution)
    except ValueError as error:
        return [str(error)]

    errors = []
    near_zero = np.isclose(matrix, 0.0, atol=ABS_TOL, rtol=REL_TOL)
    near_one = np.isclose(matrix, 1.0, atol=ABS_TOL, rtol=REL_TOL)
    for exam, slot in np.argwhere(~(near_zero | near_one)):
        errors.append(f'Exam {exam}, slot {slot} has a nonbinary assignment value.')

    totals = matrix.sum(axis=1)
    for exam in np.flatnonzero(~np.isclose(totals, 1.0, atol=ABS_TOL, rtol=REL_TOL)):
        errors.append(f'Exam {exam} has assignment sum {totals[exam]}. It must sum to one.')

    for first, counts in enumerate(_pair_counts(data)):
        if counts:
            others = list(counts)
            simultaneous = matrix[first] + matrix[others] > 1.0 + (ABS_TOL + REL_TOL)
            for index, slot in np.argwhere(simultaneous):
                errors.append(f'Exams {first} and {others[index]} share students and exceed the assignment limit in slot {slot}.')
    return errors


def solution_objective(data, solution):
    matrix = _assignment(data, solution)
    # exposure[e, t] is the penalty that exam e creates for a shared exam in slot t.
    exposure = np.zeros_like(matrix)
    for distance in range(1, min(6, data['num_timeslots'])):
        weight = data['proximity_weights'][distance - 1]
        exposure[:, distance:] += weight * matrix[:, :-distance]
        exposure[:, :-distance] += weight * matrix[:, distance:]

    points = 0.0
    for first, counts in enumerate(_pair_counts(data)):
        if counts:
            others = list(counts)
            shared_students = np.asarray([counts[second] for second in others], dtype=float)
            points += np.dot(shared_students, matrix[others] @ exposure[first])
    return float(points / data['num_students'])


def _greedy_coloring(neighbors, slots, rng):
    exams = len(neighbors)
    colors = [-1] * exams
    forbidden = [set() for _ in range(exams)]
    priority = [rng.random() for _ in range(exams)]
    remaining = set(range(exams))
    while remaining:
        exam = max(remaining, key=lambda e: (len(forbidden[e]), len(neighbors[e]), priority[e]))
        color = next((t for t in range(slots) if t not in forbidden[exam]), None)
        if color is None:
            return None
        colors[exam] = color
        remaining.remove(exam)
        for other in neighbors[exam]:
            forbidden[other].add(color)
    return colors


def _witness_coloring(data, neighbors, slots):
    witness = data.get('feasibility_witness')
    if not isinstance(witness, dict):
        return None
    colors = []
    for exam in range(len(neighbors)):
        selected = [t for t in range(slots) if witness.get(f'x_{exam}_{t}') == 1]
        if len(selected) != 1:
            return None
        colors.append(selected[0])
    if any(colors[e] == colors[f] for e, adjacent in enumerate(neighbors) for f in adjacent if e < f):
        return None
    return colors


def random_solutions(data, seed, count):
    if count <= 0:
        return []
    rng = random.Random(seed)
    exams = data['num_exams']
    slots = data['num_timeslots']
    neighbors = [set() for _ in range(exams)]
    for first, counts in enumerate(_pair_counts(data)):
        neighbors[first].update(counts)
        for second in counts:
            neighbors[second].add(first)

    colors = _greedy_coloring(neighbors, slots, rng)
    if colors is None:
        colors = _witness_coloring(data, neighbors, slots)
    for _ in range(24):
        if colors is not None:
            break
        colors = _greedy_coloring(neighbors, slots, rng)
    if colors is None:
        return []

    results = []
    seen = set()
    order = list(range(exams))
    repeated = 0
    while len(results) < count and repeated < 64:
        rng.shuffle(order)
        for exam in order:
            occupied = {colors[other] for other in neighbors[exam]}
            choices = [t for t in range(slots) if t not in occupied]
            colors[exam] = rng.choice(choices)
        permutation = list(range(slots))
        rng.shuffle(permutation)
        colors = [permutation[t] for t in colors]
        key = tuple(colors)
        if key in seen:
            repeated += 1
            continue
        repeated = 0
        seen.add(key)
        matrix = [[0] * slots for _ in range(exams)]
        for exam, slot in enumerate(colors):
            matrix[exam][slot] = 1
        results.append({'exam_timeslot_assignment': matrix})
        if slots == 1 or exams == 0:
            break
    return results
