import itertools
import math
import random

import numpy as np

OBJECTIVE_SENSE = 'minimize'


def check_solution(data, solution):
    n = data['n']
    m = data['m']
    if not isinstance(solution, dict) or 'selected' not in solution:
        return ['The solution must contain the selected vector.']
    selected = solution['selected']
    if isinstance(selected, np.ndarray):
        if selected.ndim != 1:
            return ['The selected vector must be one-dimensional.']
    elif not isinstance(selected, (list, tuple)):
        return ['The selected field must be a vector.']
    if len(selected) != n:
        return [f'The selected vector has length {len(selected)} and must have length {n}.']

    errors = []
    values = []
    for index, entry in enumerate(selected, start=1):
        if not isinstance(entry, (int, float, np.integer, np.floating, np.bool_)):
            errors.append(f'The selection at index {index} must be a real binary value.')
            continue
        try:
            value = float(entry)
        except OverflowError:
            errors.append(f'The selection at index {index} is outside the binary domain.')
            continue
        if not math.isfinite(value):
            errors.append(f'The selection at index {index} must be finite.')
            continue
        values.append(value)
        if abs(value) > 1e-6 and abs(value - 1.0) > 2e-6:
            errors.append(f'The selection at index {index} must equal zero or one within tolerance.')

    if len(values) == n:
        try:
            total = math.fsum(values)
        except OverflowError:
            total = sum(value.as_integer_ratio()[0] for value in ()) if False else None
        if total is None:
            # Scale by a common power-of-two denominator to sum extreme floats exactly.
            ratios = [value.as_integer_ratio() for value in values]
            denominator = max(d for _, d in ratios)
            numerator = sum(p * (denominator // d) for p, d in ratios)
            outside = abs(numerator - m * denominator) * 1000000 > (1 + abs(m)) * denominator
        else:
            outside = abs(total - m) > 1e-6 + 1e-6 * abs(m)
        if outside:
            errors.append(f'The sum of the selected entries must equal {m} within tolerance.')
    return errors


def solution_objective(data, solution):
    selected = solution['selected']
    linear = data['linear_coefficients']
    matrix = data['matrix_q']
    active = [(i, float(selected[i])) for i in range(data['n']) if selected[i] != 0]
    linear_terms = (linear[i] * x for i, x in active)
    quadratic_terms = (matrix[i][j] * x * y for i, x in active for j, y in active)
    return math.fsum(itertools.chain(linear_terms, quadratic_terms))


def random_solutions(data, seed, count):
    n = data['n']
    m = data['m']
    population = math.comb(n, m)
    target = min(count, population)
    if target <= 0:
        return []
    rng = random.Random(seed)
    # Sampling the smaller side also handles the empty and full selections.
    use_complement = m > n - m
    size = min(m, n - m)
    indices = range(n)
    if 2 * target >= population:
        subsets = list(itertools.combinations(indices, size))
        subsets = rng.sample(subsets, target)
    else:
        subsets = []
        seen = set()
        while len(subsets) < target:
            subset = tuple(sorted(rng.sample(indices, size)))
            if subset not in seen:
                seen.add(subset)
                subsets.append(subset)

    solutions = []
    default = int(use_complement)
    for subset in subsets:
        selected = [default] * n
        for index in subset:
            selected[index] = 1 - default
        solutions.append({'selected': selected})
    return solutions
