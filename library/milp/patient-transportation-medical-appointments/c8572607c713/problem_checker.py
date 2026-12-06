import math
import random


OBJECTIVE_SENSE = 'maximize'


def _seq(value):
    return isinstance(value, (list, tuple))


def _number(value):
    return isinstance(value, (int, float)) and math.isfinite(value)


def _le(a, b):
    if a <= b:
        return True
    return math.isfinite(a) and math.isfinite(b) and a - b <= 1e-6 + 1e-6 * max(abs(a), abs(b))


def _bit(value):
    if _number(value):
        for candidate in (0, 1):
            if _le(value, candidate) and _le(candidate, value):
                return candidate
    return None


def _cell(data, field, index):
    values = data.get(field)
    if _seq(values) and type(index) is int and 0 <= index < len(values):
        return values[index]
    return None


def check_objects(data):
    errors = []
    groups = {}
    for field in ('places', 'requests', 'vehicles'):
        values = data.get(field)
        if not _seq(values):
            errors.append(f'{field} must list the objects to check.')
            values = []
        groups[field] = values
    places = {x for x in groups['places'] if type(x) is int and x >= 0}

    def known(value):
        return type(value) is int and value in places

    def absent(value):
        return type(value) is int and value == -1

    def has_category(place, category):
        code = _cell(data, 'place_categories', place)
        return known(place) and type(code) is int and code == category

    for i, place in enumerate(groups['places']):
        if type(place) is not int or place != i:
            errors.append(f'Place {place!r} at position {i} must have ID {i}.')
        code = _cell(data, 'place_categories', place)
        if type(code) is not int or code not in (0, 1, 2):
            errors.append(f'Place {place!r} at position {i} lacks a valid location category.')
    for i, request in enumerate(groups['requests']):
        start = _cell(data, 'start_locations', i)
        end = _cell(data, 'end_locations', i)
        centre = _cell(data, 'medical_centres', i)
        if not ((known(start) or absent(start)) and (known(end) or absent(end)) and (known(start) or known(end))):
            errors.append(f'Request {request!r} must specify at least one trip, with a known endpoint for each requested direction and -1 for each absent direction.')
        if not has_category(centre, 0):
            errors.append(f'Request {request!r} must identify a medical centre for its requested trips.')
    for i, vehicle in enumerate(groups['vehicles']):
        for field, label in (('vehicle_start_depots', 'start'), ('vehicle_end_depots', 'end')):
            depot = _cell(data, field, i)
            if not (absent(depot) or has_category(depot, 1)):
                errors.append(f'Vehicle {vehicle!r} must identify a depot or use -1 for its {label} endpoint.')
    return errors


def _directions(data, p):
    directions = []
    if data['start_locations'][p] != -1:
        directions.append('outbound')
    if data['end_locations'][p] != -1:
        directions.append('return')
    return directions


def _stop(data, visit):
    p, direction, action = visit
    centre = data['medical_centres'][p]
    appointment = data['appointment_times'][p]
    wait = data['max_wait_time']
    if direction == 'outbound':
        origin, destination = data['start_locations'][p], centre
        release, deadline = appointment - wait, appointment
    else:
        origin, destination = centre, data['end_locations'][p]
        release = appointment + data['appointment_durations'][p]
        deadline = release + wait
    service = data['service_durations'][p]
    if action == 'pickup':
        return origin, max(0, release), float('inf'), service
    return destination, 0, deadline, service


def _slot(ready, due, duration, windows):
    best = None
    for opening, closing in windows:
        start = max(ready, opening)
        if _le(start + duration, min(due, closing)) and (best is None or start < best):
            best = start
    return best


