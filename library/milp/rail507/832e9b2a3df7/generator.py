import math
import random
from bisect import bisect_left
from collections import deque
import numpy as np
import pyscipopt


parameter_schema = [
    {'name': 'corridors', 'type': 'integer', 'default': 4, 'minimum': 1, 'maximum': 32, 'role': 'size', 'description': 'Operated tree corridors, each contributing 128 raw tasks before single-depot filtering.'},
    {'name': 'duties_per_task', 'type': 'integer', 'default': 48, 'minimum': 2, 'maximum': 60, 'role': 'difficulty', 'description': 'Target number of distinct surviving four-task alternatives and number of network path draws per anchor.'}
]

DATA_FIELDS = {
    'stations': 'stations[i] gives station i its class (large or small) and grid coordinates x,y in travel-minute distance units.',
    'tracks': 'tracks[e] gives the two station IDs bounding undirected infrastructure segment e after inserting intermediate stops.',
    'crew_bases': 'List of distinct station IDs eligible for duty starts and finishes in the multi-depot instance.',
    'services': 'services[p] gives service p its stations in forward order, departure_phase in minutes past the hour in [forward, reverse] order, and running_time in minutes each way including stops.',
    'tasks': 'tasks[k] gives surviving task k its origin and destination station IDs, departure and arrival in minutes after midnight, rolling_stock_unit ID and service ID.',
    'connections': 'connections[a] gives directed connection a as type source with base and task IDs, transfer with previous_task and next_task IDs, or sink with task and base IDs.',
    'break_arcs': 'break_arcs[str(a)] gives the meal start and end in minutes after midnight on eligible transfer connection a.',
    'max_duty_minutes': 'Maximum minutes from the first task departure to the last task arrival in a duty.',
    'meal_break_minutes': 'Duration in minutes of the uninterrupted meal break.',
    'max_without_break_minutes': 'Maximum minutes from first departure to meal start and separately from the same meal end to last arrival.',
    'duties': 'duties[j] gives candidate duty j its base station ID and tasks as a chronological list of surviving task IDs.',
    'column_costs': 'column_costs[j] is the cost in objective units of selecting duty j once.',
    'column_task_counts': 'column_task_counts[j] is the number of distinct scheduled tasks in duty j.',
    'num_stations': 'Total number of large and small stations.',
    'num_tasks': 'Number of scheduled tasks surviving single-depot postprocessing, in tasks.',
    'num_duties': 'Number of distinct supplied candidate duties, in columns.'
}

SOLUTION_FIELDS = {
    'selected_duties': 'Binary list in candidate duty ID order, with one for each selected duty.'
}


def _large_stations(rng, count, gx, gy):
    admissible = np.zeros(gx.size, dtype=bool)
    occupied = np.zeros(gx.size, dtype=bool)
    cell = rng.randrange(gx.size)
    stations = []
    for i in range(count):
        if i:
            cells = np.flatnonzero(admissible & ~occupied)
            cell = int(cells[rng.randrange(cells.size)])
        x, y = int(gx[cell]), int(gy[cell])
        stations.append({'class': 'large', 'x': x, 'y': y})
        occupied[cell] = True
        squared = (gx - x) ** 2 + (gy - y) ** 2
        admissible |= (squared >= 100) & (squared <= 2500)
    return stations


def _orientation(a, b, c):
    return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])


def _through_station(points, edge):
    i, j = edge
    a, b = points[i], points[j]
    for k, c in enumerate(points):
        if k != i and k != j and _orientation(a, b, c) == 0:
            if (c[0] - a[0]) * (c[0] - b[0]) + (c[1] - a[1]) * (c[1] - b[1]) < 0:
                return True
    return False


def _crosses(points, first, second):
    a, b = (points[i] for i in first)
    c, d = (points[i] for i in second)
    return (_orientation(a, b, c) * _orientation(a, b, d) < 0 and
            _orientation(c, d, a) * _orientation(c, d, b) < 0)


