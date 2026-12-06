import math
import random
import pyscipopt


parameter_schema = [
    {'name': 'sites', 'type': 'integer', 'default': 6, 'minimum': 3, 'maximum': 48, 'role': 'size', 'description': 'Number of optical sites.'},
    {'name': 'requests', 'type': 'integer', 'default': 30, 'minimum': 2, 'maximum': 240, 'role': 'size', 'description': 'Number of demand occurrences.'},
    {'name': 'width_cap', 'type': 'integer', 'default': 3, 'minimum': 3, 'maximum': 9, 'role': 'data', 'description': 'Largest width in the traffic alphabet, in slots.'},
    {'name': 'headroom_percent', 'type': 'integer', 'default': 100, 'minimum': 0, 'maximum': 100, 'role': 'difficulty', 'description': 'Percentage of the gap from the planted peak to the scaled reference spectrum supplied as spare slots.'}
]

DATA_FIELDS = {
    'num_nodes': 'Number of optical sites, numbered from 1 through num_nodes.',
    'node_xy_km': 'Entry v-1 gives the [east, north] coordinates of site v in kilometers.',
    'num_edges': 'Number of physical fibers, numbered from 1 through num_edges and counted separately for parallel fibers.',
    'edge_endpoints': 'Entry e-1 gives the two site identifiers of undirected fiber e. Direction 0 follows their stored order.',
    'edge_length_km': 'Entry e-1 gives the physical length of fiber e in kilometers.',
    'num_slots': 'Number of frequency slots on each fiber, with positions numbered from 1 through num_slots.',
    'num_demands': 'Number of individually numbered traffic demand occurrences, starting at 1.',
    'demand_endpoints': 'Entry k-1 gives the ordered [origin, destination] site identifiers of demand k.',
    'requested_slots': 'Entry k-1 gives the channel width of demand k in consecutive frequency slots.',
    'transmission_reach_km': 'Entry k-1 gives the maximum total route length of demand k in kilometers.'
}

SOLUTION_FIELDS = {
    'route_edges': 'Entry [k-1][e-1] is 1 if the path of demand k uses physical fiber e and 0 otherwise.',
    'first_slot': 'Entry k-1 gives the one-based first occupied slot of demand k on every fiber of its path.'
}


def _graph(n, edges, lengths):
    adjacency = [[] for _ in range(n + 1)]
    distance = [[math.inf] * (n + 1) for _ in range(n + 1)]
    for v in range(1, n + 1):
        distance[v][v] = 0
    for e, (u, v) in enumerate(edges, 1):
        adjacency[u].append([e, v])
        adjacency[v].append([e, u])
        length = min(distance[u][v], lengths[e - 1])
        distance[u][v] = distance[v][u] = length
    for mid in range(1, n + 1):
        via = distance[mid]
        for row in distance[1:]:
            prefix = row[mid]
            if prefix < math.inf:
                for v in range(1, n + 1):
                    row[v] = min(row[v], prefix + via[v])
    return adjacency, distance


def _eligible(data, distance, k):
    origin, dest = data['demand_endpoints'][k - 1]
    reach = data['transmission_reach_km'][k - 1]
    for e, ends in enumerate(data['edge_endpoints'], 1):
        length = data['edge_length_km'][e - 1]
        for a in range(2):
            u, v = ends[a], ends[1 - a]
            if distance[origin][u] + length + distance[v][dest] <= reach:
                yield e, a, u, v


def _starts(data, k):
    return range(1, data['num_slots'] - data['requested_slots'][k - 1] + 2)