def check_solution(data, solution):
    if not isinstance(solution, dict):
        return ['The solution must contain served_requests, vehicle_routes, and visit_times.']
    errors = []
    requests = data['requests']
    vehicles = data['vehicles']
    index = {request: p for p, request in enumerate(requests)}
    directions = [_directions(data, p) for p in range(len(requests))]
    fields = {}
    for field, size in (('served_requests', len(requests)), ('vehicle_routes', len(vehicles)), ('visit_times', len(vehicles))):
        values = solution.get(field)
        if not _seq(values) or len(values) != size:
            errors.append(f'{field} must have exactly {size} entries.')
        fields[field] = values if _seq(values) else []
    flags = []
    for p, request in enumerate(requests):
        flag = _bit(_cell(fields, 'served_requests', p))
        flags.append(flag)
        if flag is None:
            errors.append(f'Request {request} must have a binary served decision.')
    events = {}
    travel = data['travel_times']
    for v, vehicle in enumerate(vehicles):
        route = _cell(fields, 'vehicle_routes', v)
        times = _cell(fields, 'visit_times', v)
        if not _seq(route):
            errors.append(f'Vehicle {vehicle} must have a visit list.')
            continue
        if not _seq(times) or len(times) != len(route):
            errors.append(f'Vehicle {vehicle} must have one service-start time per visit.')
        windows = data['vehicle_availability'][v]
        onboard = set()
        ineligible = set()
        previous = None
        for k, raw in enumerate(route):
            label = f'Vehicle {vehicle}, visit {k}'
            minute = times[k] if _seq(times) and k < len(times) else None
            timed = _number(minute) and not isinstance(minute, bool)
            if not timed or not _le(0, minute):
                errors.append(f'{label} must have a finite nonnegative service-start time.')
            if not _seq(raw) or len(raw) != 3:
                errors.append(f'{label} must specify a request, direction, and action.')
                previous = None
                continue
            request, direction, action = raw
            if type(request) is not int or request not in index:
                errors.append(f'{label} identifies an unknown request {request!r}.')
                previous = None
                continue
            p = index[request]
            if direction not in directions[p] or action not in ('pickup', 'dropoff'):
                errors.append(f'{label} is not a requested pickup or drop-off for request {request}.')
                previous = None
                continue
            key = (p, direction)
            events.setdefault(key, []).append((v, k, action))
            if p not in ineligible and data['patient_categories'][p] not in data['vehicle_can_take'][v]:
                errors.append(f'Vehicle {vehicle} cannot carry the category of request {request}.')
                ineligible.add(p)
            if action == 'pickup':
                onboard.add(key)
            else:
                onboard.discard(key)
            load = sum(data['patient_loads'][patient] for patient, leg in onboard)
            if not _le(load, data['vehicle_capacities'][v]):
                errors.append(f'{label} leaves {load} passenger places occupied, exceeding capacity.')
            place, release, deadline, service = _stop(data, (p, direction, action))
            if not timed:
                previous = None
                continue
            if action == 'pickup' and not _le(release, minute):
                errors.append(f'{label} picks up request {request} too early for its {direction} trip.')
            if action == 'dropoff' and not _le(minute, deadline):
                errors.append(f'{label} drops off request {request} too late for its {direction} trip.')
            finish = minute + service
            if not any(_le(opening, minute) and _le(finish, closing) for opening, closing in windows):
                errors.append(f'{label} cannot complete its service within a vehicle availability window.')
            if k == 0:
                depot = data['vehicle_start_depots'][v]
                if depot != -1 and _slot(0, minute, travel[depot][place], windows) is None:
                    errors.append(f'Vehicle {vehicle} cannot reach its first visit from depot {depot} during availability.')
            elif previous is not None:
                origin, ready = previous
                if _slot(ready, minute, travel[origin][place], windows) is None:
                    errors.append(f'{label} cannot be reached after the previous service with the required travel time during availability.')
            previous = (place, finish)
            if k == len(route) - 1:
                depot = data['vehicle_end_depots'][v]
                if depot != -1 and _slot(finish, float('inf'), travel[place][depot], windows) is None:
                    errors.append(f'Vehicle {vehicle} cannot reach end depot {depot} after its final service during availability.')
    for p, request in enumerate(requests):
        complete = []
        for direction in directions[p]:
            stops = events.get((p, direction), [])
            if not stops:
                if flags[p] == 1:
                    errors.append(f'Served request {request} is missing its {direction} trip.')
                continue
            if len(stops) != 2 or stops[0][0] != stops[1][0] or [x[2] for x in stops] != ['pickup', 'dropoff']:
                errors.append(f'Request {request} requires one pickup followed by one drop-off on the same vehicle for its {direction} trip.')
                continue
            complete.append(stops[0][0])
        if directions[p] and len(complete) == len(directions[p]):
            if flags[p] == 0:
                errors.append(f'Request {request} receives every requested trip but is marked unserved.')
            if data['same_vehicle_backward'] and len(set(complete)) > 1:
                errors.append(f'Request {request} requires the same vehicle for both trips.')
    return errors


