import math
import random


OBJECTIVE_SENSE = 'minimize'


def _sequence(value):
    return isinstance(value, (list, tuple))


def _index(value, size):
    return type(value) is int and 0 <= value < size


def _station_walks(edges):
    # Either orientation of the first undirected link can start the itinerary.
    for start, current in (edges[0], edges[0][::-1]):
        stations = [start, current]
        for left, right in edges[1:]:
            if current == left:
                current = right
            elif current == right:
                current = left
            else:
                break
            stations.append(current)
        else:
            yield stations


def check_objects(data):
    errors = []
    counts = {}
    for key in ('num_stations', 'num_links', 'num_routes'):
        value = data.get(key)
        if type(value) is not int or value < 0:
            errors.append(f'{key} must give the number of objects as a nonnegative integer.')
            value = 0
        counts[key] = value

    links = data.get('links')
    routes = data.get('routes')
    if not _sequence(links):
        errors.append('The physical track link list is missing or unreadable.')
        links = ()
    if not _sequence(routes):
        errors.append('The candidate railway route list is missing or unreadable.')
        routes = ()

    endpoints = {}
    for e in range(max(counts['num_links'], len(links))):
        if e >= counts['num_links']:
            errors.append(f'Physical track link {e} is outside the declared link range.')
        pair = links[e] if e < len(links) else None
        if not (_sequence(pair) and len(pair) == 2 and all(_index(s, counts['num_stations']) for s in pair) and pair[0] != pair[1]):
            errors.append(f'Physical track link {e} must connect two distinct stations in the network.')
        elif e < counts['num_links']:
            endpoints[e] = tuple(pair)

    for r in range(max(counts['num_routes'], len(routes))):
        route = routes[r] if r < len(routes) else None
        in_pool = r < counts['num_routes']
        linked = (_sequence(route) and len(route) > 0 and all(_index(e, counts['num_links']) and e in endpoints for e in route))
        continuous = False
        simple = False
        if linked:
            distinct_links = len(set(route)) == len(route)
            for stations in _station_walks([endpoints[e] for e in route]):
                continuous = True
                vertices = stations[:-1] if stations[0] == stations[-1] else stations
                if distinct_links and len(set(vertices)) == len(vertices):
                    simple = True
                    break
        if not (in_pool and simple):
            errors.append(f'Candidate railway route {r} must be a predefined path or cycle in the declared pool, in the supplied traversal order.')
        if not continuous:
            errors.append(f'Candidate railway route {r} has no reconstructible station sequence for its all-stop service.')
    return errors


def _frequencies(data):
    return [f for f in data['allowed_frequencies'] if f > 0]


def _decode(data, solution):
    errors = []
    entries = []
    unknown = set()
    n = data['num_routes']
    freqs = _frequencies(data)
    first = data['min_coaches']
    width = data['max_coaches'] - first + 1
    tensor = solution.get('selected_option') if isinstance(solution, dict) else None
    if not _sequence(tensor):
        return [], set(range(n)), ['selected_option must be a route-by-frequency-by-coach array.']
    if len(tensor) != n:
        errors.append(f'selected_option must contain exactly {n} route entries.')
    for r in range(n):
        block = tensor[r] if r < len(tensor) else None
        if not _sequence(block):
            errors.append(f'Route {r} is missing its frequency rows.')
            unknown.add(r)
            continue
        if len(block) != len(freqs):
            errors.append(f'Route {r} must have {len(freqs)} positive-frequency rows.')
        for f in freqs:
            row = block[f - 1] if f <= len(block) else None
            if not _sequence(row) or len(row) != width:
                errors.append(f'Route {r}, frequency {f} must have {width} coach entries.')
            if not _sequence(row) or len(row) < width:
                unknown.add(r)
            if not _sequence(row):
                continue
            for j, value in enumerate(row[:width]):
                c = first + j
                numeric = isinstance(value, (int, float)) and (not isinstance(value, float) or math.isfinite(value))
                if not numeric or value not in (0, 1):
                    errors.append(f'Route {r}, frequency {f}, coaches {c} must have a binary selection.')
                if not numeric:
                    unknown.add(r)
                elif value != 0:
                    entries.append((r, f, c, value))
    return entries, unknown, errors


