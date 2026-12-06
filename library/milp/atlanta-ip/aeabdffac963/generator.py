import heapq
import math
import random
import pyscipopt


parameter_schema = [
    {'name': 'metro_sites', 'type': 'integer', 'minimum': 0, 'maximum': 40, 'default': 5, 'role': 'size', 'description': 'Number of metro sites in addition to the eight regional hubs.'},
    {'name': 'hop_allowance', 'type': 'integer', 'minimum': 0, 'maximum': 6, 'default': 1, 'role': 'difficulty', 'description': 'Additional hops permitted beyond each planted route, up to the simple-path bound.'}
]

DATA_FIELDS = {
    'nodes': 'nodes[v] contains integer id v, regional hub id hub, angle in radians, radius in km, xy coordinates [east,north] in km, and dimensionless sending and receiving activities. Nodes 0 through 7 are hubs.',
    'network_topology': 'network_topology[e] contains link_endpoints [u,v] and Boolean on_ring. Arc 2e runs from u to v and arc 2e+1 from v to u.',
    'traffic_data': 'traffic_data[d] contains demand_endpoints [source,destination] and positive demand_volumes in traffic units per unit time.',
    'capacity_options': 'capacity_options[e][k] is the rate available separately in each direction of link e with option k, in traffic units per unit time.',
    'installation_costs': 'installation_costs[e][k] is the one-time cost in monetary units for option k on link e, covering both directions.',
    'operating_states': 'operating_states[o] is the failed node id, or null for normal service.',
    'hop_limits': 'hop_limits[o][d] is the maximum link count for demand d in state o, or null if an endpoint has failed.'
}

SOLUTION_FIELDS = {
    'capacity_option_selected': 'capacity_option_selected[e][k] is one when option k is installed on physical link e and zero otherwise.',
    'routing_weights': 'routing_weights[a] is the integer OSPF weight shared by all states on directed arc a, or null for an uninstalled link.',
    'routing_paths': 'routing_paths[o][d] lists the arc ids with use one in traversal order for demand d in state o. All other arcs have use zero. A failed-endpoint demand has a null entry.'
}

W = 65535
KNOTS = [[0, 28], [5, 47], [15, 55], [25, 65], [40, 92], [55, 147], [75, 256], [90, 998], [95, 3792], [100, 8000]]


def _distance(nodes, u, v):
    if u < 8 and v < 8:
        # Equal hub separations have identical chord lengths by construction.
        gap = abs(u - v)
        return 1000 * math.sin(math.pi * min(gap, 8 - gap) / 8)
    return math.dist(nodes[u]['xy'], nodes[v]['xy'])


