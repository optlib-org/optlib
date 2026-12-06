import math
import random

import numpy as np


OBJECTIVE_SENSE = 'minimize'
ABS_TOL = 1e-6
REL_TOL = 1e-6


def _integer(value):
    return isinstance(value, (int, np.integer)) and not isinstance(value, (bool, np.bool_))


def _sequence(value):
    return isinstance(value, (list, tuple)) or (isinstance(value, np.ndarray) and value.ndim >= 1)


def _count(data, field):
    value = data.get(field)
    return int(value) if _integer(value) and value >= 0 else None


def _bit(value):
    if isinstance(value, (bool, np.bool_, int, np.integer)):
        return int(value) if value in (0, 1) else None
    if isinstance(value, (float, np.floating)) and math.isfinite(value):
        for bit in (0, 1):
            if abs(value - bit) <= ABS_TOL + REL_TOL * abs(bit):
                return bit
    return None


def _assignment(data, solution):
    n = _count(data, 'num_variables')
    if n is None:
        return [], ['A nonnegative integer num_variables is required to check assignment coverage.']
    values = solution.get('truth_assignment') if isinstance(solution, dict) else None
    if not _sequence(values) or (isinstance(values, np.ndarray) and values.ndim != 1):
        return [], ['The solution must supply one truth_assignment vector for the entire formula.']
    errors = []
    if len(values) != n:
        errors.append(f'The assignment has {len(values)} entries and must have exactly {n}.')
    bits = []
    for variable, value in enumerate(values, start=1):
        bit = _bit(value)
        if bit is None:
            errors.append(f'Truth assignment entry {variable} must be a finite binary value.')
        bits.append(bit)
    return bits, errors


def check_solution(data, solution):
    return _assignment(data, solution)[1]


def check_objects(data):
    errors = []
    n = _count(data, 'num_variables')
    m = _count(data, 'num_clauses')
    if n is None:
        errors.append('num_variables must be a nonnegative integer.')
    if m is None:
        errors.append('num_clauses must be a nonnegative integer.')
    rows = data.get('clauses')
    if not _sequence(rows):
        errors.append('The clauses field must supply the clause occurrence rows.')
        rows = []
    if m is not None and len(rows) != m:
        errors.append(f'The formula declares {m} clause occurrences and supplies {len(rows)} rows.')
    for occurrence, row in enumerate(rows, start=1):
        label = f'Clause {occurrence}'
        if not _sequence(row) or len(row) != 2:
            errors.append(f'{label} must contain exactly two literals.')
            continue
        if not all(_integer(s) and s != 0 for s in row):
            errors.append(f'{label} must identify both variables using nonzero signed integers.')
            continue
        first, second = (abs(int(s)) for s in row)
        if n is None or max(first, second) > n:
            errors.append(f'{label} must reference variables in the declared range from 1 through num_variables.')
        if first == second:
            errors.append(f'{label} uses variable {first} twice and must use two distinct variables.')
    return errors


def solution_objective(data, solution):
    bits, errors = _assignment(data, solution)
    errors.extend(check_objects(data))
    if errors:
        raise ValueError(' '.join(errors))
    unsatisfied = 0
    for row in data['clauses']:
        first, second = map(int, row)
        first_true = bits[abs(first) - 1] == int(first > 0)
        second_true = bits[abs(second) - 1] == int(second > 0)
        if not (first_true or second_true):
            unsatisfied += 1
    return float(unsatisfied)


def random_solutions(data, seed, count):
    n = _count(data, 'num_variables')
    if n is None:
        raise ValueError('num_variables must be a nonnegative integer.')
    rng = random.Random(seed)
    remaining = 1 << n
    replacements = {}
    solutions = []
    for _ in range(min(count, remaining)):
        # Draw without replacement by moving the last available mask to the selected slot.
        slot = rng.randrange(remaining)
        mask = replacements.get(slot, slot)
        remaining -= 1
        last_mask = replacements.pop(remaining, remaining)
        if slot != remaining:
            replacements[slot] = last_mask
        bits = [(mask >> index) & 1 for index in range(n)]
        solutions.append({'truth_assignment': bits})
    return solutions
