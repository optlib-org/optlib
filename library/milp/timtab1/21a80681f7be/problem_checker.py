import math
import random
from collections import defaultdict

OBJECTIVE_SENSE = 'minimize'


def _number(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)


def _index(i, records):
    return type(i) is int and 0 <= i < len(records)


def _sequence(x):
    return isinstance(x, (list, tuple))


def _tol(period):
    return min(1e-8, period * 1e-8)


def _phase(time, period):
    phase = time % period
    return 0.0 if phase == period else phase


def _elapsed(start, end, lower, upper, period):
    residue = (end - start - lower) % period
    if residue > upper - lower and period - residue <= _tol(period):
        residue = 0.0
    return lower + residue


def _route(line):
    if isinstance(line, dict) and _sequence(line.get('stations')):
        return line['stations']
    return ()


def _event_ok(event, lines, stations):
    if not isinstance(event, dict) or not _index(event.get('line'), lines):
        return False
    route = _route(lines[event['line']])
    pos = event.get('stop')
    station = event.get('station')
    return (_index(pos, route) and _index(station, stations)
            and _index(route[pos], stations) and station == route[pos]
            and event.get('kind') in ('arrival', 'departure'))


def _turnover_ok(activity, events, lines, stations):
    if not isinstance(activity, dict) or activity.get('kind') != 'turnover':
        return False
    if not all(_index(activity.get(key), events) for key in ('tail', 'head')):
        return False
    arrival, departure = events[activity['tail']], events[activity['head']]
    if not all(_event_ok(e, lines, stations) for e in (arrival, departure)):
        return False
    incoming = lines[arrival['line']]
    outgoing = lines[departure['line']]
    compatible = (arrival['line'] == departure['line'] or
                  (incoming.get('train_type') is not None and
                   incoming['train_type'] == outgoing.get('train_type')))
    return (arrival['kind'] == 'arrival' and arrival['stop'] == len(_route(incoming)) - 1
            and departure['kind'] == 'departure' and departure['stop'] == 0
            and arrival['station'] == departure['station'] and compatible)


def check_objects(data):
    errors = []
    stations = data.get('stations', [])
    lines = data.get('lines', [])
    events = data.get('events', [])
    activities = data.get('activities', [])
    lower, upper = data.get('lower_bounds', []), data.get('upper_bounds', [])
    period = data.get('period')
    for i, line in enumerate(lines):
        route = _route(line)
        if not route or not all(_index(s, stations) for s in route):
            errors.append(f'Line {i} has no identifiable ordered route through the stations.')
        if (not _number(period) or period <= 0 or not isinstance(line, dict)
                or not _number(line.get('period', period)) or line.get('period', period) != period):
            errors.append(f'Line {i} has no valid common operating period.')
    for i, event in enumerate(events):
        if not _event_ok(event, lines, stations):
            errors.append(f'Event {i} must identify an arrival or departure at a station and stop of its line.')
    turnovers = set()
    for a, arc in enumerate(activities):
        endpoints = isinstance(arc, dict) and all(_index(arc.get(k), events) for k in ('tail', 'head'))
        bounds = (_index(a, lower) and _index(a, upper) and _number(lower[a])
                  and _number(upper[a]) and lower[a] <= upper[a])
        if not endpoints or not bounds:
            errors.append(f'Activity {a} requires an ordered pair of existing events and an inclusive lower and upper bound.')
        if isinstance(arc, dict) and arc.get('kind') == 'turnover':
            turnovers.add(a)
    for pos, a in enumerate(data.get('turnover_activities', [])):
        if _index(a, activities):
            turnovers.add(a)
        else:
            errors.append(f'Turnover entry {pos} refers to an unknown activity {a!r}.')
    for a in sorted(turnovers):
        if not _turnover_ok(activities[a], events, lines, stations):
            errors.append(f'Turnover {a} must connect a final arrival to a compatible starting departure at the same station.')
    return errors


def _values(solution, key, size, errors):
    supplied = solution.get(key) if isinstance(solution, dict) else None
    if not _sequence(supplied):
        errors.append(f'{key} must be an array with {size} entries.')
        return [None] * size
    if len(supplied) != size:
        errors.append(f'{key} has {len(supplied)} entries and requires {size}.')
    values = [None] * size
    for i in range(min(size, len(supplied))):
        if _number(supplied[i]):
            values[i] = supplied[i]
        else:
            errors.append(f'{key}[{i}] must be a finite real number.')
    return values


