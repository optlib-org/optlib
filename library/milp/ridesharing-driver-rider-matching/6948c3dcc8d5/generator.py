import heapq
import math
import random
from pyscipopt import Model, quicksum


DATA_FIELDS = {
    'num_locations': 'Number of grid nodes, numbered from zero in row-major order.',
    'num_driver_offers': 'Number of driver offers including shifters, equal to the number of offered routes.',
    'num_rider_requests': 'Number of rider requests including shifters.',
    'map_arcs': 'By arc ID, [source node, destination node, distance in synthetic length units, travel time in minutes, cost in synthetic cost units].',
    'driver_offers': 'By offer ID, [user ID, departure node, arrival node, earliest start and latest arrival in minutes from midnight, available passenger seats].',
    'driver_routes': 'By offer ID, a list of directed map arc IDs in travel order from departure to arrival.',
    'rider_requests': 'By request ID, [user ID, departure node, arrival node, earliest start and latest arrival in minutes from midnight, reward in unspecified units].'
}

SOLUTION_FIELDS = {
    'rider_driver_assignments': 'Binary matrix indexed by request then offer, with one for an assigned passenger.',
    'shifter_drives': 'By string user ID of each shifter, one if driving and zero if riding.',
    'rider_stop_positions': 'By request, [pickup, drop-off] in zero-based stop positions on the assigned offer, or null if unassigned.',
    'arrival_times': 'By offer, arrival minutes from midnight in stop order for a trip carrying passengers, or an empty list.',
    'departure_times': 'By offer, departure minutes from midnight in stop order for a trip carrying passengers, or an empty list.'
}


def _name(family, *indices):
    return '_'.join([family] + [str(i) for i in indices])


def _distances(center, outgoing, arcs):
    # Both directions of each street have the same travel time.
    dist = [math.inf] * len(outgoing)
    dist[center] = 0
    queue = [(0, center)]
    while queue:
        elapsed, node = heapq.heappop(queue)
        if elapsed != dist[node]:
            continue
        for arc in outgoing[node]:
            dest = arcs[arc][1]
            candidate = elapsed + arcs[arc][3]
            if candidate < dist[dest]:
                dist[dest] = candidate
                heapq.heappush(queue, (candidate, dest))
    return dist


def _stops(data):
    arcs = data['map_arcs']
    return [[offer[1]] + [arcs[i][1] for i in route]
            for offer, route in zip(data['driver_offers'], data['driver_routes'])]


def _candidates(data, stops):
    offers = data['driver_offers']
    for r, request in enumerate(data['rider_requests']):
        user, origin, dest = request[:3]
        for d, nodes in enumerate(stops):
            if offers[d][0] == user:
                continue
            for p, node in enumerate(nodes):
                if node == origin:
                    for q in range(p + 1, len(nodes)):
                        if nodes[q] == dest:
                            yield r, d, p, q


def _roles(data):
    offer_by_user = {str(offer[0]): d for d, offer in enumerate(data['driver_offers'])}
    return [(req[0], r, offer_by_user[str(req[0])])
            for r, req in enumerate(data['rider_requests']) if str(req[0]) in offer_by_user]


def _clock(data):
    records = data['driver_offers'] + data['rider_requests']
    return min(rec[3] for rec in records), max(rec[4] for rec in records)


def _shortest_trip(origin, dest, dist, outgoing, arcs):
    route, elapsed = [], [0]
    node = origin
    while node != dest:
        arc = min(i for i in outgoing[node] if dist[node] == arcs[i][3] + dist[arcs[i][1]])
        route.append(arc)
        elapsed.append(elapsed[-1] + arcs[arc][3])
        node = arcs[arc][1]
    return route, elapsed