def _network(stations):
    points = [(s['x'], s['y']) for s in stations]
    n = len(points)
    pairs = [(i, j) for i in range(n) for j in range(i + 1, n)]
    length = np.zeros((n, n))
    for i, j in pairs:
        length[i, j] = length[j, i] = math.dist(points[i], points[j])
    component = list(range(n))
    tree = []
    for i, j in sorted(pairs, key=lambda e: (length[e], e)):
        left, right = component[i], component[j]
        if left != right:
            tree.append((i, j))
            component = [left if c == right else c for c in component]
            if len(tree) == n - 1:
                break
    dist = np.full((n, n), np.inf)
    np.fill_diagonal(dist, 0)
    for i, j in tree:
        dist[i, j] = dist[j, i] = length[i, j]
    for k in range(n):
        dist = np.minimum(dist, dist[:, k, None] + dist[k, :])
    edges = tree.copy()
    candidates = [e for e in pairs if e not in tree and not _through_station(points, e)
                  and not any(_crosses(points, e, t) for t in tree)]
    while candidates:
        best = None
        best_gain = 0.0
        for i, j in candidates:
            via = dist[:, i, None] + length[i, j] + dist[j, :]
            updated = np.minimum(dist, np.minimum(via, via.T))
            gain = float((dist - updated).sum())
            if gain > best_gain + 1e-9:
                best, best_gain, best_dist = (i, j), gain, updated
        if best is None:
            break
        edges.append(best)
        dist = best_dist
        candidates = [e for e in candidates if e != best and not _crosses(points, e, best)]
    return sorted(tree), sorted(edges)


def _stops(rng, stations, edges, target, gx, gy):
    owner = np.zeros(gx.size, dtype=np.int32)
    px, py = np.zeros(gx.size), np.zeros(gx.size)
    best_num = np.zeros(gx.size, dtype=np.int64)
    best_den = np.ones(gx.size, dtype=np.int64)
    for e, (i, j) in enumerate(edges):
        a, b = stations[i], stations[j]
        dx, dy = b['x'] - a['x'], b['y'] - a['y']
        u, v = gx - a['x'], gy - a['y']
        den = dx * dx + dy * dy
        dot = u * dx + v * dy
        num = np.where(dot <= 0, den * (u*u + v*v),
                       np.where(dot >= den, den * ((u-dx)**2 + (v-dy)**2), (u*dy - v*dx)**2))
        take = np.ones(gx.size, dtype=bool) if e == 0 else num * best_den < best_num * den
        fraction = np.clip(dot[take], 0, den) / den
        px[take], py[take] = a['x'] + fraction * dx, a['y'] + fraction * dy
        owner[take], best_num[take], best_den[take] = e, num[take], den
    nearest = np.full(gx.size, np.inf)
    for s in stations:
        nearest = np.minimum(nearest, (px - s['x'])**2 + (py - s['y'])**2)
    stops = [[] for _ in edges]
    for _ in range(target):
        choices = np.flatnonzero((nearest >= 25) & (nearest <= 225))
        if not choices.size:
            break
        cell = int(choices[rng.randrange(choices.size)])
        e, x, y = int(owner[cell]), float(px[cell]), float(py[cell])
        stops[e].append(len(stations))
        stations.append({'class': 'small', 'x': x, 'y': y})
        nearest = np.minimum(nearest, (px - x)**2 + (py - y)**2)
    chains, tracks = [], []
    for e, (i, j) in enumerate(edges):
        a = stations[i]
        middle = sorted(stops[e], key=lambda k: math.hypot(stations[k]['x'] - a['x'], stations[k]['y'] - a['y']))
        chain = [i] + middle + [j]
        chains.append(chain)
        tracks.extend([[u, v] for u, v in zip(chain, chain[1:])])
    return chains, tracks


