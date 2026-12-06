import math
import random
import pyscipopt


parameter_schema = [
    {'name': 'num_vertices', 'type': 'integer', 'default': 74, 'minimum': 8, 'maximum': 592, 'role': 'size', 'description': 'Number of cities in the complete geographical graph.'}
]

DATA_FIELDS = {
    'num_vertices': 'Number of cities, a unitless count.',
    'num_edges': 'Number of unordered pairs of distinct cities, a unitless count.',
    'num_terminals': 'Number of required cities, a unitless count.',
    'vertices': 'City identifiers 1 through num_vertices in increasing order.',
    'locations': 'locations[k] describes vertices[k] by regional centre name, longitude in degrees east, latitude in degrees north, and scaled planar coordinates x and y in kilometres.',
    'graph': 'graph[e] is the pair of city identifiers [i, j] for undirected edge e, with i < j and pairs in lexicographic order.',
    'distances': 'distances[e] is the planar Euclidean length of graph[e] rounded half upwards to whole kilometres.',
    'terminals': 'Required city identifiers 1 through num_terminals in increasing order.'
}

SOLUTION_FIELDS = {
    'selected_edges': 'selected_edges[e] is 1 if the tree includes graph[e] and 0 otherwise. Its vertices are the terminals and the endpoints of included edges.'
}

CENTRES = (
    ('Paris', 2, 49), ('Cairo', 31, 30), ('Nairobi', 37, -1),
    ('Delhi', 77, 29), ('Beijing', 116, 40), ('Canberra', 149, -35),
    ('Washington DC', -77, 39), ('Brasilia', -48, -16)
)


def _distance(locations, i, j):
    a, b = locations[i - 1], locations[j - 1]
    return math.hypot(a['x'] - b['x'], a['y'] - b['y'])


def _arcs(data):
    root = data['terminals'][0]
    for e, (i, j) in enumerate(data['graph']):
        if j != root:
            yield e, i, j
        if i != root:
            yield e, j, i


def generate_data(seed: int, profile: dict) -> dict:
    rng = random.Random(seed)
    n = int(profile['num_vertices'])
    t = max(2, math.floor(50 * n / 231 + 0.5))
    vertices = list(range(1, n + 1))
    terminals = vertices[:t]
    root = terminals[0]
    leaves = set(terminals[1:])
    graph = [[i, j] for i in vertices for j in range(i + 1, n + 1)]
    star = [int(i == root and j in leaves) for i, j in graph]

    locations = []
    for v in vertices:
        if v <= t:
            k = 0 if rng.random() < 0.6 else rng.randrange(1, len(CENTRES))
        else:
            k = rng.randrange(len(CENTRES))
        centre, lon0, lat0 = CENTRES[k]
        lon = lon0 + rng.uniform(-9, 9)
        lat = lat0 + rng.uniform(-6, 6)
        locations.append({'centre': centre, 'longitude': lon, 'latitude': lat,
                          'x': 65 * lon, 'y': 111 * lat})

    lengths = sorted(_distance(locations, i, j) for i, j in graph)
    m = len(lengths)
    median = (lengths[(m - 1) // 2] + lengths[m // 2]) / 2
    ratios = [target / observed for target, observed in ((19931, lengths[-1]), (7821, median)) if observed > 0]
    scale = min(ratios, default=1.0)
    for loc in locations:
        loc['x'] *= scale
        loc['y'] *= scale
    distances = [math.floor(_distance(locations, i, j) + 0.5) for i, j in graph]
    data = {'num_vertices': n, 'num_edges': m, 'num_terminals': t,
            'vertices': vertices, 'locations': locations, 'graph': graph,
            'distances': distances, 'terminals': terminals}
    data['feasibility_witness'] = model_from_solution(data, {'selected_edges': star})
    return data


def build_model(data: dict) -> pyscipopt.Model:
    model = pyscipopt.Model('SteinerTree')
    n = data['num_vertices']
    root = data['terminals'][0]
    terminals = set(data['terminals'])
    parents = [[] for _ in range(n + 1)]
    inflow = [[] for _ in range(n + 1)]
    outflow = [[] for _ in range(n + 1)]
    costs = []
    for e, i, j in _arcs(data):
        x = model.addVar(name=f'x_{i}_{j}', vtype='B', lb=0, ub=1)
        f = model.addVar(name=f'f_{i}_{j}', vtype='C', lb=0, ub=n - 1)
        model.addCons(f <= (n - 1) * x, name=f'capacity_{i}_{j}')
        parents[j].append(x)
        inflow[j].append(f)
        outflow[i].append(f)
        costs.append(data['distances'][e] * x)

    for v in data['vertices']:
        if v == root:
            continue
        p = pyscipopt.quicksum(parents[v])
        row = (p == 1) if v in terminals else (p <= 1)
        model.addCons(row, name=f'parent_{v}')
        net = pyscipopt.quicksum(inflow[v]) - pyscipopt.quicksum(outflow[v])
        model.addCons(net == p, name=f'balance_{v}')
    model.setObjective(pyscipopt.quicksum(costs), 'minimize')
    return model


def solution_from_model(data, values) -> dict:
    selected = [0] * data['num_edges']
    for e, i, j in _arcs(data):
        if values[f'x_{i}_{j}'] > 0.5:
            selected[e] = 1
    return {'selected_edges': selected}


def model_from_solution(data, solution) -> dict:
    n = data['num_vertices']
    root = data['terminals'][0]
    selected = solution['selected_edges']
    if len(selected) != data['num_edges'] or any(bit not in (0, 1) for bit in selected):
        raise ValueError('Expected one binary selection per edge.')
    neighbors = [[] for _ in range(n + 1)]
    for bit, (i, j) in zip(selected, data['graph']):
        if bit:
            neighbors[i].append(j)
            neighbors[j].append(i)

    parent = [0] * (n + 1)
    parent[root] = root
    order = [root]
    for i in order:
        for j in neighbors[i]:
            if parent[j] == 0:
                parent[j] = i
                order.append(j)
    if sum(selected) != len(order) - 1 or any(parent[v] == 0 for v in data['terminals']):
        raise ValueError('Selected edges must form a tree spanning all terminals.')

    size = [1] * (n + 1)
    for j in reversed(order[1:]):
        size[parent[j]] += size[j]
    values = {}
    for _, i, j in _arcs(data):
        used = parent[j] == i
        values[f'x_{i}_{j}'] = int(used)
        values[f'f_{i}_{j}'] = size[j] if used else 0
    return values
