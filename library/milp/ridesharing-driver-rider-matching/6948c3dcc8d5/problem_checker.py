import math
import random

OBJECTIVE_SENSE = 'maximize'
ABS_TOL = 1e-6
REL_TOL = 1e-6


def _seq(value):
    return isinstance(value, (list, tuple))


def _finite(value):
    return isinstance(value, (int, float)) and math.isfinite(value)


def _le(left, right):
    return left <= right or left - right <= ABS_TOL + REL_TOL * max(abs(left), abs(right))


def _integer(value):
    if _finite(value):
        nearest = round(value)
        if _le(max(value, nearest), min(value, nearest)):
            return nearest
    return None


def _bit(value):
    nearest = _integer(value)
    return nearest if nearest in (0, 1) else None


def _index(value, size):
    return type(value) is int and 0 <= value < size


def _field(record, pos):
    return record[pos] if _seq(record) and pos < len(record) else None


def _window(record):
    start, finish = _field(record, 3), _field(record, 4)
    return _finite(start) and _finite(finish) and _le(start, finish)


def check_objects(data):
    errors = []
    if not isinstance(data, dict):
        return ['Instance data must be a mapping.']
    counts = {}
    for key in ('num_locations', 'num_driver_offers', 'num_rider_requests'):
        value = data.get(key)
        if type(value) is not int or value < 0:
            errors.append(f'{key} must be a nonnegative integer.')
            value = 0
        counts[key] = value
    tables = {}
    for key, count in (('map_arcs', None), ('driver_offers', counts['num_driver_offers']), ('driver_routes', counts['num_driver_offers']), ('rider_requests', counts['num_rider_requests'])):
        rows = data.get(key)
        if not _seq(rows):
            errors.append(f'{key} must be an indexed sequence.')
            rows = []
        if count is not None and len(rows) != count:
            errors.append(f'{key} has {len(rows)} entries but its declared count is {count}.')
        tables[key] = rows
    n = counts['num_locations']
    arcs = tables['map_arcs']
    offers = tables['driver_offers']
    routes = tables['driver_routes']
    for a, arc in enumerate(arcs):
        for k, name in enumerate(('source', 'destination', 'distance', 'travel time', 'cost')):
            value = _field(arc, k)
            valid = _index(value, n) if k < 2 else _finite(value)
            if not valid:
                errors.append(f'Road arc {a} has a missing or invalid {name}.')
    for kind, rows in (('Driver trip offer', offers), ('Rider trip request', tables['rider_requests'])):
        for i, record in enumerate(rows):
            if not isinstance(_field(record, 0), (int, str)):
                errors.append(f'{kind} {i} lacks a valid user ID.')
            for k, name in ((1, 'departure'), (2, 'destination')):
                if not _index(_field(record, k), n):
                    errors.append(f'{kind} {i} lacks a valid {name} location.')
            if not _window(record):
                errors.append(f'{kind} {i} lacks an ordered, finite time window.')
            if kind == 'Driver trip offer':
                capacity = _field(record, 5)
                if not _finite(capacity) or capacity < 0 or capacity != int(capacity):
                    errors.append(f'{kind} {i} lacks a nonnegative integer passenger capacity.')
                if not _seq(_field(routes, i)):
                    errors.append(f'{kind} {i} lacks its offered route.')
    for d, route in enumerate(routes):
        offer = _field(offers, d)
        origin, destination = _field(offer, 1), _field(offer, 2)
        if not _seq(route) or not _index(origin, n) or not _index(destination, n):
            errors.append(f'Offered route {d} cannot be traced between its offer endpoints.')
            continue
        node = origin
        for leg, a in enumerate(route):
            arc = arcs[a] if _index(a, len(arcs)) else None
            source, target = _field(arc, 0), _field(arc, 1)
            if not _index(source, n) or not _index(target, n):
                errors.append(f'Offered route {d} leg {leg} lacks a directed arc with known endpoints.')
                node = None
            else:
                if node is not None and source != node:
                    errors.append(f'Offered route {d} leg {leg} starts at {source}, expected {node}.')
                node = target
        if node is not None and node != destination:
            errors.append(f'Offered route {d} ends at {node}, expected {destination}.')
    return errors


def _route_data(data):
    arcs = data['map_arcs']
    stops, durations = [], []
    for d, route in enumerate(data['driver_routes']):
        stops.append([data['driver_offers'][d][1]] + [arcs[a][1] for a in route])
        durations.append([arcs[a][3] for a in route])
    return stops, durations


def _shifters(offers, requests):
    return {str(row[0]) for row in offers} & {str(row[0]) for row in requests}