def solution_objective(data, solution):
    return float(sum(_bit(value) == 1 for value in solution['served_requests']))


def _schedule(data, v, route):
    windows = data['vehicle_availability'][v]
    travel = data['travel_times']
    origin = data['vehicle_start_depots'][v]
    ready = 0
    times = []
    for visit in route:
        place, release, deadline, service = _stop(data, visit)
        if origin != -1:
            drive = travel[origin][place]
            departure = _slot(ready, float('inf'), drive, windows)
            if departure is None:
                return None
            ready = departure + drive
        minute = _slot(max(ready, release), float('inf'), service, windows)
        if minute is None or not _le(minute, deadline):
            return None
        times.append(minute)
        origin, ready = place, minute + service
    depot = data['vehicle_end_depots'][v]
    if route and depot != -1 and _slot(ready, float('inf'), travel[origin][depot], windows) is None:
        return None
    return times


def _insert_request(data, rng, routes, p, directions, eligible, first_vehicle=None):
    if not directions:
        return routes
    direction = directions[0]
    candidates = eligible[:] if first_vehicle is None else [first_vehicle]
    rng.shuffle(candidates)
    pair = [(p, direction, 'pickup'), (p, direction, 'dropoff')]
    for v in candidates:
        route = routes[v]
        positions = list(range(0, len(route) + 1, 2))
        rng.shuffle(positions)
        for k in positions:
            trial = route[:k] + pair + route[k:]
            if _schedule(data, v, trial) is None:
                continue
            updated = routes[:]
            updated[v] = trial
            fixed = v if data['same_vehicle_backward'] else None
            result = _insert_request(data, rng, updated, p, directions[1:], eligible, fixed)
            if result is not None:
                return result
    return None


def _vary_times(data, rng, v, route, times):
    windows = data['vehicle_availability'][v]
    next_place = data['vehicle_end_depots'][v]
    next_time = float('inf')
    for k in reversed(range(len(route))):
        place, _, deadline, service = _stop(data, route[k])
        current = times[k]
        limit = max(closing - service for opening, closing in windows if _le(opening, current) and _le(current + service, closing))
        if next_place != -1:
            drive = data['travel_times'][place][next_place]
            departures = [min(next_time, closing) - drive for opening, closing in windows if _le(opening + drive, min(next_time, closing))]
            limit = min(limit, max(departures) - service)
        latest = min(limit, deadline)
        if latest > current:
            times[k] = rng.uniform(current, latest)
        next_place, next_time = place, times[k]


def random_solutions(data, seed, count):
    if count <= 0:
        return []
    rng = random.Random(seed)
    requests = data['requests']
    fleet_size = len(data['vehicles'])
    order = list(range(len(requests)))
    directions = [_directions(data, p) for p in order]
    eligible = [[v for v in range(fleet_size) if data['patient_categories'][p] in data['vehicle_can_take'][v] and _le(data['patient_loads'][p], data['vehicle_capacities'][v])] for p in order]
    results = []
    seen = set()
    for attempt in range(max(16, 4 * count)):
        routes = [[] for _ in range(fleet_size)]
        flags = [0] * len(requests)
        rng.shuffle(order)
        target = len(order) if attempt == 0 else (0 if attempt == 1 else rng.randint(0, len(order)))
        served = 0
        for p in order:
            if served >= target:
                break
            if not directions[p]:
                continue
            updated = _insert_request(data, rng, routes, p, directions[p], eligible[p])
            if updated is not None:
                routes = updated
                flags[p] = 1
                served += 1
        times = [_schedule(data, v, route) for v, route in enumerate(routes)]
        for v, route in enumerate(routes):
            _vary_times(data, rng, v, route, times[v])
        signature = tuple((tuple(route), tuple(minutes)) for route, minutes in zip(routes, times))
        if signature not in seen:
            visits = [[[requests[p], direction, action] for p, direction, action in route] for route in routes]
            solution = {'served_requests': flags, 'vehicle_routes': visits, 'visit_times': times}
            if not check_solution(data, solution):
                results.append(solution)
                seen.add(signature)
        if len(results) >= count or (attempt == 0 and served == 0 and results):
            break
    return results