def _timetable(rng, stations, tree, edges, chains):
    services, tasks = [], []
    next_unit = 0
    for i, j in tree:
        route = chains[edges.index((i, j))]
        length = math.hypot(stations[i]['x'] - stations[j]['x'], stations[i]['y'] - stations[j]['y'])
        run = math.ceil(length) + len(route) - 2
        for quarter in range(4):
            phase = 15 * quarter + rng.randrange(15)
            p = len(services)
            services.append({'stations': route.copy(), 'departure_phase': [phase, phase], 'running_time': run})
            stock = [deque([(0, next_unit)]), deque([(0, next_unit + 1)])]
            next_unit += 2
            for hour in range(16):
                departure = 360 + 60 * hour + phase
                for direction, (origin, destination) in enumerate(((i, j), (j, i))):
                    queue = stock[direction]
                    if queue and queue[0][0] <= departure:
                        _, unit = queue.popleft()
                    else:
                        unit = next_unit
                        next_unit += 1
                    stock[1 - direction].append((departure + run + 5, unit))
                    tasks.append({'origin': origin, 'destination': destination, 'departure': departure,
                                  'arrival': departure + run, 'rolling_stock_unit': unit, 'service': p})
    return services, tasks


def _transfers(tasks, nlarge, meal):
    groups = [[] for _ in range(nlarge)]
    for k, t in enumerate(tasks):
        groups[t['origin']].append((t['departure'], k))
    for group in groups:
        group.sort()
    graph = [[] for _ in tasks]
    for k, t in enumerate(tasks):
        group = groups[t['destination']]
        arrival = t['arrival']
        for i in range(bisect_left(group, (arrival, -1)), len(group)):
            departure, j = group[i]
            gap = departure - arrival
            if gap > 120:
                break
            if gap < 10 and tasks[j]['rolling_stock_unit'] != t['rolling_stock_unit']:
                continue
            if gap >= meal + 10:
                graph[k].append([j, arrival + 5, arrival + 5 + meal])
            else:
                graph[k].append([j, None, None])
    return graph


def _tails(graph, finish, at_depot):
    # levels[h][i] is an earliest-finishing return starting at i using at most h tasks.
    levels = [[None] * len(graph)]
    for h in range(1, 12):
        paths = []
        for i, row in enumerate(graph):
            if at_depot[i]:
                paths.append([i])
                continue
            best = None
            for j, _, _ in row:
                path = levels[h - 1][j]
                if path is not None and (best is None or finish[path[-1]] < finish[best[-1]]):
                    best = path
            paths.append(None if best is None else [i] + best)
        levels.append(paths)
    return levels


def _certify_side(graph, start, finish, heads, tails, limit, side, reverse, cert):
    # A continuation is feasible for any prefix starting at or after its threshold.
    prev_need = [math.inf] * len(graph)
    prev_rest = [None] * len(graph)
    for h in range(1, 12):
        needs = [math.inf] * len(graph)
        rests = [None] * len(graph)
        for i, row in enumerate(graph):
            for j, bs, be in row:
                if prev_need[j] < needs[i]:
                    needs[i] = prev_need[j]
                    rests[i] = [j] + prev_rest[j]
                tail = tails[h][j]
                if bs is None or tail is None:
                    continue
                end = finish[tail[-1]]
                required = max(bs - side, end - limit)
                if end - be <= side and required < needs[i]:
                    needs[i] = required
                    rests[i] = tail
            head = heads[12 - h][i]
            if cert[i] is None and head is not None and start[head[-1]] >= needs[i]:
                path = head[::-1] + rests[i]
                cert[i] = path[::-1] if reverse else path
        prev_need, prev_rest = needs, rests


def _single_depot(tasks, graph, depot, limit, side):
    back = [[] for _ in tasks]
    for i, row in enumerate(graph):
        for j, bs, be in row:
            back[j].append([i, None, None] if bs is None else [i, -be, -bs])
    start = [t['departure'] for t in tasks]
    finish = [t['arrival'] for t in tasks]
    reverse_start = [-e for e in finish]
    reverse_finish = [-s for s in start]
    source = [t['origin'] == depot for t in tasks]
    sink = [t['destination'] == depot for t in tasks]
    tails = _tails(graph, finish, sink)
    heads = _tails(back, reverse_finish, source)
    cert = [None] * len(tasks)
    _certify_side(graph, start, finish, heads, tails, limit, side, False, cert)
    _certify_side(back, reverse_start, reverse_finish, tails, heads, limit, side, True, cert)
    keep = [p is not None for p in cert]
    while True:
        active = [alive and (source[i] or any(keep[j] for j, _, _ in back[i]))
                  and (sink[i] or any(keep[j] for j, _, _ in graph[i])) for i, alive in enumerate(keep)]
        if active == keep:
            return cert, keep
        keep = active