def check_solution(data, solution):
    errors = check_objects(data)
    if errors:
        return errors
    if not isinstance(solution, dict):
        return ['Solution must be a mapping.']
    offers, requests = data['driver_offers'], data['rider_requests']
    nd, nr = data['num_driver_offers'], data['num_rider_requests']
    for key, size in (('rider_driver_assignments', nr), ('rider_stop_positions', nr), ('arrival_times', nd), ('departure_times', nd)):
        rows = solution.get(key)
        if not _seq(rows) or len(rows) != size:
            errors.append(f'{key} must contain {size} entries.')
    roles = solution.get('shifter_drives')
    if not isinstance(roles, dict):
        errors.append('shifter_drives must be indexed by shifter user ID.')
    if errors:
        return errors
    matrix = solution['rider_driver_assignments']
    positions = solution['rider_stop_positions']
    stops, durations = _route_data(data)
    passengers = [[] for _ in offers]
    ride_counts = {}
    for r, row in enumerate(matrix):
        if not _seq(row) or len(row) != nd:
            errors.append(f'Request {r} needs {nd} assignment entries.')
            continue
        assigned = 0
        user = str(requests[r][0])
        for d, value in enumerate(row):
            bit = _bit(value)
            if bit is None:
                errors.append(f'Assignment of request {r} to offer {d} is not binary.')
            elif bit == 1:
                assigned += 1
                passengers[d].append(r)
                if str(offers[d][0]) == user:
                    errors.append(f'Request {r} is assigned to its own offer {d}.')
        if assigned > 1:
            errors.append(f'Request {r} is assigned to multiple offers.')
        if assigned == 0 and positions[r] is not None:
            errors.append(f'Unassigned request {r} must have null stop positions.')
        ride_counts[user] = ride_counts.get(user, 0) + assigned
    driving = {}
    for user in sorted(_shifters(offers, requests)):
        role = _bit(roles.get(user))
        driving[user] = role
        rides = ride_counts.get(user, 0)
        if role is None:
            errors.append(f'Shifter {user} needs a binary driving role.')
        elif role + rides != 1:
            errors.append(f'Shifter {user} must drive or travel once as a passenger.')
    for d, riders in enumerate(passengers):
        if not riders:
            continue
        user, _, _, first, last, capacity = offers[d][:6]
        if driving.get(str(user)) == 0 or ride_counts.get(str(user), 0) > 0:
            errors.append(f'Offer {d} carries passengers while its driver has a passenger role or assignment.')
        nodes, legs = stops[d], durations[d]
        arrivals = solution['arrival_times'][d]
        departures = solution['departure_times'][d]
        for name, times in (('arrival', arrivals), ('departure', departures)):
            if not _seq(times) or len(times) != len(nodes) or not all(_finite(t) for t in times):
                errors.append(f'Active offer {d} needs a finite {name} time at each of its {len(nodes)} stops.')
        def clock(times, i):
            value = _field(times, i)
            return value if _finite(value) else None
        start, finish = clock(departures, 0), clock(arrivals, len(legs))
        if start is not None and not _le(first, start):
            errors.append(f'Offer {d} departs before its earliest start.')
        if finish is not None and not _le(finish, last):
            errors.append(f'Offer {d} arrives after its latest arrival.')
        for p in range(len(nodes)):
            arrival, departure = clock(arrivals, p), clock(departures, p)
            if departure is None:
                continue
            if arrival is not None and not _le(arrival, departure):
                errors.append(f'Offer {d} departs stop {p} before arriving there.')
            elapsed = 0
            for q in range(p + 1, len(nodes)):
                elapsed += legs[q - 1]
                later = clock(arrivals, q)
                if later is not None and not _le(elapsed, later - departure):
                    errors.append(f'Offer {d} allows too little travel time from stop {p} to stop {q}.')
        load_change = [0] * len(nodes)
        for r in riders:
            pair = positions[r]
            if not _seq(pair) or len(pair) != 2:
                errors.append(f'Assigned request {r} needs a pickup and drop-off position.')
                continue
            p, q = (_integer(value) for value in pair)
            if p is None or q is None or not 0 <= p < q < len(nodes):
                errors.append(f'Request {r} needs ordered, in-range integer positions on offer {d}.')
                continue
            req = requests[r]
            if nodes[p] != req[1] or nodes[q] != req[2]:
                errors.append(f'Request {r} has incorrect pickup or drop-off locations on offer {d}.')
            pickup, drop = clock(departures, p), clock(arrivals, q)
            if pickup is not None and not _le(req[3], pickup):
                errors.append(f'Request {r} is picked up before its earliest start.')
            if drop is not None and not _le(drop, req[4]):
                errors.append(f'Request {r} arrives after its latest arrival.')
            load_change[p] += 1
            load_change[q] -= 1
        load = 0
        for leg in range(len(legs)):
            load += load_change[leg]
            if not _le(load, capacity):
                errors.append(f'Offer {d} carries {load} passengers on leg {leg} with capacity {capacity}.')
    return errors


