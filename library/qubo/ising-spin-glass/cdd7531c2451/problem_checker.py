import math
import random

import numpy as np


OBJECTIVE_SENSE = 'maximize'
ABS_TOL = 1e-6
REL_TOL = 1e-6


def _integer(value):
    return isinstance(value, (int, np.integer)) and not isinstance(value, (bool, np.bool_))


def _vector(value):
    return isinstance(value, (list, tuple)) or (isinstance(value, np.ndarray) and value.ndim == 1)


def _bit(value):
    if not isinstance(value, (int, float, np.integer, np.floating, np.bool_)):
        return None
    if not -1 <= value <= 2:
        return None
    value = float(value)
    target = int(value >= 0.5)
    tolerance = ABS_TOL + REL_TOL * max(abs(value), target)
    return target if abs(value - target) <= tolerance else None


def check_solution(data, solution):
    n = data.get('num_sites')
    if not _integer(n) or n < 0:
        return ['A nonnegative integer num_sites is required to check spin coverage.']
    x = solution.get('x') if isinstance(solution, dict) else None
    if not _vector(x):
        return ['The solution must provide a one-dimensional spin vector x.']
    errors = []
    if len(x) != n:
        errors.append(f'x contains {len(x)} entries for {n} sites. Each site requires exactly one spin.')
    for site, value in enumerate(x[:int(n)], start=1):
        if _bit(value) is None:
            errors.append(f'The spin at site {site} must be 0 or 1 within tolerance.')
    return errors


def solution_objective(data, solution):
    errors = check_solution(data, solution)
    if errors:
        raise ValueError(' '.join(errors))
    spins = [_bit(value) for value in solution['x']]
    cut_weight = sum(int(weight) for i, j, weight in data['couplings']
                     if spins[int(i) - 1] != spins[int(j) - 1])
    return float(cut_weight)


def random_solutions(data, seed, count):
    n = int(data['num_sites'])
    rng = random.Random(seed)
    remaining = 1 << n
    solutions = []
    # Sample bit masks without replacement using a partially shuffled virtual array.
    moved = {}
    for _ in range(min(count, remaining)):
        position = rng.randrange(remaining)
        mask = moved.get(position, position)
        remaining -= 1
        last_mask = moved.pop(remaining, remaining)
        if position != remaining:
            moved[position] = last_mask
        solutions.append({'x': [(mask >> k) & 1 for k in range(n)]})
    return solutions


def check_objects(data):
    errors = []
    n = data.get('num_sites')
    valid_count = _integer(n) and n >= 0
    if not valid_count:
        errors.append('The spin site collection requires a nonnegative integer num_sites.')
    site_ids = set()
    sites = data.get('sites')
    if not _vector(sites):
        errors.append('The spin site collection must provide a vector of identifiers.')
    else:
        if valid_count and len(sites) != n:
            errors.append(f'The spin site collection contains {len(sites)} entries for {n} sites.')
        for position, site in enumerate(sites, start=1):
            if not valid_count or not _integer(site) or not 1 <= site <= n:
                errors.append(f'Spin site at position {position} requires an integer identifier from 1 through num_sites.')
                continue
            site_ids.add(int(site))
            if site != position:
                errors.append(f'Spin site {site} at position {position} must occupy position {site} in cyclic order.')

    records = data.get('couplings')
    if not isinstance(records, (list, tuple, np.ndarray)) or (isinstance(records, np.ndarray) and records.ndim == 0):
        errors.append('The pair interaction collection must provide coupling records.')
        return errors
    seen = set()
    for position, record in enumerate(records, start=1):
        label = f'Pair interaction at position {position}'
        if not _vector(record) or len(record) != 3:
            errors.append(f'{label} requires two site endpoints and one signed integer weight.')
            continue
        i, j, weight = record
        problems = []
        if not (_integer(i) and _integer(j) and i in site_ids and j in site_ids):
            problems.append('both endpoints must identify existing spin sites')
        else:
            if i >= j:
                problems.append('the endpoints must satisfy i < j')
            pair = (min(i, j), max(i, j))
            if pair in seen:
                problems.append('each unordered pair may occur only once')
            seen.add(pair)
        if not _integer(weight):
            problems.append('the coupling weight must be a signed integer')
        if problems:
            errors.append(label + ' violates the following conditions: ' + ', '.join(problems) + '.')
    return errors
