import math
import random


OBJECTIVE_SENSE = 'minimize'


def _sequence(value):
    return isinstance(value, (list, tuple))


def _number(value):
    return type(value) is int or (type(value) is float and math.isfinite(value))


def _references(value, size):
    if not _sequence(value):
        return []
    return [i if type(i) is int and 0 <= i < size else None for i in value]


def _within(value, limit):
    return value is not None and _number(limit) and value <= limit


def _elapsed(start, end):
    if _number(start) and _number(end):
        return end - start
    return None


def _connects(left, right, minimum):
    gap = _elapsed(left.get('arrival_minute'), right.get('departure_minute'))
    station = left.get('arrival_airport')
    return (station is not None and station == right.get('departure_airport')
            and gap is not None and _number(minimum) and gap >= max(0, minimum))


def _inspect(data):
    issues = []

    def records(field):
        value = data.get(field)
        if _sequence(value):
            return value
        issues.append(f'The {field} field must be an indexed sequence.')
        return []

    airports = records('airports')
    bases = records('crew_bases')
    flights = []
    flight_ok = []
    for f, record in enumerate(records('flights')):
        leg = record if isinstance(record, dict) else {}
        flights.append(leg)
        before = len(issues)
        for field in ('departure_airport', 'arrival_airport'):
            station = leg.get(field)
            if station is None or station not in airports:
                issues.append(f'Flight {f} lacks a recognized {field}.')
        duration = _elapsed(leg.get('departure_minute'), leg.get('arrival_minute'))
        if duration is None or duration <= 0:
            issues.append(f'Flight {f} needs scheduled times with arrival after departure.')
        flight_ok.append(len(issues) == before)

    duties = []
    duty_ok = []
    starts = []
    ends = []
    for d, record in enumerate(records('duties')):
        ids = _references(record, len(flights))
        duties.append(ids)
        legs = [flights[f] if f is not None else {} for f in ids]
        first = legs[0] if legs else {}
        last = legs[-1] if legs else {}
        starts.append(first)
        ends.append(last)
        before = len(issues)
        if not ids or any(f is None or not flight_ok[f] for f in ids):
            issues.append(f'Duty {d} must consist of an ordered, nonempty sequence of valid scheduled legs.')
        if any(not _connects(a, b, data.get('min_connection_minutes')) for a, b in zip(legs, legs[1:])):
            issues.append(f'Duty {d} violates station continuity or minimum connection time between consecutive legs.')
        for limit, label in [('max_landings_per_duty', 'landings'), ('max_flights_per_duty', 'flight legs')]:
            if not _within(len(ids), data.get(limit)):
                issues.append(f'Duty {d} fails the maximum number of {label} per duty.')
        durations = [_elapsed(leg.get('departure_minute'), leg.get('arrival_minute')) for leg in legs]
        flying = sum(durations) if all(t is not None for t in durations) else None
        if not _within(flying, data.get('max_flying_minutes_per_duty')):
            issues.append(f'Duty {d} fails the maximum total flying time condition.')
        span = _elapsed(first.get('departure_minute'), last.get('arrival_minute'))
        if not _within(span, data.get('max_duty_span_minutes')):
            issues.append(f'Duty {d} fails the maximum elapsed duty span condition.')
        duty_ok.append(len(issues) == before)

    columns = []
    pairing_ok = []
    for p, record in enumerate(records('pairings')):
        ids = _references(record, len(duties))
        members = {f for d in ids if d is not None for f in duties[d] if f is not None}
        columns.append(members)
        first = starts[ids[0]] if ids and ids[0] is not None else {}
        last = ends[ids[-1]] if ids and ids[-1] is not None else {}
        before = len(issues)
        base = first.get('departure_airport')
        if base is None or base not in bases or base != last.get('arrival_airport'):
            issues.append(f'Pairing {p} must depart from and return to the same crew base.')
        if any(a is None or b is None or not _connects(ends[a], starts[b], data.get('min_rest_minutes'))
               for a, b in zip(ids, ids[1:])):
            issues.append(f'Pairing {p} violates station continuity or minimum layover rest at a duty boundary.')
        if not _within(len(ids), data.get('max_duties_per_pairing')):
            issues.append(f'Pairing {p} fails the maximum number of duties condition.')
        departure = first.get('departure_minute')
        arrival = last.get('arrival_minute')
        days = None
        if _number(departure) and _number(arrival):
            days = arrival // 1440 - departure // 1440 + 1
        if not _within(days, data.get('max_days_per_pairing')):
            issues.append(f'Pairing {p} fails the inclusive calendar-day limit.')
        if not ids or any(d is None or not duty_ok[d] for d in ids):
            issues.append(f'Pairing {p} must consist of valid duties satisfying the applicable leg and duty rules.')
        pairing_ok.append(len(issues) == before)
    return issues, len(flights), columns, pairing_ok