def solution_objective(data, solution):
    rows = solution['rider_driver_assignments']
    return float(sum(any(_bit(value) == 1 for value in row) for row in rows))


def _schedule(offer, legs, requests, bookings, rng=None):
    size = len(legs) + 1
    lower = [-math.inf] * size
    upper = [math.inf] * size
    lower[0], upper[-1] = offer[3], offer[4]
    changes = [0] * size
    for r, p, q in bookings:
        lower[p] = max(lower[p], requests[r][3])
        upper[q] = min(upper[q], requests[r][4])
        changes[p] += 1
        changes[q] -= 1
    load = 0
    for change in changes[:-1]:
        load += change
        if not _le(load, offer[5]):
            return None
    latest_departure = [offer[4]] * size
    for i in range(size - 2, -1, -1):
        latest_arrival_next = min(upper[i + 1], latest_departure[i + 1])
        latest_departure[i] = latest_arrival_next - legs[i]
    arrivals, departures = [], []
    arrival = offer[3]
    for i in range(size):
        earliest = max(arrival, lower[i])
        if not _le(arrival, upper[i]) or not _le(earliest, latest_departure[i]):
            return None
        departure = earliest
        if rng is not None and earliest < latest_departure[i] and i < len(legs):
            departure = rng.uniform(earliest, latest_departure[i])
        arrivals.append(arrival)
        departures.append(departure)
        if i < len(legs):
            arrival = departure + legs[i]
    return arrivals, departures


def random_solutions(data, seed, count):
    if count <= 0 or check_objects(data):
        return []
    rng = random.Random(seed)
    offers, requests = data['driver_offers'], data['rider_requests']
    stops, durations = _route_data(data)
    shifters = _shifters(offers, requests)
    by_endpoints = {(req[1], req[2]): [] for req in requests}
    for d, nodes in enumerate(stops):
        for p, origin in enumerate(nodes):
            for q in range(p + 1, len(nodes)):
                pool = by_endpoints.get((origin, nodes[q]))
                if pool is not None:
                    pool.append((d, p, q))
    options = [by_endpoints[req[1], req[2]] for req in requests]
    results, seen = [], set()
    for attempt in range(4 * count + 8):
        bookings = [[] for _ in offers]
        riding, carrying = set(), set()
        order = list(range(len(requests)))
        rng.shuffle(order)
        if attempt == 1:
            order = []
        elif attempt > 1 and rng.random() < 0.65:
            order = order[:rng.randint(1, len(order))] if order else []
        matrix = [[0] * len(offers) for _ in requests]
        positions = [None] * len(requests)
        for r in order:
            user = str(requests[r][0])
            if user in shifters and (user in carrying or user in riding):
                continue
            candidates = list(options[r])
            rng.shuffle(candidates)
            for d, p, q in candidates:
                driver = str(offers[d][0])
                if driver == user or driver in riding:
                    continue
                trip = bookings[d]
                trip.append((r, p, q))
                if _schedule(offers[d], durations[d], requests, trip) is None:
                    trip.pop()
                    continue
                matrix[r][d] = 1
                positions[r] = [p, q]
                carrying.add(driver)
                riding.add(user)
                break
        arrivals, departures = [], []
        for d, trip in enumerate(bookings):
            schedule = None
            if trip:
                schedule = _schedule(offers[d], durations[d], requests, trip, rng)
                if schedule is None:
                    schedule = _schedule(offers[d], durations[d], requests, trip)
            a, b = schedule if schedule is not None else ([], [])
            arrivals.append(a)
            departures.append(b)
        signature = (tuple(tuple(trip) for trip in map(sorted, bookings)), tuple(map(tuple, arrivals)), tuple(map(tuple, departures)))
        if signature not in seen:
            candidate = {'rider_driver_assignments': matrix, 'shifter_drives': {u: int(u not in riding) for u in sorted(shifters)}, 'rider_stop_positions': positions, 'arrival_times': arrivals, 'departure_times': departures}
            if not check_solution(data, candidate):
                seen.add(signature)
                results.append(candidate)
        if len(results) >= count or (attempt == 0 and not any(bookings)):
            break
    return results