def check_solution(data, solution):
    entries, unknown, errors = _decode(data, solution)
    n = data['num_routes']
    m = data['num_links']
    routes = data['routes']
    choice_sum = [0] * n
    route_trains = [0] * n
    route_seats = [0] * n
    for r, f, c, value in entries:
        choice_sum[r] += value
        route_trains[r] += f * value
        route_seats[r] += f * c * data['seats_per_coach'] * value

    trains = [0] * m
    seats = [0] * m
    unknown_links = set()
    for r in range(n):
        if r not in unknown and choice_sum[r] > 1:
            errors.append(f'Route {r} selects more than one operating option.')
        for e in set(routes[r]):
            if r in unknown:
                unknown_links.add(e)
            trains[e] += route_trains[r]
            seats[e] += route_seats[r]
    for e in range(m):
        if e in unknown_links:
            continue
        lo = data['min_link_frequency'][e]
        hi = data['max_link_frequency'][e]
        demand = data['link_seat_demand'][e]
        if trains[e] < lo:
            errors.append(f'Link {e} receives {trains[e]} trains per hour and requires at least {lo}.')
        if trains[e] > hi:
            errors.append(f'Link {e} receives {trains[e]} trains per hour and permits at most {hi}.')
        if seats[e] < demand:
            errors.append(f'Link {e} receives {seats[e]} seats per hour and requires {demand}.')
    return errors


def solution_objective(data, solution):
    entries, _, errors = _decode(data, solution)
    if errors:
        raise ValueError('\n'.join(errors))
    costs = data['option_operating_cost']
    first = data['min_coaches']
    return math.fsum(costs[r][f - 1][c - first] for r, f, c, value in entries if value == 1)


def _allocations(routes, order, domains, lower, upper, rng, budget):
    # For each route-link incidence, cache the most that later routes can add.
    m = len(lower)
    remaining = [0] * m
    later = [None] * len(routes)
    for r in reversed(order):
        later[r] = [remaining[e] for e in routes[r]]
        for e in routes[r]:
            remaining[e] += domains[r][-1]
    if any(remaining[e] < lower[e] or (upper is not None and upper[e] < lower[e]) for e in range(m)):
        return

    total = [0] * m
    assignment = [0] * len(routes)

    def choices(r):
        lo, hi = domains[r][0], domains[r][-1]
        for e, future in zip(routes[r], later[r]):
            lo = max(lo, lower[e] - total[e] - future)
            if upper is not None:
                hi = min(hi, upper[e] - total[e])
        options = [amount for amount in domains[r] if lo <= amount <= hi]
        rng.shuffle(options)
        return iter(options)

    stack = []
    depth = 0
    while budget[0] > 0:
        if depth == len(order):
            yield tuple(assignment)
        else:
            r = order[depth]
            if len(stack) == depth:
                stack.append(choices(r))
            amount = next(stack[-1], None)
            if amount is not None:
                budget[0] -= 1
                assignment[r] = amount
                for e in routes[r]:
                    total[e] += amount
                depth += 1
                continue
            stack.pop()
        if depth == 0:
            return
        depth -= 1
        r = order[depth]
        for e in routes[r]:
            total[e] -= assignment[r]


def _plans(data, routes, rng, budget):
    n = len(routes)
    order = list(range(n))
    rng.shuffle(order)
    # Single-link routes can fill residual requirements independently.
    order.sort(key=lambda r: len(routes[r]) == 1)
    freqs = (0, *sorted(_frequencies(data)))
    first, last = data['min_coaches'], data['max_coaches']
    seats = data['seats_per_coach']
    demand = [(d + seats - 1) // seats for d in data['link_seat_demand']]
    needed = [max(lo, (d + last - 1) // last) for lo, d in zip(data['min_link_frequency'], demand)]
    for service in _allocations(routes, order, [freqs] * n, needed, data['max_link_frequency'], rng, budget):
        # With these frequencies, maximum-length trains already cover seat demand.
        # Search the permitted shorter consists as well, in coaches per hour.
        domains = [range(f * first, f * last + 1, f) if f else (0,) for f in service]
        for capacity in _allocations(routes, order, domains, demand, None, rng, budget):
            yield service, capacity


def random_solutions(data, seed, count):
    if count <= 0 or check_objects(data):
        return []
    rng = random.Random(seed)
    n = data['num_routes']
    routes = [tuple(data['routes'][r]) for r in range(n)]
    freqs = _frequencies(data)
    first = data['min_coaches']
    width = data['max_coaches'] - first + 1
    seen = set()
    results = []

    def record(plan):
        if plan in seen:
            return False
        seen.add(plan)
        service, capacity = plan
        tensor = [[[0] * width for f in freqs] for r in range(n)]
        for r, f in enumerate(service):
            if f:
                tensor[r][f - 1][capacity[r] // f - first] = 1
        solution = {'selected_option': tensor}
        if check_solution(data, solution):
            return False
        results.append(solution)
        return True

    misses = 0
    while len(results) < count and misses < 8:
        plan = next(_plans(data, routes, rng, [max(2000, 8 * (n + 1))]), None)
        if plan is not None and record(plan):
            misses = 0
        else:
            misses += 1
    if len(results) < count:
        budget = [max(50000, 16 * (count + 1) * (n + 1))]
        for plan in _plans(data, routes, rng, budget):
            record(plan)
            if len(results) == count:
                break
    return results