def _geography(rng, metro):
    n = 8 + metro
    nodes = []
    for v in range(n):
        hub = v if v < 8 else rng.randrange(8)
        angle = hub * math.tau / 8
        radius = 500.0
        low, high = 2.0, 5.0
        if v >= 8:
            angle = (angle + rng.uniform(-0.20, 0.20)) % math.tau
            radius = rng.uniform(460, 540)
            low, high = 0.5, 2.0
        nodes.append({'id': v, 'hub': hub, 'angle': angle, 'radius': radius,
                      'xy': [radius * math.cos(angle), radius * math.sin(angle)],
                      'sending': rng.uniform(low, high), 'receiving': rng.uniform(low, high)})
    order = sorted(range(n), key=lambda v: (nodes[v]['angle'], v))
    links = []
    ring = set()
    for i, u in enumerate(order):
        v = order[(i + 1) % n]
        ends = sorted([u, v])
        links.append({'link_endpoints': ends, 'on_ring': True})
        ring.add(ends[0] * n + ends[1])
    candidates = [[u, v] for u in range(n) for v in range(u + 1, n) if u * n + v not in ring]
    candidates.sort(key=lambda uv: (uv[1] >= 8, _distance(nodes, *uv), uv[0], uv[1]))
    for ends in candidates[:22 * n // 15 - n]:
        links.append({'link_endpoints': ends, 'on_ring': False})
    return nodes, links


def _traffic(nodes):
    n = len(nodes)
    pairs = [[u, v] for u in range(n) for v in range(n) if u != v]
    scores = [nodes[u]['sending'] * nodes[v]['receiving'] / (1 + _distance(nodes, u, v) / 500) for u, v in pairs]
    order = sorted(range(len(pairs)), key=lambda d: (scores[d], pairs[d]))
    demands = [{'demand_endpoints': ends, 'demand_volumes': 0.0} for ends in pairs]
    scale = len(order) - 1
    j = 0
    for rank, d in enumerate(order):
        pos = 100 * rank
        while pos > KNOTS[j + 1][0] * scale:
            j += 1
        x, lo = KNOTS[j]
        z, hi = KNOTS[j + 1]
        width = (z - x) * scale
        milli = round((lo * width + (hi - lo) * (pos - x * scale)) / width)
        demands[d]['demand_volumes'] = milli / 1000
    return demands


def _arcs(data):
    arcs = []
    for link in data['network_topology']:
        u, v = link['link_endpoints']
        arcs.extend([[u, v], [v, u]])
    return arcs


def _blocks(data, arcs, failed):
    n = len(data['nodes'])
    groups = [[] for _ in range(n)]
    for d, rec in enumerate(data['traffic_data']):
        s, t = rec['demand_endpoints']
        if s != failed and t != failed:
            groups[t].append(d)
    live = [a for a, ends in enumerate(arcs) if failed not in ends]
    for t, ds in enumerate(groups):
        if ds:
            yield t, ds, [a for a in live if arcs[a][0] != t]


def _next_arcs(n, arcs, active, weights, t):
    incoming = [[] for _ in range(n)]
    for a in active:
        incoming[arcs[a][1]].append(a)
    dist = [math.inf] * n
    dist[t] = 0
    step = [-1] * n
    queue = [(0, t)]
    while queue:
        length, v = heapq.heappop(queue)
        if length == dist[v]:
            for a in incoming[v]:
                u = arcs[a][0]
                trial = length + weights[a]
                if trial < dist[u]:
                    dist[u] = trial
                    step[u] = a
                    heapq.heappush(queue, (trial, u))
    return step


def _path(arcs, step, s, t):
    path = []
    u = s
    for _ in range(len(step)):
        if u == t:
            return path
        a = step[u]
        if a < 0:
            break
        path.append(a)
        u = arcs[a][1]
    raise ValueError('Forwarding decisions do not reach the destination')


def generate_data(seed: int, profile: dict) -> dict:
    rng = random.Random(seed)
    metro = int(profile['metro_sites'])
    allowance = int(profile['hop_allowance'])
    nodes, links = _geography(rng, metro)
    n = len(nodes)
    demands = _traffic(nodes)
    states = [None] + list(range(n))
    data = {'nodes': nodes, 'network_topology': links, 'traffic_data': demands, 'operating_states': states}
    arcs = _arcs(data)
    weights = []
    witness = {}
    for a in range(len(arcs)):
        e = a // 2
        weight = n + 2
        if links[e]['on_ring']:
            weight = 1 + int(n % 2 == 0 and e == 0)
        weights.append(weight)
        witness[f'w_{a}'] = weight
    limits = []
    peak = 0
    for o, failed in enumerate(states):
        m = n - int(failed is not None)
        row = [None] * len(demands)
        loads = [0] * len(arcs)
        for t, ds, active in _blocks(data, arcs, failed):
            step = _next_arcs(n, arcs, active, weights, t)
            used = set()
            for d in ds:
                s = demands[d]['demand_endpoints'][0]
                path = _path(arcs, step, s, t)
                row[d] = min(m - 1, len(path) + allowance)
                milli = round(1000 * demands[d]['demand_volumes'])
                used.update(path)
                for a in path:
                    loads[a] += milli
            for a in active:
                witness[f'b_{o}_{t}_{a}'] = int(a in used)
        peak = max(peak, max(loads))
        limits.append(row)
    base = (peak + 63) // 64
    options = [[base * factor / 1000 for factor in [2, 4, 8, 16, 32, 64]] for _ in links]
    for e, menu in enumerate(options):
        for k in range(len(menu)):
            witness[f'y_{e}_{k}'] = int(k == len(menu) - 1)
    data.update({'capacity_options': options, 'installation_costs': [[1, 2, 3, 5, 9, 17] for _ in links],
                 'hop_limits': limits, 'feasibility_witness': witness})
    return data


def build_model(data: dict) -> pyscipopt.Model:
    model = pyscipopt.Model('backbone')
    qs = pyscipopt.quicksum
    arcs = _arcs(data)
    n = len(data['nodes'])
    demands = data['traffic_data']
    installed, capacity, cost = [], [], []
    for e, menu in enumerate(data['capacity_options']):
        y = [model.addVar(name=f'y_{e}_{k}', vtype='B', lb=0, ub=1) for k in range(len(menu))]
        installed.append(qs(y))
        capacity.append(qs(size * var for size, var in zip(menu, y)))
        cost.extend(price * var for price, var in zip(data['installation_costs'][e], y))
        model.addCons(installed[e] <= 1, name=f'installation_{e}')
    w = [model.addVar(name=f'w_{a}', vtype='I', lb=1, ub=W) for a in range(len(arcs))]
    for o, failed in enumerate(data['operating_states']):
        vertices = [v for v in range(n) if v != failed]
        m = len(vertices)
        bound = (m - 1) * W
        loads = [[] for _ in arcs]
        for t, ds, active in _blocks(data, arcs, failed):
            supply = [0.0] * n
            upper = [m - 1] * n
            upper[t] = 0
            rates = []
            for d in ds:
                s = demands[d]['demand_endpoints'][0]
                rate = demands[d]['demand_volumes']
                supply[s] += rate
                rates.append(rate)
                upper[s] = min(upper[s], data['hop_limits'][o][d])
            total = math.fsum(rates)
            least = min(rates)
            supply[t] = -total
            p, h, b, f = {}, {}, {}, {}
            outgoing = [[] for _ in range(n)]
            net = [[] for _ in range(n)]
            tag = f'{o}_{t}'
            for v in vertices:
                p[v] = model.addVar(name=f'p_{tag}_{v}', vtype='C', lb=0, ub=0 if v == t else bound)
                h[v] = model.addVar(name=f'h_{tag}_{v}', vtype='C', lb=0, ub=upper[v])
            for a in active:
                u, v = arcs[a]
                b[a] = model.addVar(name=f'b_{tag}_{a}', vtype='B', lb=0, ub=1)
                f[a] = model.addVar(name=f'f_{tag}_{a}', vtype='C', lb=0, ub=total)
                outgoing[u].append(b[a])
                net[u].append(f[a])
                net[v].append(-f[a])
                loads[a].append(f[a])
                model.addCons(f[a] <= total * b[a], name=f'activation_{tag}_{a}')
                model.addCons(f[a] >= least * b[a], name=f'usage_{tag}_{a}')
            forwarding = {}
            for v in vertices:
                if outgoing[v]:
                    forwarding[v] = qs(outgoing[v])
                    model.addCons(forwarding[v] <= 1, name=f'forwarding_{tag}_{v}')
                if net[v]:
                    model.addCons(qs(net[v]) == supply[v], name=f'balance_{tag}_{v}')
            for a in active:
                u, v = arcs[a]
                delta = p[u] - p[v]
                gap = forwarding[u] - b[a]
                model.addCons(delta <= w[a] - gap + (bound + 1) * (1 - installed[a // 2]), name=f'metric_{tag}_{a}')
                model.addCons(delta >= w[a] - (bound + W) * (1 - b[a]), name=f'distance_{tag}_{a}')
                model.addCons(h[u] - h[v] >= 1 - m * (1 - b[a]), name=f'hops_{tag}_{a}')
        for a, terms in enumerate(loads):
            if terms:
                model.addCons(qs(terms) <= capacity[a // 2], name=f'capacity_{o}_{a}')
    model.setObjective(qs(cost), 'minimize')
    return model


def solution_from_model(data, values) -> dict:
    arcs = _arcs(data)
    demands = data['traffic_data']
    selected = [[round(values[f'y_{e}_{k}']) for k in range(len(menu))] for e, menu in enumerate(data['capacity_options'])]
    weights = [round(values[f'w_{a}']) if any(selected[a // 2]) else None for a in range(len(arcs))]
    paths = []
    for o, failed in enumerate(data['operating_states']):
        row = [None] * len(demands)
        for t, ds, active in _blocks(data, arcs, failed):
            step = [-1] * len(data['nodes'])
            for a in active:
                if values[f'b_{o}_{t}_{a}'] > 0.5:
                    step[arcs[a][0]] = a
            for d in ds:
                row[d] = _path(arcs, step, demands[d]['demand_endpoints'][0], t)
        paths.append(row)
    return {'capacity_option_selected': selected, 'routing_weights': weights, 'routing_paths': paths}


def model_from_solution(data, solution) -> dict:
    values = {}
    arcs = _arcs(data)
    for e, row in enumerate(solution['capacity_option_selected']):
        for k, choice in enumerate(row):
            values[f'y_{e}_{k}'] = choice
    for a, weight in enumerate(solution['routing_weights']):
        values[f'w_{a}'] = 1 if weight is None else weight
    for o, failed in enumerate(data['operating_states']):
        for t, ds, active in _blocks(data, arcs, failed):
            flow = [0.0] * len(arcs)
            for d in ds:
                rate = data['traffic_data'][d]['demand_volumes']
                for a in solution['routing_paths'][o][d]:
                    flow[a] += rate
            for a in active:
                values[f'b_{o}_{t}_{a}'] = int(flow[a] > 0)
                values[f'f_{o}_{t}_{a}'] = flow[a]
    return values