def _counterpart(tasks, graph, index):
    arcs, breaks = [], {}
    incoming = [[] for _ in tasks]
    outgoing = [[] for _ in tasks]
    meals = [{} for _ in tasks]
    for k, t in enumerate(tasks):
        arcs.append({'type': 'source', 'base': t['origin'], 'task': k})
        arcs.append({'type': 'sink', 'task': k, 'base': t['destination']})
    for old, row in enumerate(graph):
        k = index[old]
        if k < 0:
            continue
        for other, bs, be in row:
            j = index[other]
            if j < 0:
                continue
            a = len(arcs)
            arcs.append({'type': 'transfer', 'previous_task': k, 'next_task': j})
            incoming[j].append(k)
            outgoing[k].append(j)
            if bs is not None:
                breaks[str(a)] = {'start': bs, 'end': be}
                meals[k][str(j)] = breaks[str(a)]
    return arcs, breaks, incoming, outgoing, meals


def _trip(p, hour, direction):
    return 32 * p + 2 * hour + direction


def _four_tasks(anchor, triple, services, raw, index):
    p, slot = divmod(anchor, 32)
    hour, direction = divmod(slot, 2)
    forward = hour < 8
    current = anchor
    path = [index[anchor]]
    for shift in (16, 4, 1):
        service = 4 * (p // 4) + (triple // shift) % 4
        direction = 1 - direction
        pattern = services[service]
        first = 360 + pattern['departure_phase'][direction]
        if forward:
            hour = (raw[current]['arrival'] + 40 - first + 59) // 60
        else:
            hour = (raw[current]['departure'] - 40 - pattern['running_time'] - first) // 60
        if not 0 <= hour < 16:
            return None
        current = _trip(service, hour, direction)
        if index[current] < 0:
            return None
        path.append(index[current])
    return path if forward else path[::-1]


def _extend(rng, anchor, incoming, outgoing, tasks, limit):
    path = [anchor]
    pos = 0
    while len(path) < 12:
        first, last = tasks[path[0]], tasks[path[-1]]
        before = [k for k in incoming[path[0]] if last['arrival'] - tasks[k]['departure'] <= limit]
        after = [k for k in outgoing[path[-1]] if tasks[k]['arrival'] - first['departure'] <= limit]
        total = len(before) + len(after)
        if not total:
            break
        choice = rng.randrange(total)
        if choice < len(before):
            path.insert(0, before[choice])
            pos += 1
        else:
            path.append(after[choice - len(before)])
    return path, pos


def _intervals(path, pos, tasks, meals, limit, side):
    breaks = [meals[u].get(str(v)) for u, v in zip(path, path[1:])]
    options = []
    for left in range(pos + 1):
        first = tasks[path[left]]
        latest_end = None
        for right in range(left + 1, len(path)):
            last = tasks[path[right]]
            if right - left + 1 > 12 or last['arrival'] - first['departure'] > limit:
                break
            meal = breaks[right - 1]
            if meal is not None and meal['start'] - first['departure'] <= side:
                latest_end = meal['end']
            if (right >= pos and last['destination'] == first['origin'] and latest_end is not None
                    and last['arrival'] - latest_end <= side):
                options.append((left, right))
    return options


def generate_data(seed: int, profile: dict) -> dict:
    rng = random.Random(seed)
    corridors = int(profile['corridors'])
    draws = int(profile['duties_per_task'])
    grid = np.arange(500 * 500, dtype=np.int64)
    gx, gy = grid // 500, grid % 500
    nlarge = corridors + 1
    stations = _large_stations(rng, nlarge, gx, gy)
    tree, edges = _network(stations)
    degree = [0] * nlarge
    for i, j in edges:
        degree[i] += 1
        degree[j] += 1
    depot = degree.index(max(degree))
    chains, tracks = _stops(rng, stations, edges, corridors, gx, gy)
    services, raw = _timetable(rng, stations, tree, edges, chains)
    limit, meal, side = 570, 30, 330
    graph = _transfers(raw, nlarge, meal)
    cert, keep = _single_depot(raw, graph, depot, limit, side)
    surviving = [i for i, alive in enumerate(keep) if alive]
    tasks = [raw[i] for i in surviving]
    index = [-1] * len(raw)
    for k, old in enumerate(surviving):
        index[old] = k
    bases = list(range(nlarge))
    arcs, breaks, incoming, outgoing, meals = _counterpart(tasks, graph, index)
    duties, seen = [], set()

    def store(path):
        key = tuple(path)
        if key not in seen:
            seen.add(key)
            duties.append({'base': tasks[path[0]]['origin'], 'tasks': path})

    covered = set()
    for old in surviving:
        p, slot = divmod(old, 32)
        hour, direction = divmod(slot, 2)
        if hour % 4 < 2:
            partner = index[_trip(p, hour + 2, 1 - direction)]
            if partner >= 0:
                path = [index[old], partner]
                store(path)
                covered.update(path)
    for k, old in enumerate(surviving):
        if k not in covered:
            path = [index[i] for i in cert[old]]
            store(path)
            covered.update(path)
    planted = len(duties)
    for k, old in enumerate(surviving):
        alternatives = []
        for triple in range(64):
            path = _four_tasks(old, triple, services, raw, index)
            if path is not None:
                alternatives.append(path)
        for path in rng.sample(alternatives, min(draws, len(alternatives))):
            store(path)
        for _ in range(draws):
            path, pos = _extend(rng, k, incoming, outgoing, tasks, limit)
            options = _intervals(path, pos, tasks, meals, limit, side)
            if options:
                left, right = rng.choice(options)
                store(path[left:right + 1])
    counts = [len(set(d['tasks'])) for d in duties]
    costs = [2] * len(duties)

    def idle_per_task(j):
        path = duties[j]['tasks']
        idle = sum(tasks[v]['departure'] - tasks[u]['arrival'] for u, v in zip(path, path[1:]))
        return idle / counts[j], j

    eligible = sorted((j for j, count in enumerate(counts) if count >= 4), key=idle_per_task)
    for j in eligible[:round(len(duties) * 3593 / 63009)]:
        costs[j] = 1
    return {'stations': stations, 'tracks': tracks, 'crew_bases': bases, 'services': services,
            'tasks': tasks, 'connections': arcs, 'break_arcs': breaks, 'max_duty_minutes': limit,
            'meal_break_minutes': meal, 'max_without_break_minutes': side, 'duties': duties,
            'column_costs': costs, 'column_task_counts': counts, 'num_stations': len(stations),
            'num_tasks': len(tasks), 'num_duties': len(duties),
            'feasibility_witness': {f'x_{j}': int(j < planted) for j in range(len(duties))}}


def build_model(data: dict) -> pyscipopt.Model:
    model = pyscipopt.Model('railway')
    x = [model.addVar(name=f'x_{j}', vtype='B', lb=0, ub=1) for j in range(data['num_duties'])]
    rows = [[] for _ in range(data['num_tasks'])]
    for j, duty in enumerate(data['duties']):
        for k in duty['tasks']:
            rows[k].append(x[j])
    for k, terms in enumerate(rows):
        if terms:
            model.addCons(pyscipopt.quicksum(terms) >= 1, name=f'cover_{k}')
        else:
            raise ValueError(f'Task {k} has no supplied duty')
    model.setObjective(pyscipopt.quicksum(c * var for c, var in zip(data['column_costs'], x)), 'minimize')
    return model


def solution_from_model(data, values) -> dict:
    return {'selected_duties': [int(round(values[f'x_{j}'])) for j in range(data['num_duties'])]}


def model_from_solution(data, solution) -> dict:
    return {f'x_{j}': solution['selected_duties'][j] for j in range(data['num_duties'])}
