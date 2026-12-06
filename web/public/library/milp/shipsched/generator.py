import random
import itertools
import pyscipopt


parameter_schema = [
    {'name': 'num_ships', 'type': 'integer', 'default': 28, 'minimum': 6, 'maximum': 224, 'role': 'size', 'description': 'Number of requests retained after two-hour filtering and biased removal. Counts above 35 scale the experiment.'}
]

DATA_FIELDS = {
    'num_ships': 'Number of retained requests, counted once per ship in ships.',
    'num_segments': 'Number of canal intervals in segments, including sidings.',
    'segments': 'Intervals in increasing canal-coordinate order, with left_km and right_km in km, kind equal to siding or transit, and dimensionless passage_number on transit or null on sidings.',
    'ships': 'Requests in ship-index order, with start_km and target_km in km, release_min in minutes from midnight, speed_kmh in km/h, and dimensionless traffic_group from 1 through 6.',
    'headways': 'Minutes of clearance indexed by segment, preceding ship, then following ship. Siding, diagonal and permitted-meeting entries are zero.'
}

SOLUTION_FIELDS = {
    'visit_times': 'Entrance times in minutes from midnight, indexed by ship and then by visited portion in travel order, starting at the actual request origin.',
    'siding_waits': 'Waiting minutes indexed by ship and then by visited siding in travel order.',
    'transit_precedences': 'Binary decisions in ascending (segment, lower ship index, higher ship index) order for overlapping conflicting pairs. One selects the lower-indexed ship first and zero selects the higher-indexed ship first.'
}


def _segment(left, right, number):
    return {'left_km': left, 'right_km': right, 'kind': 'siding' if number is None else 'transit', 'passage_number': number}


def _canal(rng):
    widths = [rng.uniform(0.8, 1.6) for _ in range(12)]
    first = widths[0] / 2
    last = 98 - widths[-1] / 2
    centers = [first + (49 - first) * i / 5 for i in range(5)]
    centers += [49 + (last - 49) * i / 6 for i in range(7)]
    splits = rng.sample(range(11), 3)
    segments = []
    for i, (center, width) in enumerate(zip(centers, widths)):
        if i not in (0, 5, 11):
            center += rng.uniform(-0.5, 0.5)
        left = 0.0 if i == 0 else center - width / 2
        right = 98.0 if i == 11 else center + width / 2
        if i:
            prev = segments[-1]['right_km']
            number = rng.randint(6, 8)
            if i - 1 in splits:
                middle = (prev + left) / 2
                segments.append(_segment(prev, middle, number))
                prev = middle
                number = rng.choice([v for v in (6, 7, 8) if v != number])
            segments.append(_segment(prev, left, number))
        if i == 5:
            central = len(segments)
        segments.append(_segment(left, right, None))
    return segments, central


def _ship(rng, start, target):
    group = rng.randint(1, 6)
    return {'start_km': start, 'target_km': target, 'traffic_group': group, 'speed_kmh': 12 if group == 6 else 15, 'release_min': 0.0}


def _up(ship):
    return ship['target_km'] > ship['start_km']


