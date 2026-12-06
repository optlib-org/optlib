import math
import random
import pyscipopt


parameter_schema = [
    {'name': 'target_cells', 'type': 'integer', 'default': 3025, 'minimum': 16, 'maximum': 90000, 'role': 'size', 'description': 'Target number of lattice vertices, rounded up to a complete rectangle.'},
    {'name': 'weighted', 'type': 'boolean', 'default': True, 'minimum': False, 'maximum': True, 'role': 'data', 'description': 'Use independent uniform integer costs from 1 through 5 when true and unit costs otherwise.'}
]

DATA_FIELDS = {
    'num_vertices': 'Vertex count including both terminals. IDs start at zero and lattice IDs follow row-major order.',
    'num_arcs': 'Directed arc count. Arc IDs start at zero and index directed_edges.',
    'directed_edges': 'directed_edges[a] gives the tail and head vertex IDs of arc a in that order. Reverse arcs have distinct IDs.',
    'arc_weights': 'arc_weights[a] is the cut cost of arc a in cost units. Null denotes infinite protection cost.',
    'edges_incident_to_s_and_t': 'List of protected terminal-incident arc IDs. An empty list means every arc is eligible.',
    'source_vertex': 'Vertex ID of the unique source.',
    'sink_vertex': 'Vertex ID of the unique sink, distinct from the source.',
    'diversion_arc': 'Arc ID of the designated eligible directed arc required in the cut.'
}

SOLUTION_FIELDS = {
    'cut_arcs': 'Binary list in arc ID order. A one selects the arc for the mathematical cut. Physical deletion removes each selected arc except the diversion arc.'
}


def _tree_edges(adjacency, roots):
    """Yield parent, child and original arc ID in discovery order."""
    order = list(roots)
    seen = set(roots)
    for parent in order:
        for child, arc in adjacency[parent]:
            if child not in seen:
                seen.add(child)
                order.append(child)
                yield parent, child, arc


def _partition(height, width, tail, head):
    row, col = divmod(tail, width)
    head_row = head // width
    end = [0 if r % 2 == 0 else width - 2 for r in range(height)]
    if row != head_row:
        end[row] = col
        end[head_row] = col - 1
    elif head > tail:
        end[row] = col
    else:
        end = [col if r < row else col - 2 for r in range(height)]
    side = [int(c <= end[r]) for r in range(height) for c in range(width)]
    if row == head_row and head < tail:
        side[tail] = 1
    return side + [1, 0]


def _witness(edges, side, source, sink):
    adjacency = [[] for _ in side]
    load = [0] * len(side)
    cut = [int(side[u] > side[v]) for u, v in edges]
    flow = cut.copy()
    for a, (u, v) in enumerate(edges):
        if cut[a]:
            load[u] += 1
            load[v] += 1
        elif side[u] == side[v]:
            if side[u]:
                adjacency[u].append([v, a])
            else:
                adjacency[v].append([u, a])
    # Each tree arc carries one unit per selected endpoint in its child's subtree.
    tree = list(_tree_edges(adjacency, [source, sink]))
    for parent, child, a in reversed(tree):
        flow[a] = load[child]
        load[parent] += load[child]
    values = {'k': sum(cut)}
    values.update({f'z_{v}': value for v, value in enumerate(side)})
    for a, value in enumerate(cut):
        values[f'x_{a}'] = value
        values[f'f_{a}'] = flow[a]
    return values


def generate_data(seed: int, profile: dict) -> dict:
    rng = random.Random(seed)
    target = int(profile['target_cells'])
    weighted = profile['weighted']
    height = math.isqrt(target)
    width = (target + height - 1) // height
    source = height * width
    sink = source + 1
    edges = []
    for u in range(source):
        col = u % width
        if col + 1 < width:
            edges.extend([[u, u + 1], [u + 1, u]])
        if u + width < source:
            edges.extend([[u, u + width], [u + width, u]])
        if col == 0:
            edges.append([source, u])
        if col == width - 1:
            edges.append([u, sink])
    edges.sort()
    protected = []
    candidates = []
    for a, (u, v) in enumerate(edges):
        if u == source or v == sink:
            protected.append(a)
            continue
        row, col = divmod(u, width)
        if v == u + 1:
            candidates.append(a)
        elif abs(v - u) == width and 1 <= col <= width - 2:
            candidates.append(a)
        elif v == u - 1 and 1 <= row <= height - 2 and 2 <= col <= width - 2:
            candidates.append(a)
    diversion = rng.choice(candidates)
    side = _partition(height, width, *edges[diversion])
    witness = _witness(edges, side, source, sink)
    weights = []
    for u, v in edges:
        if u == source or v == sink:
            weights.append(None)
        else:
            weights.append(rng.randint(1, 5) if weighted else 1)
    return {
        'num_vertices': sink + 1, 'num_arcs': len(edges), 'directed_edges': edges,
        'arc_weights': weights, 'edges_incident_to_s_and_t': protected,
        'source_vertex': source, 'sink_vertex': sink, 'diversion_arc': diversion,
        'feasibility_witness': witness
    }


def build_model(data: dict) -> pyscipopt.Model:
    n = data['num_vertices']
    m = data['num_arcs']
    source = data['source_vertex']
    sink = data['sink_vertex']
    diversion = data['diversion_arc']
    protected = set(data['edges_incident_to_s_and_t'])
    model = pyscipopt.Model('diversion')
    x = [model.addVar(name=f'x_{a}', vtype='B', lb=int(a == diversion), ub=int(a not in protected)) for a in range(m)]
    z = [model.addVar(name=f'z_{v}', vtype='B', lb=int(v == source), ub=int(v != sink)) for v in range(n)]
    f = [model.addVar(name=f'f_{a}', vtype='C', lb=0, ub=m) for a in range(m)]
    k = model.addVar(name='k', vtype='C', lb=1, ub=m)
    model.addCons(k == pyscipopt.quicksum(x), name='count')
    balance = [[] for _ in range(n)]
    balance[source].append(-k)
    balance[sink].append(k)
    for a, (u, v) in enumerate(data['directed_edges']):
        model.addCons(x[a] >= z[u] - z[v], name=f'separate_{a}')
        model.addCons(f[a] <= m - (m - 1) * x[a], name=f'capacity_{a}')
        balance[u].append(f[a])
        balance[v].append(-f[a])
    for v, terms in enumerate(balance):
        if terms:
            model.addCons(pyscipopt.quicksum(terms) == 0, name=f'balance_{v}')
    costs = [weight * x[a] for a, weight in enumerate(data['arc_weights']) if a not in protected]
    model.setObjective(pyscipopt.quicksum(costs), 'minimize')
    return model


def solution_from_model(data, values) -> dict:
    return {'cut_arcs': [int(values[f'x_{a}'] > 0.5) for a in range(data['num_arcs'])]}


def model_from_solution(data, solution) -> dict:
    cut = solution['cut_arcs']
    source = data['source_vertex']
    adjacency = [[] for _ in range(data['num_vertices'])]
    for a, (u, v) in enumerate(data['directed_edges']):
        if cut[a] == 0:
            adjacency[u].append([v, a])
    side = [0] * len(adjacency)
    side[source] = 1
    for parent, child, arc in _tree_edges(adjacency, [source]):
        side[child] = 1
    values = {f'x_{a}': int(value) for a, value in enumerate(cut)}
    values.update({f'z_{v}': value for v, value in enumerate(side)})
    return values
