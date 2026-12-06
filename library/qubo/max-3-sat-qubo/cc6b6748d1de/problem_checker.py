import itertools
import math
import random

import numpy as np


OBJECTIVE_SENSE = 'minimize'


def _is_vector(value):
    return isinstance(value, (list, tuple)) or (isinstance(value, np.ndarray) and value.ndim == 1)


def _is_integer(value):
    return isinstance(value, (int, np.integer)) and not isinstance(value, (bool, np.bool_))


def _is_bit(value):
    if not isinstance(value, (int, float, np.integer, np.floating, np.bool_)):
        return False
    if not -1 < value < 2:
        return False
    x = float(value)
    target = 0.0 if x < 0.5 else 1.0
    return math.isfinite(x) and abs(x - target) <= 1e-6 + 1e-6 * abs(target)


def check_solution(data, solution):
    errors = []
    fields = (('literal_selected', 2 * int(data['num_variables'])), ('clause_auxiliary', int(data['num_clauses'])))
    for name, size in fields:
        values = solution.get(name) if isinstance(solution, dict) else None
        if not _is_vector(values):
            errors.append(f'{name} must be a binary vector of length {size}.')
            continue
        if len(values) != size:
            errors.append(f'{name} has length {len(values)}, expected {size}.')
        for i, value in enumerate(values):
            if not _is_bit(value):
                errors.append(f'{name}[{i}] must be binary.')
    return errors


def solution_objective(data, solution):
    n = int(data['num_variables'])
    m = int(data['num_clauses'])
    x = [float(value) for value in solution['literal_selected']]
    aux = solution['clause_auxiliary']
    energy = (m + 1) * sum(x[2 * j] * x[2 * j + 1] for j in range(n))
    for k in range(m):
        # Each occurrence count in Algorithm 1 counts membership once per clause.
        literals = sorted(set(int(i) for i in data['clauses'][k]))
        selected = sum(x[i] for i in literals)
        energy += -selected + (2 - selected) * float(aux[k])
        for i, j in itertools.combinations(literals, 2):
            if i // 2 != j // 2:
                energy += x[i] * x[j]
    return float(energy)


def random_solutions(data, seed, count):
    rng = random.Random(seed)
    literal_count = 2 * int(data['num_variables'])
    width = literal_count + int(data['num_clauses'])
    population = 1 << width
    size = min(max(0, count), population)
    # Sample distinct bit strings without materializing the full population.
    seen = set()
    codes = []
    for upper in range(population - size, population):
        code = rng.randrange(upper + 1)
        if code in seen:
            code = upper
        seen.add(code)
        codes.append(code)
    rng.shuffle(codes)
    solutions = []
    for code in codes:
        bits = [(code >> i) & 1 for i in range(width)]
        solutions.append({'literal_selected': bits[:literal_count], 'clause_auxiliary': bits[literal_count:]})
    return solutions


def check_objects(data):
    errors = []
    n = data.get('num_variables')
    m = data.get('num_clauses')
    valid_n = _is_integer(n) and n >= 0
    valid_m = _is_integer(m) and m >= 0
    if not valid_n:
        errors.append('num_variables must specify a nonnegative integer variable count.')
    if not valid_m:
        errors.append('num_clauses must specify a nonnegative integer clause count.')
    rows = data.get('clauses')
    if not isinstance(rows, (list, tuple, np.ndarray)) or (isinstance(rows, np.ndarray) and rows.ndim == 0):
        rows = []
        errors.append('The clauses array is missing or malformed.')
    if valid_m:
        for k in range(len(rows), int(m)):
            errors.append(f'Clause {k} is missing its three literals.')
    for k, row in enumerate(rows):
        problems = []
        if valid_m and k >= m:
            problems.append('its index exceeds the declared clause range')
        if not _is_vector(row):
            problems.append('its three literal IDs must be supplied in a vector')
        else:
            if len(row) != 3:
                problems.append(f'it contains {len(row)} literal positions and requires exactly three')
            if not valid_n:
                problems.append('its literal IDs cannot be checked without the variable count')
            else:
                limit = 2 * int(n)
                for p, literal in enumerate(row):
                    if not _is_integer(literal) or not 0 <= int(literal) < limit:
                        problems.append(f'position {p} must identify a literal in the range [0, {limit})')
        if problems:
            errors.append(f'Clause {k} is invalid because ' + ' and '.join(problems) + '.')
    return errors