def _traffic(rng, n, center):
    # At most 116 ships per heading leave room for both late trips before midnight.
    count = n + min((n + 3) // 4, 232 - n)
    base = rng.randint(300, 420) if n <= 35 else 0
    left, right = center['left_km'], center['right_km']
    inbound = []
    for side, size in enumerate([(count + 1) // 2, count // 2]):
        convoy = []
        for _ in range(size):
            west = 0.0 if rng.random() < 0.75 else rng.uniform(0, 24.5)
            east = 98.0 if rng.random() < 0.75 else rng.uniform(73.5, 98)
            convoy.append(_ship(rng, east, west) if side else _ship(rng, west, east))
        rng.shuffle(convoy)
        convoy.sort(key=lambda ship: -ship['speed_kmh'])
        origin, edge = (98.0, right) if side else (0.0, left)
        for rank, ship in enumerate(convoy):
            pace = 60 / ship['speed_kmh']
            launch = base + 4 * rank
            entry = launch + pace * abs(ship['start_km'] - origin)
            ship['release_min'] = max(0.0, entry - rng.uniform(0, 20))
            inbound.append([ship, entry, launch + pace * abs(edge - origin), rank])
    dispatch = max(row[2] for row in inbound) + 5 * (right - left) + 4
    trips = []
    for ship, entry, arrival, rank in inbound:
        pace = 60 / ship['speed_kmh']
        wait = dispatch + 4 * rank - arrival - pace * (right - left)
        finish = entry + wait + pace * abs(ship['target_km'] - ship['start_km'])
        trips.append([ship, entry, finish, wait])

    latest_entry = max(row[1] for row in trips)
    finish = max(row[2] for row in trips)
    for side in range(2):
        a = rng.uniform(1, 9)
        b = rng.uniform(12, 23) if n <= 35 else a + rng.uniform(0.25, 0.75)
        ship = _ship(rng, 98 - a, 98 - b) if side else _ship(rng, a, b)
        entry = finish + 4
        ship['release_min'] = entry
        finish = entry + 60 * (b - a) / ship['speed_kmh']
        trips.append([ship, entry, finish, 0.0])

    # All main trips enter by the window end and remain until the convoy exchange.
    earliest_window = max(base + 100.0, latest_entry - 120.0)
    window = earliest_window + rng.uniform(0, 10)
    trips = [row for row in trips if row[1] <= window + 120 and row[2] >= window]
    for _ in range(len(trips) - n):
        ups = sum(_up(row[0]) for row in trips)
        weights = []
        for ship, entry, finish, wait in trips:
            same = ups if _up(ship) else len(trips) - ups
            weight = 2 if 2 * same > len(trips) else 1
            weights.append(weight * (2 if abs(ship['target_km'] - ship['start_km']) < 75 else 1))
        removed = rng.choices(range(len(trips)), weights=weights, k=1)[0]
        trips.pop(removed)
    rng.shuffle(trips)
    return trips


def _clearance(number, ships, i, j):
    if number is None or i == j:
        return 0.0
    leader, follower = ships[i], ships[j]
    group = follower['traffic_group']
    if _up(leader) == _up(follower):
        distance = 0.6 if group <= 4 else (1.0 if group == 5 else 0.8)
    elif leader['traffic_group'] + group > number:
        distance = 0.1
    else:
        return 0.0
    return 60 * distance / follower['speed_kmh']


def _routes(data):
    routes = []
    for ship in data['ships']:
        low, high = sorted([ship['start_km'], ship['target_km']])
        route = []
        for e, seg in enumerate(data['segments']):
            a = max(low, seg['left_km'])
            b = min(high, seg['right_km'])
            if a < b:
                duration = (b - a) * (60 / ship['speed_kmh'])
                entrance, exit_km = (a, b) if _up(ship) else (b, a)
                route.append([e, entrance, exit_km, duration])
        if not _up(ship):
            route.reverse()
        routes.append(route)
    return routes


def _conflicts(data, routes):
    visits = [[] for _ in data['segments']]
    for i, route in enumerate(routes):
        pace = 60 / data['ships'][i]['speed_kmh']
        for k, (e, a, b, duration) in enumerate(route):
            if data['segments'][e]['kind'] == 'transit':
                visits[e].append([i, k, a, min(a, b), max(a, b), pace])
    for e, visitors in enumerate(visits):
        h = data['headways'][e]
        for first, second in itertools.combinations(visitors, 2):
            i, k, a, lo_i, hi_i, pace_i = first
            j, l, b, lo_j, hi_j, pace_j = second
            lo, hi = max(lo_i, lo_j), min(hi_i, hi_j)
            if lo > hi or h[i][j] == 0:
                continue
            # Passage-time differences are affine over the shared interval.
            left = abs(lo - a) * pace_i - abs(lo - b) * pace_j
            right = abs(hi - a) * pace_i - abs(hi - b) * pace_j
            forward = h[i][j] + max(left, right)
            reverse = h[j][i] - min(left, right)
            yield e, i, j, k, l, left, forward, reverse


def generate_data(seed: int, profile: dict) -> dict:
    rng = random.Random(seed)
    n = int(profile['num_ships'])
    segments, central = _canal(rng)
    trips = _traffic(rng, n, segments[central])
    ships = [row[0] for row in trips]
    headways = [[[_clearance(seg['passage_number'], ships, i, j) for j in range(n)] for i in range(n)] for seg in segments]
    data = {'num_ships': n, 'num_segments': len(segments), 'segments': segments, 'ships': ships, 'headways': headways}
    routes = _routes(data)
    witness = {}
    for i, route in enumerate(routes):
        time = trips[i][1]
        for k, (e, a, b, duration) in enumerate(route):
            witness[f'd_{i}_{k}'] = time
            wait = trips[i][3] if e == central else 0.0
            if segments[e]['kind'] == 'siding':
                witness[f'w_{i}_{e}'] = wait
            time = time + duration + wait
        witness[f'd_{i}_{len(route)}'] = time
    for e, i, j, k, l, left, forward, reverse in _conflicts(data, routes):
        gap = witness[f'd_{j}_{l}'] - witness[f'd_{i}_{k}']
        order = int(gap > left)
        assert (gap if order else -gap) >= (forward if order else reverse) - 1e-8
        witness[f'z_{e}_{i}_{j}'] = order
    data['feasibility_witness'] = witness
    return data


def build_model(data: dict) -> pyscipopt.Model:
    model = pyscipopt.Model('shipsched')
    routes = _routes(data)
    events = sum(len(route) + 1 for route in routes)
    longest = max(portion[3] for route in routes for portion in route)
    clearance = max(max(row) for table in data['headways'] for row in table)
    horizon = max(ship['release_min'] for ship in data['ships']) + events * (longest + clearance)
    d, lower, upper, objective = [], [], [], []
    for i, route in enumerate(routes):
        release = data['ships'][i]['release_min']
        prefix = [0.0]
        for e, a, b, duration in route:
            prefix.append(prefix[-1] + duration)
        total = prefix[-1]
        lower.append([release + p for p in prefix])
        upper.append([horizon - (total - p) for p in prefix])
        d.append([model.addVar(name=f'd_{i}_{k}', vtype='C', lb=lower[i][k], ub=upper[i][k]) for k in range(len(prefix))])
        for k, (e, a, b, duration) in enumerate(route):
            elapsed = d[i][k + 1] - d[i][k]
            if data['segments'][e]['kind'] == 'siding':
                wait = model.addVar(name=f'w_{i}_{e}', vtype='C', lb=0, ub=horizon - release - total)
                model.addCons(elapsed == duration + wait, name=f'dwell_{i}_{k}')
            else:
                model.addCons(elapsed == duration, name=f'sail_{i}_{k}')
        objective.append(d[i][-1] - release - total)
    for e, i, j, k, l, left, forward, reverse in _conflicts(data, routes):
        suffix = f'{e}_{i}_{j}'
        z = model.addVar(name='z_' + suffix, vtype='B', lb=0, ub=1)
        mf = max(0.0, upper[i][k] + forward - lower[j][l])
        mr = max(0.0, upper[j][l] + reverse - lower[i][k])
        model.addCons(d[j][l] - d[i][k] >= forward - mf * (1 - z), name='forward_' + suffix)
        model.addCons(d[i][k] - d[j][l] >= reverse - mr * z, name='reverse_' + suffix)
    model.setObjective(pyscipopt.quicksum(objective), 'minimize')
    return model


def solution_from_model(data, values) -> dict:
    routes = _routes(data)
    times, waits = [], []
    for i, route in enumerate(routes):
        times.append([float(values[f'd_{i}_{k}']) for k in range(len(route))])
        waits.append([float(values[f'w_{i}_{e}']) for e, a, b, duration in route if data['segments'][e]['kind'] == 'siding'])
    orders = [int(round(values[f'z_{e}_{i}_{j}'])) for e, i, j, *_ in _conflicts(data, routes)]
    return {'visit_times': times, 'siding_waits': waits, 'transit_precedences': orders}


def model_from_solution(data, solution) -> dict:
    routes = _routes(data)
    values = {}
    for i, route in enumerate(routes):
        waits = iter(solution['siding_waits'][i])
        for k, (e, a, b, duration) in enumerate(route):
            entrance = solution['visit_times'][i][k]
            values[f'd_{i}_{k}'] = entrance
            wait = 0.0
            if data['segments'][e]['kind'] == 'siding':
                wait = next(waits)
                values[f'w_{i}_{e}'] = wait
        values[f'd_{i}_{len(route)}'] = entrance + duration + wait
    for index, (e, i, j, *_) in enumerate(_conflicts(data, routes)):
        values[f'z_{e}_{i}_{j}'] = solution['transit_precedences'][index]
    return values