def _endpoint_offset(rng, reach, shifter):
    if shifter:
        return rng.randint((reach + 1) // 2, reach)
    return min(rng.randint(0, reach), rng.randint(0, reach))


def _weighted_index(rng, weights):
    ticket = rng.randrange(sum(weights))
    for i, weight in enumerate(weights):
        if ticket < weight:
            return i
        ticket -= weight


def _trip_pairs(nodes, elapsed, corridor_nodes, rider_width):
    pairs, main_street_pairs = [], []
    for p in range(len(nodes) - 1):
        for q in range(p + 1, len(nodes)):
            minutes = elapsed[q] - elapsed[p]
            if minutes > rider_width:
                break
            pair = [p, q, minutes]
            pairs.append(pair)
            if nodes[p] in corridor_nodes and nodes[q] in corridor_nodes:
                main_street_pairs.append(pair)
    return pairs, main_street_pairs or pairs


def generate_data(seed: int, profile: dict) -> dict:
    rng = random.Random(seed)
    n = int(profile['locations'])
    nd = int(profile['drivers'])
    nr = int(profile['riders'])
    rider_width = int(profile['rider_window'])
    width = math.isqrt(n - 1) + 1
    height = (n + width - 1) // width
    arcs = []
    outgoing = [[] for _ in range(n)]
    for node in range(n):
        row, col = divmod(node, width)
        neighbors = []
        if col + 1 < width and node + 1 < n:
            neighbors.append((node + 1, row))
        if node + width < n:
            neighbors.append((node + width, col))
        for neighbor, street in neighbors:
            length = rng.randint(1, 3)
            minutes = 1 + length * (1 if street % 3 == 0 else 2)
            for source, dest in ((node, neighbor), (neighbor, node)):
                outgoing[source].append(len(arcs))
                arcs.append([source, dest, length, minutes, length])

    corner_row = rng.choice([0, height - 1])
    corner_col = rng.choice([0, width - 1])
    terminal = min(range(n), key=lambda v: (v // width - corner_row) ** 2
                   + (v % width - corner_col) ** 2)
    distances = [None] * n
    dist = _distances(terminal, outgoing, arcs)
    distances[terminal] = dist
    far = max(t for t in dist if t <= 44)
    home = rng.choice([v for v in range(n) if 9 * far <= 10 * dist[v] and dist[v] <= 44])
    main_route, main_clock = _shortest_trip(home, terminal, dist, outgoing, arcs)
    corridor = [home] + [arcs[i][1] for i in main_route]
    corridor_nodes = set(corridor)
    last = len(main_route)
    reach = last // 4

    shifter_count = rng.randint((nd + 9) // 10, 3 * nd // 10)
    user_order = list(range(nd))
    rng.shuffle(user_order)
    shifters = user_order[:shifter_count]
    shifter_ids = set(shifters)
    offers, routes, offsets, catchments = [], [], [], []
    for d in range(nd):
        flexible = d in shifter_ids
        p = _endpoint_offset(rng, reach, flexible)
        q = last - _endpoint_offset(rng, reach, flexible)
        origin, dest = corridor[p], corridor[q]
        if not flexible and rng.randrange(4) == 0:
            at_home = rng.randrange(2) == 0
            access = origin if at_home else dest
            nearby = [arcs[i][1] for i in outgoing[access] if arcs[i][1] not in corridor_nodes]
            if nearby:
                if at_home:
                    origin = rng.choice(nearby)
                else:
                    dest = rng.choice(nearby)
        if distances[dest] is None:
            distances[dest] = _distances(dest, outgoing, arcs)
        route, elapsed = _shortest_trip(origin, dest, distances[dest], outgoing, arcs)
        duration = elapsed[-1]
        seats = rng.choice([2, 2, 2, 3, 3, 4])
        allowance = rng.randint(10, 24) if seats == 4 else rng.randint(24, 38)
        # Even the corridor detour through one access street takes at most 51 minutes.
        window = min(60, max(15, duration + allowance))
        slack = window - duration
        target = 480 + main_clock[q] + rng.randint(-14, 14) - duration
        earliest = target - rng.randint(slack // 3, slack - slack // 3)
        offers.append([d, origin, dest, earliest, earliest + window, seats])
        routes.append(route)
        offsets.append(elapsed)
        catchments.append(duration * duration)

    requests = []
    data = {'num_locations': n, 'num_driver_offers': nd, 'num_rider_requests': nr,
            'map_arcs': arcs, 'driver_offers': offers, 'driver_routes': routes,
            'rider_requests': requests}
    stops = _stops(data)
    pair_pools = [_trip_pairs(nodes, offsets[d], corridor_nodes, rider_width)
                  for d, nodes in enumerate(stops)]
    for d in shifters:
        requests.append(offers[d][:5] + [rng.choice([1, 1, 3])])
    for r in range(shifter_count, nr):
        d = _weighted_index(rng, catchments)
        local_pairs, commute_pairs = pair_pools[d]
        if rng.randrange(8) == 0:
            p, q, travel = rng.choice(local_pairs)
        else:
            desired = rng.randint((4 * rider_width + 4) // 5, rider_width)
            error = min(abs(pair[2] - desired) for pair in commute_pairs)
            p, q, travel = rng.choice([pair for pair in commute_pairs
                                       if abs(pair[2] - desired) <= error + 2])
        elapsed = offsets[d]
        first, latest = offers[d][3], offers[d][4] - elapsed[-1]
        departures = [rng.randint(first, latest) for _ in range(3)]
        margin = rng.randint(0, min(2, rider_width - travel))
        if rng.randrange(2) == 0:
            deadline = min(departures) + elapsed[q] + margin
            earliest = deadline - rider_width
        else:
            earliest = max(departures) + elapsed[p] - margin
        requests.append([nd + r - shifter_count, stops[d][p], stops[d][q], earliest,
                         earliest + rider_width, rng.choice([1, 1, 3])])

    witness = {_name('x', *idx): 0 for idx in _candidates(data, stops)}
    witness.update({_name('z', d): 0 for d in range(nd)})
    witness.update({_name('y', u): 1 for u, r, d in _roles(data)})
    data['feasibility_witness'] = witness
    return data


def build_model(data: dict) -> Model:
    model = Model('ridesharing')
    offers, requests = data['driver_offers'], data['rider_requests']
    stops = _stops(data)
    low, high = _clock(data)
    arrivals, departures = [], []
    for d, nodes in enumerate(stops):
        arrivals.append([model.addVar(name=_name('a', d, k), vtype='C', lb=low, ub=high)
                         for k in range(len(nodes))])
        departures.append([model.addVar(name=_name('b', d, k), vtype='C', lb=low, ub=high)
                           for k in range(len(nodes))])
    by_request = [[] for _ in requests]
    by_offer = [[] for _ in offers]
    by_leg = [[[] for _ in route] for route in data['driver_routes']]
    for r, d, p, q in _candidates(data, stops):
        x = model.addVar(name=_name('x', r, d, p, q), vtype='B', lb=0, ub=1)
        by_request[r].append(x)
        by_offer[d].append(x)
        for k in range(p, q):
            by_leg[d][k].append(x)
        model.addCons(departures[d][p] >= low + (requests[r][3] - low) * x,
                      name=_name('pickup', r, d, p, q))
        model.addCons(arrivals[d][q] <= high - (high - requests[r][4]) * x,
                      name=_name('dropoff', r, d, p, q))

    occupied = []
    for d, offer in enumerate(offers):
        terms = by_offer[d]
        z = model.addVar(name=_name('z', d), vtype='B', lb=0, ub=int(bool(terms)))
        occupied.append(z)
        if terms:
            model.addCons(z <= quicksum(terms), name=_name('occupancy', d))
        a, b = arrivals[d], departures[d]
        model.addCons(b[0] >= low + (offer[3] - low) * z, name=_name('start', d))
        model.addCons(a[-1] <= high - (high - offer[4]) * z, name=_name('finish', d))
        for k in range(len(a)):
            model.addCons(a[k] <= b[k], name=_name('dwell', d, k))
        for k, arc in enumerate(data['driver_routes'][d]):
            minutes = data['map_arcs'][arc][3]
            model.addCons(a[k + 1] >= b[k] + minutes * z, name=_name('travel', d, k))
            leg_terms = by_leg[d][k]
            if leg_terms:
                model.addCons(quicksum(leg_terms) <= offer[5] * z, name=_name('capacity', d, k))

    roles = _roles(data)
    shifter_requests = {r for u, r, d in roles}
    for u, r, d in roles:
        y = model.addVar(name=_name('y', u), vtype='B', lb=0, ub=1)
        terms = by_request[r]
        if terms:
            model.addCons(y + quicksum(terms) == 1, name=_name('role', u))
        else:
            model.addCons(y == 1, name=_name('role', u))
        model.addCons(occupied[d] <= y, name=_name('availability', u))
    for r, terms in enumerate(by_request):
        if r not in shifter_requests and terms:
            model.addCons(quicksum(terms) <= 1, name=_name('serve', r))
    model.setObjective(quicksum(x for terms in by_request for x in terms), 'maximize')
    return model


def solution_from_model(data, values) -> dict:
    nd, nr = data['num_driver_offers'], data['num_rider_requests']
    stops = _stops(data)
    assigned = [[0] * nd for _ in range(nr)]
    positions = [None] * nr
    for r, d, p, q in _candidates(data, stops):
        if values[_name('x', r, d, p, q)] > 0.5:
            assigned[r][d] = 1
            positions[r] = [p, q]
    times = {}
    for field, family in (('arrival_times', 'a'), ('departure_times', 'b')):
        times[field] = [[float(values[_name(family, d, k)]) for k in range(len(nodes))]
                        if any(row[d] for row in assigned) else []
                        for d, nodes in enumerate(stops)]
    return {'rider_driver_assignments': assigned, 'rider_stop_positions': positions,
            'shifter_drives': {str(u): int(values[_name('y', u)] > 0.5) for u, r, d in _roles(data)},
            **times}


def model_from_solution(data, solution) -> dict:
    stops = _stops(data)
    assigned = solution['rider_driver_assignments']
    positions = solution['rider_stop_positions']
    values = {_name('x', r, d, p, q): int(bool(assigned[r][d]) and positions[r] == [p, q])
              for r, d, p, q in _candidates(data, stops)}
    for u, r, d in _roles(data):
        values[_name('y', u)] = int(solution['shifter_drives'][str(u)])
    low, high = _clock(data)
    for d, nodes in enumerate(stops):
        occupied = int(any(row[d] for row in assigned))
        values[_name('z', d)] = occupied
        for field, family in (('arrival_times', 'a'), ('departure_times', 'b')):
            for k in range(len(nodes)):
                values[_name(family, d, k)] = solution[field][d][k] if occupied else low
    return values
