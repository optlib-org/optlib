import heapq
import math
import random
from pyscipopt import Model, quicksum


parameter_schema = {
    'num_nodes': {'type': 'integer', 'default': 40, 'minimum': 8, 'maximum': 320, 'role': 'size'},
    'center_sink': {'type': 'boolean', 'default': True, 'role': 'data'},
    'high_demand': {'type': 'boolean', 'default': False, 'role': 'difficulty'},
    'full_catalog': {'type': 'boolean', 'default': True, 'role': 'data'}
}

DATA_FIELDS = {
    'num_nodes': 'Number of physical network sites, with node IDs from zero through num_nodes minus one.',
    'node_coordinates': 'Synthetic site positions in network length units, indexed by node ID and then by coordinate in x, y order.',
    'target_degrees': 'Synthetic target count of incident physical links, indexed by node ID.',
    'edges': 'Undirected physical links in lexicographic edge-ID order, each given as node IDs [u, v] with u < v.',
    'edge_lengths': 'Euclidean physical link length in network length units, indexed by edge ID.',
    'sink_node': 'Node ID of the switching center receiving all source traffic.',
    'source_nodes': 'Traffic-originating node IDs in ascending order, excluding the switching center.',
    'source_demands': 'Originating bandwidth in integer units, indexed by position in source_nodes.',
    'cable_types': 'Available Berger catalog IDs in ascending order, indexed by position in the selected catalog.',
    'cable_capacities': 'Bandwidth units per installed cable, indexed by position in cable_types.',
    'cable_unit_costs': 'Installation cost in generic cost units per cable per network length unit, indexed by position in cable_types.'
}

SOLUTION_FIELDS = {
    'cables_installed': 'Nonnegative integer cable counts, indexed by edge ID and then by position in cable_types.',
    'traffic_flow': 'Nonnegative traffic in bandwidth units, indexed by edge ID and direction. On [u, v], direction 0 goes from u to v and direction 1 from v to u.'
}

FLOW_TOLERANCE = 1e-6


def _draw_network(rng, n, side):
    points = [[rng.uniform(0, side), rng.uniform(0, side)] for _ in range(n)]
    targets = rng.choices([1, 2, 3, 4, 5, 6], weights=[1, 1, 2, 2, 2, 2], k=n)
    if len({tuple(point) for point in points}) != n:
        return None

    nearby = [[] for _ in range(n)]
    for u in range(n):
        for v in range(u + 1, n):
            length = math.dist(points[u], points[v])
            if length <= 15:
                nearby[u].append((length, v))
                nearby[v].append((length, u))

    linked = [set() for _ in range(n)]
    for u in range(n):
        for _, v in sorted(nearby[u]):
            if len(linked[u]) >= targets[u]:
                break
            if v not in linked[u]:
                linked[u].add(v)
                linked[v].add(u)

    edge_count = sum(len(row) for row in linked) // 2
    if not 2 * (n - 1) <= edge_count <= n * (n - 1) // 4:
        return None
    seen = {0}
    order = [0]
    for u in order:
        for v in linked[u]:
            if v not in seen:
                seen.add(v)
                order.append(v)
    if len(seen) != n:
        return None

    edges = [[u, v] for u in range(n) for v in sorted(linked[u]) if u < v]
    lengths = [math.dist(points[u], points[v]) for u, v in edges]
    return points, targets, edges, lengths


def _eccentricity(adj, start):
    dist = [math.inf] * len(adj)
    dist[start] = 0.0
    queue = [(0.0, start)]
    while queue:
        current, u = heapq.heappop(queue)
        if current != dist[u]:
            continue
        for v, _, length in adj[u]:
            candidate = current + length
            if candidate < dist[v]:
                dist[v] = candidate
                heapq.heappush(queue, (candidate, v))
    return max(dist)


def _local_demands(data):
    demand = [0] * data['num_nodes']
    for v, amount in zip(data['source_nodes'], data['source_demands']):
        demand[v] = amount
    return demand


def _witness(data, adj):
    sink = data['sink_node']
    parent = [-1] * len(adj)
    parent_edge = [-1] * len(adj)
    parent[sink] = sink
    order = [sink]
    for u in order:
        for v, e, _ in adj[u]:
            if parent[v] == -1:
                parent[v] = u
                parent_edge[v] = e
                order.append(v)

    counts = [[0] * len(data['cable_types']) for _ in data['edges']]
    flows = [[0, 0] for _ in data['edges']]
    load = _local_demands(data)
    capacity = data['cable_capacities'][0]
    for v in reversed(order[1:]):
        e = parent_edge[v]
        direction = 0 if data['edges'][e][0] == v else 1
        flows[e][direction] = load[v]
        counts[e][0] = (load[v] + capacity - 1) // capacity
        load[parent[v]] += load[v]
    return model_from_solution(data, {'cables_installed': counts, 'traffic_flow': flows})