def check_objects(data):
    return _inspect(data)[0]


def _binary(value):
    return (type(value) is bool or _number(value)) and value in (0, 1)


def check_solution(data, solution):
    _, flight_count, columns, valid = _inspect(data)
    values = solution.get('pairing_selected') if isinstance(solution, dict) else None
    if not _sequence(values):
        return ['pairing_selected must be a vector in candidate pairing order.']
    issues = []
    if len(values) != len(columns):
        issues.append(f'Expected {len(columns)} pairing decisions and received {len(values)}.')
    coverage = [0] * flight_count
    for p, (value, legs) in enumerate(zip(values, columns)):
        if not _binary(value):
            issues.append(f'Pairing decision {p} must be binary.')
            if not _number(value):
                continue
        if value == 0:
            continue
        if value == 1 and not valid[p]:
            issues.append(f'Selected pairing {p} violates the crew pairing rules.')
        for f in legs:
            coverage[f] += value
    for f, total in enumerate(coverage):
        if total != 1:
            issues.append(f'Flight {f} has coverage {total} and requires exactly one selected pairing.')
    return issues


def solution_objective(data, solution):
    values = solution['pairing_selected']
    costs = data['pairing_costs']
    size = len(data['pairings'])
    if len(values) != size or len(costs) != size:
        raise ValueError('Each candidate pairing needs one decision and one cost.')
    if not all(_binary(x) for x in values):
        raise ValueError('The objective requires binary pairing selections.')
    return math.fsum(costs[p] for p, value in enumerate(values) if value == 1)


def _exact_covers(full, masks, by_flight, preferred, rng):
    stack = [(full, ())]
    while stack:
        remaining, chosen = stack.pop()
        if not remaining:
            yield chosen
            continue
        best = None
        scan = remaining
        while scan:
            bit = scan & -scan
            f = bit.bit_length() - 1
            options = [p for p in by_flight[f] if masks[p] & remaining == masks[p]]
            if best is None or len(options) < len(best):
                best = options
            if not best:
                break
            scan ^= bit
        rng.shuffle(best)
        best.sort(key=lambda p: p in preferred)
        for p in best:
            stack.append((remaining ^ masks[p], chosen + (p,)))


def random_solutions(data, seed, count):
    if count <= 0:
        return []
    rng = random.Random(seed)
    _, n, columns, valid = _inspect(data)
    candidates = [p for p, ok in enumerate(valid) if ok]
    masks = [sum(1 << f for f in legs) for legs in columns]
    full = (1 << n) - 1
    by_flight = [[] for _ in range(n)]
    for p in candidates:
        for f in columns[p]:
            by_flight[f].append(p)
    if any(not options for options in by_flight):
        return []

    # Short pairings often tile the timetable. Break ties by flight membership.
    base = set()
    covered = 0
    rng.shuffle(candidates)
    for p in sorted(candidates, key=lambda j: (len(columns[j]), sorted(columns[j]))):
        if not (covered & masks[p]):
            base.add(p)
            covered |= masks[p]
    if covered != full:
        first = next(_exact_covers(full, masks, by_flight, set(), rng), None)
        if first is None:
            return []
        base = set(first)

    results = []
    seen = set()

    def emit(selected):
        key = frozenset(selected)
        if key not in seen and len(results) < count:
            seen.add(key)
            results.append({'pairing_selected': [int(p in key) for p in range(len(columns))]})

    # A candidate can replace several selected pairings if it covers their exact union.
    owner = {f: p for p in base for f in columns[p]}
    moves = []
    for p in candidates:
        if p in base:
            continue
        displaced = {owner[f] for f in columns[p]}
        if sum(len(columns[q]) for q in displaced) == len(columns[p]):
            moves.append((p, displaced))
    if moves:
        for _ in range(2 * count):
            selected = base.copy()
            rng.shuffle(moves)
            probability = rng.uniform(0.15, 0.85)
            for p, displaced in moves:
                if displaced <= selected and rng.random() < probability:
                    selected.difference_update(displaced)
                    selected.add(p)
            emit(selected)
            if len(results) == count:
                return results
    emit(base)
    for p, displaced in moves:
        if len(results) == count:
            return results
        emit((base - displaced) | {p})

    # Backtracking also finds covers that require splitting and reconnecting trips.
    if len(results) < count:
        for chosen in _exact_covers(full, masks, by_flight, base, rng):
            emit(chosen)
            if len(results) == count:
                break
    return results
