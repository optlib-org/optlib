import bisect
import itertools
import random
import pyscipopt


parameter_schema = [
    {'name': 'num_nodes', 'type': 'integer', 'default': 500, 'minimum': 24, 'maximum': 4000, 'role': 'size', 'description': 'Number of vertices. Edge and terminal counts scale in the C3 proportions.'}
]

DATA_FIELDS = {
    'num_nodes': 'Number of vertices, indexed from zero through num_nodes - 1.',
    'num_edges': 'Number of undirected edges before conversion to directed arcs.',
    'num_terminals': 'Number of distinct terminal vertices, including the root.',
    'edges': 'edges[e] is the pair of vertex IDs [u, v] for undirected edge e, with u < v and edges in lexicographic order.',
    'edge_costs': 'edge_costs[e] is the opening charge in cost units for either orientation of undirected edge e.',
    'terminals': 'Terminal vertex IDs in sampled order, with the supplying terminal first.',
    'root': 'Vertex ID of the terminal supplying all flow.',
    'arcs': 'arcs[a] is [tail, head] in vertex IDs. Edge e gives its listed orientation at 2*e and its reverse at 2*e + 1.',
    'node_demands': 'Required net inflow in flow units by vertex ID, equal to -(num_terminals - 1) at the root, one at each receiving terminal and zero elsewhere.',
    'fixed_costs': 'fixed_costs[a] is the one-time opening charge in cost units for directed arc a, equal to its underlying edge cost.',
    'unit_flow_costs': 'unit_flow_costs[a] is the variable cost per flow unit on directed arc a, zero throughout this family.'
}

SOLUTION_FIELDS = {
    'arc_open': 'Binary decisions in directed arc order, one for each open orientation and zero for each closed orientation.',
    'arc_flow': 'Nonnegative continuous amounts in flow units, indexed by directed arc in arcs order.'
}

WEIGHT_MASSES = [114, 138, 146, 114, 114, 110, 126, 126, 136, 126]


def _sample_graph(rng, n, m):
    # start[u] is the first pair rank in the lexicographic block with smaller endpoint u.
    start = [u * (2 * n - u - 1) // 2 for u in range(n)]
    order = list(range(n))
    rng.shuffle(order)
    tree = [[] for _ in range(n)]
    tree_ranks = []
    for i in range(1, n):
        v = order[i]
        p = order[rng.randrange(i)]
        tree[p].append(v)
        tree[v].append(p)
        lo, hi = sorted([p, v])
        tree_ranks.append(start[lo] + hi - lo - 1)
    tree_ranks.sort()

    # Floyd sampling selects a uniform subset of complement ranks in exactly k draws.
    available = start[-1] - len(tree_ranks)
    k = m - len(tree_ranks)
    chosen = set()
    for last in range(available - k, available):
        draw = rng.randrange(last + 1)
        chosen.add(last if draw in chosen else draw)

    # Tree rank r at index i has exactly r-i complement pairs before it.
    gaps = [r - i for i, r in enumerate(tree_ranks)]
    extra = [q + bisect.bisect_right(gaps, q) for q in chosen]
    edges = []
    for r in sorted(tree_ranks + extra):
        u = bisect.bisect_right(start, r) - 1
        edges.append([u, u + 1 + r - start[u]])
    return edges, tree


def _tree_witness(data, tree):
    root = data['root']
    parent = [-1] * data['num_nodes']
    parent[root] = root
    order = [root]
    for v in order:
        for w in tree[v]:
            if parent[w] == -1:
                parent[w] = v
                order.append(w)
    subtotal = data['node_demands'].copy()
    for v in reversed(order[1:]):
        subtotal[parent[v]] += subtotal[v]
    flow = [subtotal[v] if parent[v] == u else 0 for u, v in data['arcs']]
    return model_from_solution(data, {'arc_open': [1] * len(flow), 'arc_flow': flow})


def generate_data(seed: int, profile: dict) -> dict:
    rng = random.Random(seed)
    n = int(profile['num_nodes'])
    m = 625 * n // 500
    t = (83 * n + 250) // 500
    edges, tree = _sample_graph(rng, n, m)
    cumulative = list(itertools.accumulate(WEIGHT_MASSES))
    edge_costs = [1 + bisect.bisect_right(cumulative, rng.randrange(cumulative[-1])) for _ in edges]
    vertices = list(range(n))
    rng.shuffle(vertices)
    terminals = vertices[:t]
    root = terminals[0]
    demands = [0] * n
    demands[root] = -(t - 1)
    for v in terminals[1:]:
        demands[v] = 1
    arcs = []
    fixed_costs = []
    for e, (u, v) in enumerate(edges):
        arcs.extend([[u, v], [v, u]])
        fixed_costs.extend([edge_costs[e], edge_costs[e]])
    data = {
        'num_nodes': n, 'num_edges': m, 'num_terminals': t,
        'edges': edges, 'edge_costs': edge_costs, 'terminals': terminals, 'root': root,
        'arcs': arcs, 'node_demands': demands, 'fixed_costs': fixed_costs,
        'unit_flow_costs': [0] * len(arcs)
    }
    data['feasibility_witness'] = _tree_witness(data, tree)
    return data


def build_model(data: dict) -> pyscipopt.Model:
    model = pyscipopt.Model('beasleyC3')
    limit = data['num_terminals'] - 1
    balance_terms = [[] for _ in range(data['num_nodes'])]
    costs = []
    for a, (tail, head) in enumerate(data['arcs']):
        y = model.addVar(name=f'y_{a}', vtype='B', lb=0, ub=1)
        x = model.addVar(name=f'x_{a}', vtype='C', lb=0, ub=limit)
        balance_terms[head].append(x)
        balance_terms[tail].append(-x)
        model.addCons(x <= limit * y, name=f'link_{a}')
        costs.append(data['fixed_costs'][a] * y + data['unit_flow_costs'][a] * x)
    for v, terms in enumerate(balance_terms):
        if terms:
            model.addCons(pyscipopt.quicksum(terms) == data['node_demands'][v], name=f'balance_{v}')
    model.setObjective(pyscipopt.quicksum(costs), 'minimize')
    return model


def solution_from_model(data, values) -> dict:
    indices = range(len(data['arcs']))
    return {
        'arc_open': [int(round(values[f'y_{a}'])) for a in indices],
        'arc_flow': [float(values[f'x_{a}']) for a in indices]
    }


def model_from_solution(data, solution) -> dict:
    values = {}
    for a in range(len(data['arcs'])):
        values[f'y_{a}'] = solution['arc_open'][a]
        values[f'x_{a}'] = solution['arc_flow'][a]
    return values