def generate_data(seed: int, profile: dict) -> dict:
    rng = random.Random(seed)
    n = int(profile['num_nodes'])
    side = n + 10 if n <= 40 else 50 * math.sqrt(n / 40)
    network = _draw_network(rng, n, side)
    while network is None:
        network = _draw_network(rng, n, side)
    points, targets, edges, lengths = network
    adj = [[] for _ in range(n)]
    # Lexicographic edge order visits each site's neighbors in ascending ID order.
    for e, (u, v) in enumerate(edges):
        adj[u].append((v, e, lengths[e]))
        adj[v].append((u, e, lengths[e]))
    if profile['center_sink']:
        sink = min(range(n), key=lambda v: _eccentricity(adj, v))
    else:
        sink = rng.randrange(n)
    sources = [v for v in range(n) if v != sink and rng.random() < 0.5]
    upper = 60 if profile['high_demand'] else 30
    demands = [rng.randint(1, upper) for _ in sources]
    types = list(range(1, 10)) if profile['full_catalog'] else [1, 3, 5, 7]
    capacities = [6, 12, 24, 36, 48, 72, 96, 144, 216]
    costs = [0.55, 0.73, 1.03, 1.39, 1.67, 2.31, 3.03, 4.37, 6.33]
    data = {'num_nodes': n, 'node_coordinates': points, 'target_degrees': targets,
            'edges': edges, 'edge_lengths': lengths, 'sink_node': sink,
            'source_nodes': sources, 'source_demands': demands, 'cable_types': types,
            'cable_capacities': [capacities[t - 1] for t in types],
            'cable_unit_costs': [costs[t - 1] for t in types]}
    data['feasibility_witness'] = _witness(data, adj)
    return data


def build_model(data: dict) -> Model:
    model = Model('network_loading')
    types = data['cable_types']
    capacities = data['cable_capacities']
    costs = data['cable_unit_costs']
    total = sum(data['source_demands'])
    # After flow cycles are removed, total source demand bounds every edge load.
    bounds = [max(1, (total + c - 1) // c) for c in capacities]
    flow_bound = sum(c * b for c, b in zip(capacities, bounds))
    supply = _local_demands(data)
    supply[data['sink_node']] = -total
    balance = [[] for _ in supply]
    objective = []
    for e, (u, v) in enumerate(data['edges']):
        counts = [model.addVar(name=f'x_{e}_{t}', vtype='I', lb=0, ub=b)
                  for t, b in zip(types, bounds)]
        forward, reverse = [model.addVar(name=f'f_{e}_{r}', vtype='C', lb=0, ub=flow_bound)
                            for r in range(2)]
        balance[u].extend([forward, -reverse])
        balance[v].extend([reverse, -forward])
        installed = quicksum(c * x for c, x in zip(capacities, counts))
        model.addCons(forward + reverse <= installed, name=f'capacity_{e}')
        length = data['edge_lengths'][e]
        objective.extend(length * cost * x for cost, x in zip(costs, counts))
    for v, terms in enumerate(balance):
        if terms:
            model.addCons(quicksum(terms) == supply[v], name=f'balance_{v}')
    model.setObjective(quicksum(objective), 'minimize')
    return model


def solution_from_model(data, values) -> dict:
    counts = [[round(values[f'x_{e}_{t}']) for t in data['cable_types']]
              for e in range(len(data['edges']))]
    flows = []
    for e in range(len(data['edges'])):
        directions = []
        for r in range(2):
            name = f'f_{e}_{r}'
            flow = float(values[name])
            if flow < -FLOW_TOLERANCE:
                raise ValueError(f'{name} has flow {flow} below the allowed lower-bound tolerance')
            directions.append(0.0 if flow < 0.0 else flow)
        flows.append(directions)
    return {'cables_installed': counts, 'traffic_flow': flows}


def model_from_solution(data, solution) -> dict:
    values = {}
    for e in range(len(data['edges'])):
        for j, t in enumerate(data['cable_types']):
            values[f'x_{e}_{t}'] = solution['cables_installed'][e][j]
        for r in range(2):
            values[f'f_{e}_{r}'] = solution['traffic_flow'][e][r]
    return values
