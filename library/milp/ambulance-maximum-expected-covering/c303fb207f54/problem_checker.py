import math
import random

OBJECTIVE_SENSE = 'maximize'
ABS_TOL = 1e-6
REL_TOL = 1e-6


def _finite(value):
    return isinstance(value, (int, float)) and math.isfinite(value)


def _close(a, b):
    return abs(a - b) <= ABS_TOL + REL_TOL * max(abs(a), abs(b))


def _exceeds(a, b):
    return a > b and not _close(a, b)


def _sequence(value):
    return isinstance(value, (list, tuple))


def _entry(values, index):
    if _sequence(values) and index < len(values):
        return values[index]
    return None


def _reaches(data, i, j):
    travel = _entry(_entry(data.get('travel_times'), j), i)
    delay = data.get('pretravel_delay')
    standard = data.get('coverage_time_standard')
    if not (_finite(travel) and _finite(delay) and _finite(standard)):
        return None
    return travel + delay <= standard


def check_objects(data):
    errors = []
    pairs = data.get('coverage_pairs')
    if not _sequence(pairs):
        errors.append('coverage_pairs must list the qualifying demand-node and station pairs.')
        pairs = ()
    m = data.get('num_demand_nodes')
    n = data.get('num_candidate_stations')
    if type(m) is not int or m < 0 or type(n) is not int or n < 0:
        errors.append('Valid node and station counts are required to determine coverage-pair membership.')
        for pos, pair in enumerate(pairs, 1):
            errors.append(f'Coverage pair {pair!r} at entry {pos} has unverifiable endpoints.')
        return errors

    listed = set()
    for pos, pair in enumerate(pairs, 1):
        if not _sequence(pair) or len(pair) != 2:
            errors.append(f'Coverage pair at entry {pos} must contain a node ID and a station ID.')
            continue
        i, j = pair
        if type(i) is not int or type(j) is not int or not (1 <= i <= m and 1 <= j <= n):
            errors.append(f'Coverage pair {pair!r} at entry {pos} has an invalid node or station ID.')
            continue
        if (i, j) in listed:
            errors.append(f'Coverage pair ({i}, {j}) is repeated at entry {pos}.')
        listed.add((i, j))

    for i in range(m):
        for j in range(n):
            pair = (i + 1, j + 1)
            reaches = _reaches(data, i, j)
            if reaches is None:
                errors.append(f'Coverage pair {pair} cannot be checked without finite travel time, pretravel delay and response standard.')
            elif reaches and pair not in listed:
                errors.append(f'Coverage pair {pair} meets the response standard and is missing.')
            elif not reaches and pair in listed:
                errors.append(f'Coverage pair {pair} exceeds the response standard and is listed.')
    return errors


def check_solution(data, solution):
    if not isinstance(solution, dict):
        return ['The solution must supply units_at_station and coverage_level.']
    m = data['num_demand_nodes']
    n = data['num_candidate_stations']
    r = data['fleet_limit']
    errors = []
    units = solution.get('units_at_station')
    levels = solution.get('coverage_level')
    if not _sequence(units) or len(units) != n:
        errors.append(f'units_at_station must contain exactly {n} station counts.')
    if not _sequence(levels) or len(levels) != m:
        errors.append(f'coverage_level must contain exactly {m} demand-node rows.')

    counts = [_entry(units, j) for j in range(n)]
    for j, value in enumerate(counts):
        station = j + 1
        if not _finite(value):
            errors.append(f'Station {station} requires a finite deployment count.')
            continue
        if not _close(value, round(value)):
            errors.append(f'Station {station} has a noninteger deployment count.')
        if _exceeds(0, value):
            errors.append(f'Station {station} has a negative deployment count.')
        if _exceeds(value, data['station_capacities'][j]):
            errors.append(f'Station {station} exceeds its capacity.')
    if all(_finite(value) for value in counts) and _exceeds(math.fsum(counts), r):
        errors.append(f'Total deployment exceeds the fleet limit of {r}.')

    for i in range(m):
        row = _entry(levels, i)
        if not _sequence(row) or len(row) != r:
            errors.append(f'Demand node {i + 1} requires exactly {r} coverage levels.')
        if not _sequence(row):
            continue
        credits = row[:r]
        for k, value in enumerate(credits, 1):
            if not _finite(value) or not (_close(value, 0) or _close(value, 1)):
                errors.append(f'Demand node {i + 1}, level {k} requires a binary credit.')
        if len(credits) != r or not all(_finite(value) for value in credits):
            continue
        reachable_counts = []
        complete = True
        for j, value in enumerate(counts):
            reaches = _reaches(data, i, j)
            if reaches is None:
                errors.append(f'Reachability from station {j + 1} to demand node {i + 1} lacks finite timing data.')
                complete = False
            elif reaches:
                if _finite(value):
                    reachable_counts.append(value)
                else:
                    complete = False
        if complete and _exceeds(math.fsum(credits), math.fsum(reachable_counts)):
            errors.append(f'Demand node {i + 1} claims more coverage levels than reachable ambulances.')
    return errors


def solution_objective(data, solution):
    p = data['busy_fraction']
    weights = [(1.0 - p) * p ** k for k in range(data['fleet_limit'])]
    levels = solution['coverage_level']
    return math.fsum(
        data['demand_rates'][i] * math.fsum(weight * levels[i][k] for k, weight in enumerate(weights))
        for i in range(data['num_demand_nodes'])
    )


def random_solutions(data, seed, count):
    if count <= 0:
        return []
    rng = random.Random(seed)
    n = data['num_candidate_stations']
    m = data['num_demand_nodes']
    r = data['fleet_limit']
    caps = data['station_capacities']
    maximum = min(r, sum(caps[j] for j in range(n)))
    if maximum == 0:
        return [{'units_at_station': [0] * n, 'coverage_level': [[0] * r for _ in range(m)]}]
    neighbors = [[j for j in range(n) if _reaches(data, i, j)] for i in range(m)]
    results = []
    seen = set()
    repeats = 0
    while len(results) < count and repeats < 64:
        target = rng.randint(0, maximum)
        units = [0] * n
        available = [j for j in range(n) if caps[j] > 0]
        for _ in range(target):
            pos = rng.randrange(len(available))
            j = available[pos]
            units[j] += 1
            if units[j] == caps[j]:
                available[pos] = available[-1]
                available.pop()

        full_credit = rng.randrange(2) == 0
        levels = []
        for stations in neighbors:
            limit = sum(units[j] for j in stations)
            if full_credit:
                row = [1] * limit + [0] * (r - limit)
            else:
                row = [0] * r
                for k in rng.sample(range(r), rng.randint(0, limit)):
                    row[k] = 1
            levels.append(row)
        key = (tuple(units), tuple(bytes(row) for row in levels))
        if key in seen:
            repeats += 1
            continue
        seen.add(key)
        results.append({'units_at_station': units, 'coverage_level': levels})
        repeats = 0
    return results
