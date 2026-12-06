import math
import random
from itertools import combinations


OBJECTIVE_SENSE = 'minimize'
ABS_TOL = 1e-6
REL_TOL = 1e-6


def _facility_count(data):
    n = data.get('num_facilities') if isinstance(data, dict) else None
    if isinstance(n, int) and not isinstance(n, bool) and n >= 1:
        return n
    return None


def _finite_number(value):
    return isinstance(value, int) or (isinstance(value, float) and math.isfinite(value))


def _close(value, target):
    return abs(value - target) <= ABS_TOL + REL_TOL * max(abs(value), abs(target))


def check_objects(data):
    n = _facility_count(data)
    if n is None:
        return ['num_facilities must give a positive integer facility count.']
    issues = []
    lengths = data.get('facility_lengths')
    if not isinstance(lengths, (list, tuple)):
        lengths = ()
    for i in range(n):
        if i >= len(lengths):
            issues.append(f'Facility {i + 1} is missing its length.')
            continue
        length = lengths[i]
        if (isinstance(length, bool) or not _finite_number(length) or length < 1
                or (isinstance(length, float) and not length.is_integer())):
            issues.append(f'Facility {i + 1} must have an integer length of at least 1.')
    for i in range(n, len(lengths)):
        issues.append(f'Length entry {i + 1} refers to a facility outside 1 through {n}.')

    traffic = data.get('traffic_intensities')
    if not isinstance(traffic, (list, tuple)):
        if n == 1:
            issues.append('traffic_intensities must be an empty sequence for one facility.')
        traffic = ()
    for index, (i, j) in enumerate(combinations(range(1, n + 1), 2)):
        if index >= len(traffic):
            issues.append(f'Pair ({i}, {j}) is missing its traffic intensity.')
            continue
        weight = traffic[index]
        if isinstance(weight, bool) or not _finite_number(weight):
            issues.append(f'Pair ({i}, {j}) requires a finite numeric traffic intensity.')
        elif weight < 0 and not _close(weight, 0):
            issues.append(f'Pair ({i}, {j}) has negative traffic intensity.')
    for index in range(n * (n - 1) // 2, len(traffic)):
        issues.append(f'Traffic entry {index + 1} has no corresponding unordered facility pair.')
    return issues


def _check_order(n, solution):
    values = solution.get('precedes') if isinstance(solution, dict) else None
    if not isinstance(values, (list, tuple)):
        return ['precedes must be a sequence of pairwise ordering decisions.'], None
    issues = []
    pair_count = n * (n - 1) // 2
    if len(values) != pair_count:
        issues.append(f'precedes has {len(values)} entries and must have {pair_count}.')

    raw = {}
    ranks = [0] * n
    binary_complete = len(values) == pair_count
    for index, (i, j) in enumerate(combinations(range(n), 2)):
        if index >= len(values):
            break
        value = values[index]
        if _finite_number(value):
            raw[i, j] = value
            if _close(value, 0):
                ranks[i] += 1
                continue
            if _close(value, 1):
                ranks[j] += 1
                continue
        issues.append(f'Ordering decision for ({i + 1}, {j + 1}) must be binary.')
        binary_complete = False

    for i, j, k in combinations(range(n), 3):
        if (i, j) not in raw or (j, k) not in raw or (i, k) not in raw:
            continue
        row = raw[i, j] + raw[j, k] - raw[i, k]
        if row < 0 and not _close(row, 0):
            issues.append(f'Transitivity lower bound violated for ({i + 1}, {j + 1}, {k + 1}).')
        elif row > 1 and not _close(row, 1):
            issues.append(f'Transitivity upper bound violated for ({i + 1}, {j + 1}, {k + 1}).')

    # A facility's zero-based position equals its number of predecessors.
    if binary_complete and len(set(ranks)) != n:
        issues.append('The ordering decisions do not place exactly one facility in each row position.')
    return issues, ranks


def check_solution(data, solution):
    n = _facility_count(data)
    if n is None:
        return ['num_facilities must give a positive integer facility count.']
    issues, _ = _check_order(n, solution)
    return issues


def solution_objective(data, solution):
    issues = check_objects(data)
    if issues:
        raise ValueError(issues[0])
    n = data['num_facilities']
    issues, ranks = _check_order(n, solution)
    if issues:
        raise ValueError(issues[0])

    order = [0] * n
    for facility, position in enumerate(ranks):
        order[position] = facility
    twice_center = [0] * n
    left = 0
    for facility in order:
        length = int(data['facility_lengths'][facility])
        twice_center[facility] = 2 * left + length
        left += length

    traffic = data['traffic_intensities']
    pairs = combinations(range(n), 2)
    return math.fsum(max(0, weight) * (abs(twice_center[i] - twice_center[j]) / 2)
                     for (i, j), weight in zip(pairs, traffic))


def random_solutions(data, seed, count):
    if count <= 0:
        return []
    issues = check_objects(data)
    if issues:
        raise ValueError(issues[0])
    n = data['num_facilities']
    target = min(count, math.factorial(n))
    rng = random.Random(seed)
    order = list(range(n))
    seen = set()
    solutions = []
    while len(solutions) < target:
        rng.shuffle(order)
        key = tuple(order)
        if key in seen:
            continue
        seen.add(key)
        position = [0] * n
        for rank, facility in enumerate(order):
            position[facility] = rank
        decisions = [int(position[i] < position[j]) for i, j in combinations(range(n), 2)]
        solutions.append({'precedes': decisions})
    return solutions