def _physical_checks(data, times, runs, errors):
    period = data['period']
    tol = _tol(period)
    events, lines, tracks = data['events'], data['lines'], data['tracks']
    event_at = {(e['line'], e['stop'], e['kind']): i for i, e in enumerate(events)}
    passages = defaultdict(list)
    checked_sync = set()
    for i, line in enumerate(lines):
        route = line['stations']
        partner = line['sync_partner']
        if partner != -1:
            station = line['sync_station']
            key = (min(i, partner), max(i, partner), station)
            if key not in checked_sync:
                checked_sync.add(key)
                if not _index(partner, lines):
                    errors.append(f'Line {i} has an unknown synchronization partner.')
                else:
                    stops = [route.index(station), lines[partner]['stations'].index(station)]
                    left = times[event_at[i, stops[0], 'departure']]
                    right = times[event_at[partner, stops[1], 'departure']]
                    if left is not None and right is not None:
                        if abs((right - left) % period - period / 2) > tol:
                            errors.append(f'Lines {i} and {partner} must depart half a period apart at station {station}.')
        previous = None
        for pos, track in enumerate(line['tracks']):
            start, end = route[pos], route[pos + 1]
            dep = event_at[i, pos, 'departure']
            arr = event_at[i, pos + 1, 'arrival']
            direction = (start, end)
            passages[track].append((i, direction, previous, dep, arr))
            previous = (track, direction)
    for track, visits in passages.items():
        infrastructure = tracks[track]
        for j, (line, direction, previous, dep, arr) in enumerate(visits):
            for other, other_direction, prior, dep2, arr2 in visits[:j]:
                if times[dep] is None or times[dep2] is None:
                    continue
                gap = (times[dep2] - times[dep]) % period
                if direction == other_direction:
                    if previous is not None and previous == prior:
                        continue
                    distance = infrastructure['headway']
                    if min(gap, period - gap) < distance - tol:
                        errors.append(f'Lines {line} and {other} violate the entry headway on shared track {track}.')
                elif infrastructure['status'] == 'single' and direction == other_direction[::-1]:
                    if times[arr] is None or times[arr2] is None:
                        continue
                    length = runs.get((dep, arr), infrastructure['minutes'])
                    length2 = runs.get((dep2, arr2), infrastructure['minutes'])
                    if min(length, length2) > 0 and (length > gap + tol or length2 > period - gap + tol):
                        errors.append(f'Opposing movements of lines {line} and {other} overlap on single track {track}.')


def check_solution(data, solution):
    errors = []
    period = data.get('period')
    if not _number(period) or period <= 0:
        return ['Scheduling requires a positive finite common period.']
    tol = _tol(period)
    times = _values(solution, 'event_times', len(data['events']), errors)
    durations = _values(solution, 'activity_durations', len(data['activities']), errors)
    for i, phase in enumerate(times):
        if phase is not None and not 0 <= phase < period:
            errors.append(f'Event {i} is outside the basic interval [0, {period}).')
    runs = {}
    for a, arc in enumerate(data['activities']):
        i, j = arc['tail'], arc['head']
        if not _index(i, times) or not _index(j, times):
            errors.append(f'Activity {a} cannot be scheduled because an endpoint is unknown.')
            continue
        lo, hi = data['lower_bounds'][a], data['upper_bounds'][a]
        value = durations[a]
        outside = value is not None and (value < lo - tol or value > hi + tol)
        if times[i] is not None and times[j] is not None:
            expected = _elapsed(times[i], times[j], lo, hi, period)
            outside = outside or expected < lo - tol or expected > hi + tol
            if value is not None and abs(expected - value) > tol:
                errors.append(f'Activity {a} duration disagrees with its periodic endpoint times.')
            if arc['kind'] == 'run':
                runs[i, j] = expected
        if outside:
            errors.append(f'Activity {a} of kind {arc["kind"]} violates its interval [{lo}, {hi}].')
    try:
        _physical_checks(data, times, runs, errors)
    except (IndexError, KeyError, TypeError, ValueError) as exc:
        errors.append(f'The physical operating restrictions cannot be checked from the line and track records ({exc}).')
    return errors


