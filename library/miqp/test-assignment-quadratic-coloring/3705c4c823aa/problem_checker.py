import math
import random

import numpy as np


OBJECTIVE_SENSE = 'minimize'


def _close(value, target):
    return math.isfinite(value) and abs(value - target) <= 1e-6 + 1e-6 * abs(target)


def check_solution(data, solution):
    n = data['num_desks']
    k = data['num_variants']
    if not isinstance(solution, dict) or 'desk_variant_assignment' not in solution:
        return ['The solution must contain desk_variant_assignment.']
    matrix = solution['desk_variant_assignment']
    if isinstance(matrix, np.ndarray):
        if matrix.ndim != 2 or matrix.shape != (n, k):
            return [f'The assignment matrix must have shape ({n}, {k}).']
    elif not isinstance(matrix, (list, tuple)):
        return ['The assignment must be a matrix indexed by desk and variant.']

    errors = []
    if len(matrix) != n:
        errors.append(f'Expected {n} desk rows, received {len(matrix)}.')
    for desk in range(min(n, len(matrix))):
        row = matrix[desk]
        if isinstance(row, np.ndarray) and row.ndim != 1:
            errors.append(f'Desk {desk} must have a one-dimensional assignment row.')
            continue
        if not isinstance(row, (list, tuple, np.ndarray)) or len(row) != k:
            errors.append(f'Desk {desk} must have exactly {k} variant entries.')
            continue

        values = []
        selected = 0
        for variant, entry in enumerate(row):
            if not isinstance(entry, (int, float, np.integer, np.floating, np.bool_)):
                errors.append(f'Desk {desk}, variant {variant} must have a numeric binary entry.')
                continue
            try:
                value = float(entry)
            except OverflowError:
                value = math.inf
            if not math.isfinite(value):
                errors.append(f'Desk {desk}, variant {variant} must have a finite binary entry.')
                continue
            values.append(value)
            if _close(value, 1.0):
                selected += 1
            elif not _close(value, 0.0):
                errors.append(f'Desk {desk}, variant {variant} violates the binary requirement.')

        if len(values) == k:
            try:
                total = math.fsum(values)
            except OverflowError:
                total = sum(values)
            if not _close(total, 1.0) or selected != 1:
                errors.append(f'Desk {desk} must receive exactly one variant.')
    return errors


def solution_objective(data, solution):
    errors = check_solution(data, solution)
    if errors:
        raise ValueError('\n'.join(errors))
    matrix = solution['desk_variant_assignment']
    n = data['num_desks']
    k = data['num_variants']
    colors = [next(v for v in range(k) if _close(float(matrix[i][v]), 1.0)) for i in range(n)]
    weights = data['proximity_weights']
    return math.fsum(weights[i][j - i - 1] for i in range(n) for j in range(i + 1, n) if colors[i] == colors[j])


def random_solutions(data, seed, count):
    n = data['num_desks']
    k = data['num_variants']
    rng = random.Random(seed)
    remaining = k ** n
    solutions = []
    swaps = {}
    for _ in range(min(count, remaining)):
        # Draw a distinct base-k encoding by swapping the sampled slot with the last available slot.
        slot = rng.randrange(remaining)
        encoding = swaps.get(slot, slot)
        remaining -= 1
        last = swaps.pop(remaining, remaining)
        if slot != remaining:
            swaps[slot] = last

        matrix = []
        for desk in range(n):
            encoding, variant = divmod(encoding, k)
            row = [0] * k
            row[variant] = 1
            matrix.append(row)
        solutions.append({'desk_variant_assignment': matrix})
    return solutions
