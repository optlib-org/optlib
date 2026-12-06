import math
import random
import pyscipopt


parameter_schema = [
    {'name': 'nodes', 'type': 'integer', 'default': 40, 'minimum': 6, 'maximum': 320, 'role': 'size', 'description': 'Number of vertices including the supply root.'}
]

DATA_FIELDS = {
    'n': 'Number of vertices, indexed 0 through n-1 with supply root 0.',
    'position': 'position[v] is the [x, y] location of vertex v in synthetic distance units.',
    'demand': 'demand[v] is consumption at vertex v in flow units, with zero consumption at the root.',
    'arcs': 'arcs[a] is the [tail, head] vertex pair of directed corridor a, indexed from zero in lexicographic order.',
    'capacity': 'capacity[a] is the throughput rating of installed arc a in flow units.',
    'rate': 'rate[a] is the installation tariff for arc a in cost units per unit of rated throughput.',
    'cost': 'cost[a] is the one-time installation price of arc a in cost units.'
}

SOLUTION_FIELDS = {
    'parent': 'parent[v] is the tail vertex of the installed arc entering site v, with parent[0] equal to -1.'
}


def _rating_weights():
    weights = [0.0] * 101
    counts = [0] * 101
    for rating, count in [(94, 25), (86, 24), (43, 23), (16, 22), (50, 22), (42, 22)]:
        counts[rating] = count
    bands = [(10, 14, 0.05), (15, 35, 0.20), (36, 56, 0.25),
             (57, 80, 0.25), (81, 96, 0.20), (97, 100, 0.05)]
    for low, high, mass in bands:
        band_counts = counts[low:high + 1]
        ordinary_mass = (mass - sum(band_counts) / 1364) / band_counts.count(0)
        for rating in range(low, high + 1):
            weights[rating] = counts[rating] / 1364 if counts[rating] else ordinary_mass
    return weights


def _subtree_loads(demand, parent):
    children = [[] for _ in demand]
    for v in range(1, len(demand)):
        children[parent[v]].append(v)
    order = [0]
    for v in order:
        order.extend(children[v])
    if len(order) != len(demand):
        raise ValueError('Every parent chain must reach the root.')
    loads = demand.copy()
    for v in reversed(order[1:]):
        loads[parent[v]] += loads[v]
    return loads


def generate_data(seed: int, profile: dict) -> dict:
    rng = random.Random(seed)
    n = int(profile['nodes'])
    position = [[0.0, 0.0]]
    for v in range(1, n):
        position.append([rng.choice([-1, 1]) + rng.uniform(-0.4, 0.4) for _ in range(2)])
    demand = [0] + rng.choices(range(1, 11), weights=[2, 5, 2, 7, 5, 2, 4, 3, 4, 5], k=n - 1)

    sites = list(range(1, n))
    rng.shuffle(sites)
    parent = [-1] + [0] * (n - 1)
    for j in range(1, len(sites), 2):
        parent[sites[j]] = sites[j - 1]
    loads = _subtree_loads(demand, parent)
    arcs = [[parent[v], v] for v in range(1, n)]
    remaining = [[u, v] for u in range(n) for v in range(1, n) if u != v and u != parent[v]]
    m = round(0.9 * (n - 1) ** 2)
    arcs.extend(rng.sample(remaining, m - len(arcs)))
    arcs.sort()

    weights = _rating_weights()
    capacity = []
    for u, v in arcs:
        low = max(10, loads[v]) if parent[v] == u else 10
        capacity.append(rng.choices(range(low, 101), weights=weights[low:], k=1)[0])
    distances = [math.dist(position[u], position[v]) for u, v in arcs]
    rate = [0] * m
    for rank, (_, a) in enumerate(sorted(zip(distances, range(m)))):
        rate[a] = 1 + 5 * rank // m
    data = {'n': n, 'position': position, 'demand': demand, 'arcs': arcs, 'capacity': capacity,
            'rate': rate, 'cost': [capacity[a] * rate[a] for a in range(m)]}
    data['feasibility_witness'] = model_from_solution(data, {'parent': parent})
    return data


def build_model(data: dict) -> pyscipopt.Model:
    model = pyscipopt.Model('aflow')
    n = data['n']
    arcs = data['arcs']
    capacity = data['capacity']
    x = [model.addVar(name=f'x_{a}', vtype='B', lb=0, ub=1) for a in range(len(arcs))]
    f = [model.addVar(name=f'f_{a}', vtype='C', lb=0, ub=cap) for a, cap in enumerate(capacity)]
    incoming = [[] for _ in range(n)]
    outgoing = [[] for _ in range(n)]
    for a, (u, v) in enumerate(arcs):
        incoming[v].append(a)
        outgoing[u].append(a)
        model.addCons(f[a] - capacity[a] * x[a] <= 0, name=f'capacity_{a}')
    for v in range(1, n):
        parents = [x[a] for a in incoming[v]]
        net_flow = [f[a] for a in incoming[v]] + [-f[a] for a in outgoing[v]]
        if parents:
            model.addCons(pyscipopt.quicksum(parents) == 1, name=f'parent_{v}')
        if net_flow:
            model.addCons(pyscipopt.quicksum(net_flow) == data['demand'][v], name=f'balance_{v}')
    model.setObjective(pyscipopt.quicksum(cost * x[a] for a, cost in enumerate(data['cost'])), 'minimize')
    return model


def solution_from_model(data, values) -> dict:
    parent = [-1] * data['n']
    for a, (u, v) in enumerate(data['arcs']):
        if values[f'x_{a}'] > 0.5:
            parent[v] = u
    return {'parent': parent}


def model_from_solution(data, solution) -> dict:
    parent = solution['parent']
    n = data['n']
    if len(parent) != n or parent[0] != -1 or any(p < 0 or p >= n for p in parent[1:]):
        raise ValueError('Invalid parent vertex or root marker.')
    loads = _subtree_loads(data['demand'], parent)
    values = {}
    for a, (u, v) in enumerate(data['arcs']):
        installed = int(parent[v] == u)
        values[f'x_{a}'] = installed
        values[f'f_{a}'] = installed * loads[v]
    return values
