import math
import random
import pyscipopt


parameter_schema = [
    {'name': 'swath_count', 'type': 'integer', 'default': 20, 'minimum': 6, 'maximum': 160, 'role': 'size', 'description': 'Number of imaging swaths, excluding the base.'},
    {'name': 'arcs_per_node', 'type': 'integer', 'default': 16, 'minimum': 3, 'maximum': 16, 'role': 'difficulty', 'description': 'Exact number of available outgoing transitions per valid node.'}
]

DATA_FIELDS = {
    'swath_count': 'Number of required imaging swaths, excluding the base, measured as a count.',
    'swath_ids': 'Dimensionless swath identifiers in index order, starting with base s0 and continuing through sN.',
    'valid_nodes': 'List of dimensionless [swath_id, node_id] pairs in swath and then node order. The base has n1 and imaging swaths have n1 through n4.',
    'geometry': 'geometry[i] is [center_x, center_y, full_length, full_width, angle] for swath i. Coordinates and dimensions use synthetic distance units. The angle is counterclockwise from the positive x-axis in radians. The base is a point.',
    'arc_lengths': 'Directed distances in synthetic distance units keyed by origin_swath|origin_node|destination_swath|destination_node. Each includes the origin traversal and the transfer to the destination entry. Zero or absent entries supply no arc.'
}

SOLUTION_FIELDS = {
    'selected_arcs': 'Binary mapping on every available arc using the arc_lengths key encoding. One selects that directed transition in the tour and zero omits it.'
}


def _endpoints(rectangle, p):
    cx, cy, length, width, angle = rectangle
    dx, dy = math.cos(angle), math.sin(angle)
    lateral = width / 2 if p <= 2 else -width / 2
    mx, my = cx - lateral * dy, cy + lateral * dx
    forward = length / 2 if p in (1, 3) else -length / 2
    return [[mx - forward * dx, my - forward * dy],
            [mx + forward * dx, my + forward * dy]]


def generate_data(seed: int, profile: dict) -> dict:
    rng = random.Random(seed)
    n = int(profile['swath_count'])
    degree = int(profile['arcs_per_node'])
    ids = [f's{i}' for i in range(n + 1)]
    nodes = []
    groups = []
    for i, swath in enumerate(ids):
        group = []
        for p in range(1, 2 if i == 0 else 5):
            node = f'n{p}'
            nodes.append([swath, node])
            group.append(f'{swath}|{node}')
        groups.append(group)

    order = rng.sample(range(1, n + 1), n)
    choices = [[groups[0][0], groups[0][0]]] + [rng.sample(group, 2) for group in groups[1:]]
    reserved = {node: [] for group in groups for node in group}
    tours = []
    for t in range(2):
        route = [choices[i][t] for i in [0] + order + [0]]
        tour = []
        for origin, dest in zip(route, route[1:]):
            reserved[origin].append(dest)
            tour.append(f'{origin}|{dest}')
        tours.append(tour)

    clusters = math.ceil(math.sqrt(n))
    columns = math.ceil(math.sqrt(clusters))
    geometry = [[0.0, 0.0, 0.0, 0.0, 0.0]]
    for i in range(n):
        cluster = i % clusters
        cx = 45.0 * (cluster % columns + 0.5) + rng.uniform(-8.0, 8.0)
        cy = 45.0 * (cluster // columns + 0.5) + rng.uniform(-8.0, 8.0)
        geometry.append([cx, cy, rng.uniform(2.0, 6.0), rng.uniform(0.5, 1.5), rng.random() * math.pi])

    endpoints = {node: _endpoints(geometry[i], p) for i, group in enumerate(groups) for p, node in enumerate(group, 1)}
    lengths = {}
    for i, group in enumerate(groups):
        cx, cy = geometry[i][:2]
        others = [j for j in range(n + 1) if j != i]
        others.sort(key=lambda j: ((geometry[j][0] - cx) ** 2 + (geometry[j][1] - cy) ** 2, j))
        nearby = [node for j in others[:6] for node in groups[j]]
        for origin in group:
            required = reserved[origin]
            pool = [node for node in nearby if node not in required]
            destinations = required + rng.sample(pool, degree - len(required))
            for dest in destinations:
                transfer = math.dist(endpoints[origin][1], endpoints[dest][0])
                lengths[f'{origin}|{dest}'] = geometry[i][2] + transfer

    data = {'swath_count': n, 'swath_ids': ids, 'valid_nodes': nodes, 'geometry': geometry, 'arc_lengths': lengths}
    witness_arcs = set(max(tours, key=lambda tour: sum(lengths[key] for key in tour)))
    selected = {key: int(key in witness_arcs) for key in lengths}
    data['feasibility_witness'] = model_from_solution(data, {'selected_arcs': selected})
    return data


def _arcs(data):
    for key, length in data['arc_lengths'].items():
        if length != 0:
            i, p, j, q = [int(label[1:]) for label in key.split('|')]
            yield key, length, i, p, j, q


def _xname(i, p, j, q):
    return f'x_{i}_{p}_{j}_{q}'


def solution_from_model(data, values) -> dict:
    selected = {key: int(values[_xname(i, p, j, q)] > 0.5) for key, _, i, p, j, q in _arcs(data)}
    return {'selected_arcs': selected}


def model_from_solution(data, solution) -> dict:
    values = {}
    for key, _, i, p, j, q in _arcs(data):
        chosen = int(solution['selected_arcs'][key])
        values[_xname(i, p, j, q)] = chosen
        if i != j:
            successor = f'y_{i}_{j}'
            values[successor] = values.get(successor, 0) + chosen
    return values


def build_model(data: dict) -> pyscipopt.Model:
    model = pyscipopt.Model('swath')
    quicksum = pyscipopt.quicksum
    n = data['swath_count']
    swaths = [int(label[1:]) for label in data['swath_ids']]
    entering = {i: [] for i in swaths}
    balance = {(int(s[1:]), int(v[1:])): [] for s, v in data['valid_nodes']}
    pair_arcs = {}
    costs = []
    u = {i: model.addVar(name=f'u_{i}', vtype='C', lb=int(i != 0), ub=n if i != 0 else 0) for i in swaths}
    for _, length, i, p, j, q in _arcs(data):
        x = model.addVar(name=_xname(i, p, j, q), vtype='B', lb=0, ub=int(i != j))
        entering[j].append(x)
        balance[j, q].append(x)
        balance[i, p].append(-x)
        if i != j:
            pair_arcs.setdefault((i, j), []).append(x)
        costs.append(length * x)

    for j, terms in entering.items():
        if terms:
            model.addCons(quicksum(terms) == 1, name=f'enter_{j}')
        else:
            model.addCons(u[0] == 1, name=f'enter_{j}')
    for (i, p), terms in balance.items():
        if terms:
            model.addCons(quicksum(terms) == 0, name=f'balance_{i}_{p}')
    for (i, j), terms in pair_arcs.items():
        y = model.addVar(name=f'y_{i}_{j}', vtype='B', lb=0, ub=1)
        model.addCons(y == quicksum(terms), name=f'link_{i}_{j}')
        if i != 0 and j != 0:
            model.addCons(u[i] - u[j] + n * y <= n - 1, name=f'order_{i}_{j}')
    longest = max(data['arc_lengths'].values(), default=0.0)
    z = model.addVar(name='z', vtype='C', lb=0, ub=(n + 1) * longest)
    model.addCons(z == (quicksum(costs) if costs else 0), name='distance')
    model.setObjective(z, 'minimize')
    return model