def generate_data(seed: int, profile: dict) -> dict:
    rng = random.Random(seed)
    n = int(profile['sites'])
    count = int(profile['requests'])
    cap = int(profile['width_cap'])
    headroom = int(profile['headroom_percent'])
    xy = [[90 * (i // 2) + rng.randint(-8, 8), 70 * (1 - i % 2) + rng.randint(-8, 8)] for i in range(n)]
    edges = []
    for north in range(1, n, 2):
        edges.append([north, north + 1])
        if north + 3 <= n:
            edges.extend([[north, north + 2], [north + 1, north + 3]])
            side = rng.randrange(2)
            edges.append([north + side, north + 3 - side])
    if n % 2:
        edges.extend([[n - 2, n], [n - 1, n]])
    lengths = [round(math.dist(xy[u - 1], xy[v - 1])) for u, v in edges]
    adjacency, distance = _graph(n, edges, lengths)
    nodes = list(range(1, n + 1))
    degrees = [len(adjacency[u]) for u in nodes]
    nearby = []
    for u in nodes:
        region = {u}
        for _ in range(3):
            region = region.union(v for site in region for _, v in adjacency[site])
        nearby.append(sorted(region - {u}))
    widths = []
    for offset in range(0, count, cap):
        batch = list(range(1, cap + 1))
        rng.shuffle(batch)
        widths.extend(batch[:count - offset])
    endpoints, reaches, paths, starts = [], [], [], []
    occupied = [set() for _ in edges]
    for width in widths:
        origin = rng.choices(nodes, weights=degrees, k=1)[0]
        choices = nearby[origin - 1]
        dest = rng.choices(choices, weights=[degrees[v - 1] for v in choices], k=1)[0]
        endpoints.append([origin, dest])
        path = []
        u = origin
        while u != dest:
            e, v = next((e, v) for e, v in adjacency[u] if lengths[e - 1] + distance[v][dest] == distance[u][dest])
            path.append(e)
            u = v
        paths.append(path)
        reaches.append(distance[origin][dest] + rng.randint(40, 160))
        busy = set().union(*(occupied[e - 1] for e in path))
        start = 1
        for slot in sorted(busy):
            if slot >= start + width:
                break
            start = slot + 1
        starts.append(start)
        for e in path:
            occupied[e - 1].update(range(start, start + width))
    peak = max(s + w - 1 for s, w in zip(starts, widths))
    benchmark = (80 * count + 29) // 30
    slots = peak + (headroom * max(0, benchmark - peak) + 99) // 100
    data = {'num_nodes': n, 'node_xy_km': xy, 'num_edges': len(edges), 'edge_endpoints': edges,
            'edge_length_km': lengths, 'num_slots': slots, 'num_demands': count,
            'demand_endpoints': endpoints, 'requested_slots': widths, 'transmission_reach_km': reaches}
    data['feasibility_witness'] = _encode(data, distance, paths, starts)
    return data


def build_model(data: dict) -> pyscipopt.Model:
    model = pyscipopt.Model('RSA')
    total = pyscipopt.quicksum
    n, slots = data['num_nodes'], data['num_slots']
    _, distance = _graph(n, data['edge_endpoints'], data['edge_length_km'])
    demands = range(1, data['num_demands'] + 1)
    peak = model.addVar(name='p', vtype='I', lb=1, ub=slots)
    first, last, used, markers = {}, {}, {}, []
    for k in demands:
        origin, dest = data['demand_endpoints'][k - 1]
        ranks = {v: model.addVar(name=f'r_{k}_{v}', vtype='C', lb=0, ub=0 if v == origin else n - 1) for v in range(1, n + 1)}
        net = [[] for _ in range(n + 1)]
        directions = {}
        for e, a, u, v in _eligible(data, distance, k):
            x = model.addVar(name=f'x_{k}_{e}_{a}', vtype='B', lb=0, ub=1)
            directions.setdefault(e, []).append(x)
            net[u].append(x)
            net[v].append(-x)
            model.addCons(ranks[v] >= ranks[u] + 1 - n * (1 - x), name=f'order_{k}_{e}_{a}')
        for v in ranks:
            rhs = int(v == origin) - int(v == dest)
            if net[v]:
                model.addCons(total(net[v]) == rhs, name=f'balance_{k}_{v}')
            elif rhs:
                model.addCons(ranks[origin] == rhs, name=f'balance_{k}_{v}')
        used[k] = {e: total(xs) for e, xs in directions.items()}
        length_terms = [data['edge_length_km'][e - 1] * use for e, use in used[k].items()]
        if length_terms:
            model.addCons(total(length_terms) <= data['transmission_reach_km'][k - 1], name=f'reach_{k}')
        z = [model.addVar(name=f'z_{k}_{s}', vtype='B', lb=0, ub=1) for s in _starts(data, k)]
        first[k] = model.addVar(name=f'f_{k}', vtype='C', lb=1, ub=slots)
        if z:
            model.addCons(total(z) == 1, name=f'channel_{k}')
            model.addCons(first[k] == total(s * var for s, var in enumerate(z, 1)), name=f'firstlink_{k}')
        else:
            model.addCons(ranks[origin] == 1, name=f'channel_{k}')
        last[k] = first[k] + data['requested_slots'][k - 1] - 1
        marker = model.addVar(name=f'm_{k}', vtype='B', lb=0, ub=1)
        markers.append(marker)
        model.addCons(peak >= last[k], name=f'peak_{k}')
        model.addCons(peak <= last[k] + slots * (1 - marker), name=f'attain_{k}')
    model.addCons(total(markers) == 1, name='designate')
    for k in demands:
        for h in range(k + 1, data['num_demands'] + 1):
            b = model.addVar(name=f'b_{k}_{h}', vtype='B', lb=0, ub=1)
            for e in sorted(used[k].keys() & used[h].keys()):
                idle = 2 - used[k][e] - used[h][e]
                model.addCons(last[k] + 1 <= first[h] + slots * (idle + 1 - b), name=f'before_{k}_{h}_{e}')
                model.addCons(last[h] + 1 <= first[k] + slots * (idle + b), name=f'after_{k}_{h}_{e}')
    model.setObjective(peak, 'minimize')
    return model


def _encode(data, distance, paths, starts):
    ends = [s + w - 1 for s, w in zip(starts, data['requested_slots'])]
    peak = max(ends)
    designated = ends.index(peak) + 1
    values = {'p': peak}
    for k, path in enumerate(paths, 1):
        u = data['demand_endpoints'][k - 1][0]
        for v in range(1, data['num_nodes'] + 1):
            values[f'r_{k}_{v}'] = 0
        for e, a, _, _ in _eligible(data, distance, k):
            values[f'x_{k}_{e}_{a}'] = 0
        for depth, e in enumerate(path, 1):
            pair = data['edge_endpoints'][e - 1]
            a = pair.index(u)
            name = f'x_{k}_{e}_{a}'
            if name not in values:
                raise ValueError('Route contains a traversal outside the transmission reach.')
            values[name] = 1
            u = pair[1 - a]
            values[f'r_{k}_{u}'] = depth
        start = starts[k - 1]
        for s in _starts(data, k):
            values[f'z_{k}_{s}'] = int(s == start)
        values[f'f_{k}'] = start
        values[f'm_{k}'] = int(k == designated)
        for h in range(k + 1, data['num_demands'] + 1):
            values[f'b_{k}_{h}'] = int(start <= starts[h - 1])
    return values


def model_from_solution(data, solution) -> dict:
    adjacency, distance = _graph(data['num_nodes'], data['edge_endpoints'], data['edge_length_km'])
    paths = []
    for k, (origin, dest) in enumerate(data['demand_endpoints']):
        remaining = {e for e, flag in enumerate(solution['route_edges'][k], 1) if flag}
        path, seen = [], {origin}
        u = origin
        while u != dest:
            options = [(e, v) for e, v in adjacency[u] if e in remaining]
            if len(options) != 1 or options[0][1] in seen:
                raise ValueError('Selected fibers must form one simple origin-to-destination path.')
            e, u = options[0]
            remaining.remove(e)
            path.append(e)
            seen.add(u)
        if remaining:
            raise ValueError('Selected fibers extend beyond the demand path.')
        paths.append(path)
    return _encode(data, distance, paths, solution['first_slot'])


def solution_from_model(data, values) -> dict:
    routes, starts = [], []
    for k in range(1, data['num_demands'] + 1):
        row = []
        for e in range(1, data['num_edges'] + 1):
            use = sum(values.get(f'x_{k}_{e}_{a}', 0) for a in range(2))
            row.append(int(use > 0.5))
        routes.append(row)
        starts.append(next(s for s in _starts(data, k) if values[f'z_{k}_{s}'] > 0.5))
    return {'route_edges': routes, 'first_slot': starts}
