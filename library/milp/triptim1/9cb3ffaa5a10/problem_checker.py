import heapq
import random

OBJECTIVE_SENSE = 'minimize'


def _sequence(value):
    return isinstance(value, (list, tuple))


def _integer(value):
    return isinstance(value, int) and not isinstance(value, bool)


def check_objects(data):
    errors = []
    stations = data.get('stations')
    directions = data.get('directions')
    durations = data.get('running_times_minutes')
    valid_stations = _sequence(stations) and len(stations) == 2 and stations[0] != stations[1] and all(s is not None for s in stations)
    if not _sequence(directions):
        directions = ()
    for d in range(max(2, len(directions))):
        name = f'Service direction {d}'
        if d >= 2:
            errors.append(f'{name} is an extra direction on the two-direction line.')
        elif d >= len(directions):
            errors.append(f'{name} is missing its ordered pair of termini.')
        elif not valid_stations:
            errors.append(f'{name} needs two distinct station identifiers to verify its endpoints.')
        else:
            pair = directions[d]
            expected = (stations[d], stations[1 - d])
            if not _sequence(pair) or tuple(pair) != expected:
                errors.append(f'{name} must run from {expected[0]!r} to {expected[1]!r}.')
        if not _sequence(durations) or d >= len(durations) or not _integer(durations[d]) or durations[d] <= 0:
            errors.append(f'{name} requires one positive integer running time through readiness at its destination.')
    return errors


def _rows(solution, field, m, errors):
    matrix = solution.get(field) if isinstance(solution, dict) else None
    if not _sequence(matrix):
        errors.append(f'{field} must contain two rows, one per direction.')
        return ((), ())
    if len(matrix) != 2:
        errors.append(f'{field} has {len(matrix)} direction rows and requires two.')
    rows = []
    for d in range(2):
        if d >= len(matrix) or not _sequence(matrix[d]):
            errors.append(f'{field} is missing a row of {m} entries for direction {d}.')
            rows.append(())
        else:
            row = matrix[d]
            if len(row) != m:
                errors.append(f'{field} direction {d} has {len(row)} entries and requires {m}.')
            rows.append(row[:m])
    return rows


def check_solution(data, solution):
    errors = check_objects(data)
    if errors:
        return errors
    n = data['num_periods']
    period = data['period_minutes']
    f = data['trips_per_period']
    m = n * f
    lower = data['min_headway_minutes']
    upper = data['max_headway_minutes']
    directions = data['directions']
    durations = data['running_times_minutes']
    times = _rows(solution, 'departure_times', m, errors)
    assignments = _rows(solution, 'vehicle_assignment', m, errors)
    trips_by_vehicle = {}
    for d in range(2):
        row = times[d]
        counts = [0] * n
        for i, minute in enumerate(row):
            event = f'Direction {d} departure {i + 1}'
            if not _integer(minute):
                errors.append(f'{event} requires an integer departure minute.')
                continue
            p = minute // period
            if 0 <= p < n:
                counts[p] += 1
            else:
                errors.append(f'{event} at minute {minute} is outside the service periods.')
            if i and _integer(row[i - 1]):
                gap = minute - row[i - 1]
                if gap < 0:
                    errors.append(f'{event} precedes departure {i} in the same direction.')
                if not lower <= gap <= upper:
                    errors.append(f'{event} has a gap of {gap} minutes from departure {i}, outside [{lower}, {upper}].')
        for p, actual in enumerate(counts):
            if actual != f:
                errors.append(f'Direction {d} has {actual} departures in period {p} and requires {f}.')
        for i, label in enumerate(assignments[d]):
            if not _integer(label) or not 1 <= label <= 2 * m:
                errors.append(f'Direction {d} departure {i + 1} requires an integer vehicle label in [1, {2 * m}].')
            elif i < len(row) and _integer(row[i]):
                trips_by_vehicle.setdefault(label, []).append((row[i], d, i + 1))
    for label, trips in trips_by_vehicle.items():
        trips.sort()
        for previous, following in zip(trips, trips[1:]):
            start, d, i = previous
            minute, next_d, j = following
            transfer = f'Vehicle {label} from direction {d} departure {i} to direction {next_d} departure {j}'
            if directions[d][1] != directions[next_d][0]:
                errors.append(f'{transfer} departs from a different terminus than the one it reached.')
            ready = start + durations[d]
            if minute < ready:
                errors.append(f'{transfer} departs at minute {minute} before it is ready at minute {ready}.')
    return errors


def solution_objective(data, solution):
    return float(len({label for row in solution['vehicle_assignment'] for label in row}))


def _departure_windows(n, period, f, lower, upper):
    windows = [(p * period, (p + 1) * period - 1) for p in range(n) for _ in range(f)]
    # Keep exactly the minutes from which the remaining departures can be scheduled.
    for i in range(len(windows) - 2, -1, -1):
        lo, hi = windows[i]
        next_lo, next_hi = windows[i + 1]
        windows[i] = (max(lo, next_lo - upper), min(hi, next_hi - lower))
    return windows


def _sample_times(windows, lower, upper, rng):
    row = []
    for lo, hi in windows:
        if row:
            lo = max(lo, row[-1] + lower)
            hi = min(hi, row[-1] + upper)
        row.append(rng.randint(lo, hi))
    return row


def _assign_vehicles(times, durations, reuse_probability, rng):
    m = len(times[0])
    assignments = [[0] * m for _ in range(2)]
    unused = list(range(1, 2 * m + 1))
    rng.shuffle(unused)
    in_transit = [[], []]
    available = [[], []]
    events = sorted((minute, d, i) for d, row in enumerate(times) for i, minute in enumerate(row))
    for minute, d, i in events:
        arrivals = in_transit[d]
        pool = available[d]
        while arrivals and arrivals[0][0] <= minute:
            _, label = heapq.heappop(arrivals)
            pool.append(label)
        if pool and rng.random() < reuse_probability:
            k = rng.randrange(len(pool))
            pool[k], pool[-1] = pool[-1], pool[k]
            label = pool.pop()
        else:
            label = unused.pop()
        assignments[d][i] = label
        heapq.heappush(in_transit[1 - d], (minute + durations[d], label))
    return assignments


def random_solutions(data, seed, count):
    if count <= 0:
        return []
    object_errors = check_objects(data)
    if object_errors:
        raise ValueError(' '.join(object_errors))
    rng = random.Random(seed)
    lower = data['min_headway_minutes']
    upper = data['max_headway_minutes']
    windows = _departure_windows(data['num_periods'], data['period_minutes'], data['trips_per_period'], lower, upper)
    results = []
    seen = set()
    repeats = 0
    attempt = 0
    while len(results) < count and repeats < 64:
        times = [_sample_times(windows, lower, upper, rng) for _ in range(2)]
        if attempt == 0:
            reuse = 1.0
        elif attempt == 1:
            reuse = 0.0
        else:
            reuse = rng.random()
        attempt += 1
        labels = _assign_vehicles(times, data['running_times_minutes'], reuse, rng)
        key = tuple(tuple(row) for row in times + labels)
        if key in seen:
            repeats += 1
            continue
        candidate = {'departure_times': times, 'vehicle_assignment': labels}
        errors = check_solution(data, candidate)
        if errors:
            raise ValueError(' '.join(errors))
        seen.add(key)
        results.append(candidate)
        repeats = 0
    return results