def _durations(data, times):
    return [_elapsed(times[arc['tail']], times[arc['head']], data['lower_bounds'][a],
                     data['upper_bounds'][a], data['period'])
            for a, arc in enumerate(data['activities'])]


def solution_objective(data, solution):
    durations = _durations(data, solution['event_times'])
    return math.fsum(data['cost_coefficients'][a] * value for a, value in enumerate(durations))


def _candidate(data, times):
    return {'event_times': times, 'activity_durations': _durations(data, times)}


def _forest(data):
    n = len(data['events'])
    parent = list(range(n))
    adjacency = [[] for _ in range(n)]
    fixed = [[] for _ in range(n)]
    lo, hi = data['lower_bounds'], data['upper_bounds']

    def root(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    for a in sorted(range(len(data['activities'])), key=lambda k: hi[k] - lo[k]):
        arc = data['activities'][a]
        i, j = arc['tail'], arc['head']
        ri, rj = root(i), root(j)
        if ri != rj:
            parent[ri] = rj
            adjacency[i].append((j, a, 1))
            adjacency[j].append((i, a, -1))
            if lo[a] == hi[a]:
                fixed[i].append(j)
                fixed[j].append(i)
    groups, seen = [], set()
    for i in range(n):
        if i in seen:
            continue
        group, stack = {i}, [i]
        seen.add(i)
        while stack:
            for j in fixed[stack.pop()]:
                if j not in seen:
                    seen.add(j)
                    group.add(j)
                    stack.append(j)
        groups.append(group)
    return adjacency, groups


def _tree_start(data, adjacency, rng, attempt):
    period = data['period']
    times = [None] * len(adjacency)
    for i in range(len(times)):
        if times[i] is not None:
            continue
        times[i] = 0.0 if attempt == 0 else rng.random() * period
        stack = [i]
        while stack:
            v = stack.pop()
            for w, a, sign in adjacency[v]:
                if times[w] is None:
                    lo, hi = data['lower_bounds'][a], data['upper_bounds'][a]
                    duration = lo if attempt == 0 else rng.uniform(lo, hi)
                    times[w] = _phase(times[v] + sign * duration, period)
                    stack.append(w)
    return _candidate(data, times)


def _move(data, current, group, rng):
    period = data['period']
    low, high = -period, period
    for a, arc in enumerate(data['activities']):
        sign = int(arc['head'] in group) - int(arc['tail'] in group)
        if sign:
            value = current['activity_durations'][a]
            left = sign * (data['lower_bounds'][a] - value)
            right = sign * (data['upper_bounds'][a] - value)
            low, high = max(low, min(left, right)), min(high, max(left, right))
    if rng.random() < 0.2:
        step = rng.uniform(-period / 2, period / 2)
    elif low < high:
        step = rng.uniform(low, high)
    else:
        return current
    times = [_phase(t + step, period) if i in group else t for i, t in enumerate(current['event_times'])]
    proposal = _candidate(data, times)
    return current if check_solution(data, proposal) else proposal


def random_solutions(data, seed, count):
    if count <= 0:
        return []
    rng = random.Random(seed)
    adjacency, groups = _forest(data)
    reference = [e.get('reference_phase') for e in data['events']]
    current = None
    if all(_number(t) for t in reference):
        candidate = _candidate(data, reference)
        if not check_solution(data, candidate):
            current = candidate
    if current is None:
        for attempt in range(128):
            candidate = _tree_start(data, adjacency, rng, attempt)
            if not check_solution(data, candidate):
                current = candidate
                break
    if current is None:
        return []
    if not groups:
        return [current]
    results, seen = [], set()
    for _ in range(4 * count + 4):
        if len(groups) > 1:
            for _ in range(3):
                current = _move(data, current, rng.choice(groups), rng)
        shift = rng.random() * data['period']
        times = [_phase(t + shift, data['period']) for t in current['event_times']]
        candidate = _candidate(data, times)
        if check_solution(data, candidate):
            candidate = current
        key = tuple(candidate['event_times'])
        if key not in seen:
            seen.add(key)
            results.append(candidate)
            if len(results) == count:
                break
    return results
