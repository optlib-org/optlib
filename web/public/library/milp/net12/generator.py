import bisect
import itertools
import random
import pyscipopt


parameter_schema = [{'name': 'num_demands', 'type': 'integer', 'default': 12, 'minimum': 1, 'maximum': 96, 'role': 'size', 'description': 'Number of distinct directed traffic demands.'}]

DATA_FIELDS = {
    'num_nodes': 'Number of switching sites, in nodes, identified from 0 through num_nodes minus one.',
    'num_edges': 'Number of candidate undirected physical links, equal to the length of edges.',
    'num_demands': 'Number of directed traffic demands, equal to the length of traffic_matrix.',
    'edges': 'edges[e] = [i,j] gives endpoint node identifiers i < j for physical link e, in lexicographic link order.',
    'deployment_costs': 'deployment_costs[e] is the fixed cost in cost units to install physical link e.',
    'capacity_costs': 'capacity_costs[e] is the price in cost units per bidirectional module installed on physical link e.',
    'traffic_matrix': 'traffic_matrix[q] = [origin,destination,volume] gives the endpoint node identifiers and requested traffic units for demand q.',
    'traffic_per_capacity_unit': 'Traffic units supplied independently in each direction by one installed module.'
}

SOLUTION_FIELDS = {
    'link_installed': 'link_installed[e] is one if physical link e is deployed and zero otherwise.',
    'installed_capacity_units': 'installed_capacity_units[e] is the nonnegative integer number of bidirectional modules installed on link e.',
    'working_path': 'working_path[q][a] is binary working-path membership for demand q. Arc 2e follows the listed endpoints of link e and arc 2e+1 reverses them.',
    'backup_path': 'backup_path[q][a] is binary fixed backup-path membership for demand q, in the same directed arc order as working_path.'
}


def _topology(rng, n):
    perimeter = [sorted([v, (v + 1) % n]) for v in range(n)]
    chords = [sorted([v, (v + 2) % n]) for v in range(n)]
    for attempt in range(n):
        i, j = rng.sample(range(n), 2)
        a, b = chords[i]
        c, d = chords[j]
        if rng.randrange(2):
            c, d = d, c
        if len({a, b, c, d}) == 4:
            first, second = sorted([a, c]), sorted([b, d])
            if all(edge not in chords and edge not in perimeter for edge in [first, second]):
                chords[i], chords[j] = first, second
    return sorted(perimeter + chords)


def _perimeter_path(edges, n, origin, destination, step):
    path = []
    v = origin
    for hop in range(((destination - origin) * step) % n):
        w = (v + step) % n
        e = edges.index(sorted([v, w]))
        path.append(2 * e + int(v > w))
        v = w
    return path


def _witness(data):
    n, m = data['num_nodes'], data['num_edges']
    edges = data['edges']
    installed = [0] * m
    nominal = [0] * (2 * m)
    backup_load = [[0] * m for a in range(2 * m)]
    values = {}
    for q, (s, t, volume) in enumerate(data['traffic_matrix']):
        clockwise = (t - s) % n
        step = 1 if 2 * clockwise >= n else -1
        working = _perimeter_path(edges, n, s, t, step)
        backup = _perimeter_path(edges, n, s, t, -step)
        for r, path in enumerate([working, backup]):
            for a in range(2 * m):
                values[f'p_{r}_{q}_{a}'] = int(a in path)
            for a in path:
                installed[a // 2] = 1
        for a in working:
            nominal[a] += volume
            for b in backup:
                backup_load[b][a // 2] += volume
    unit = data['traffic_per_capacity_unit']
    for e in range(m):
        peak = max(nominal[a] + max(backup_load[a]) for a in [2 * e, 2 * e + 1])
        values[f'x_{e}'] = installed[e]
        values[f'y_{e}'] = (peak + unit - 1) // unit
    return values


def generate_data(seed: int, profile: dict) -> dict:
    rng = random.Random(seed)
    count = int(profile['num_demands'])
    n = 5 + (count - 1).bit_length()
    edges = _topology(rng, n)
    m = len(edges)
    distances = [min(j - i, n - (j - i)) for i, j in edges]
    site_weights = [0] * n
    for e, (i, j) in enumerate(edges):
        site_weights[i] += distances[e]
        site_weights[j] += distances[e]
    pairs = [[s, t] for s in range(n) for t in range(n) if s != t]
    weights = [site_weights[s] * site_weights[t] for s, t in pairs]
    traffic = []
    for q in range(count):
        cumulative = list(itertools.accumulate(weights))
        index = bisect.bisect_right(cumulative, rng.randrange(cumulative[-1]))
        s, t = pairs.pop(index)
        weights.pop(index)
        draw = rng.randrange(23)
        volume = 1 + int(draw >= 8) + int(draw >= 15)
        traffic.append([s, t, volume])
    ranked = sorted(range(m), key=lambda e: distances[e])
    deployment = [20] * m
    for e in ranked[:round(12 * m / 22)]:
        deployment[e] = 10
    data = {'num_nodes': n, 'num_edges': m, 'num_demands': count, 'edges': edges,
            'deployment_costs': deployment, 'capacity_costs': [1] * m,
            'traffic_matrix': traffic, 'traffic_per_capacity_unit': 8}
    data['feasibility_witness'] = _witness(data)
    return data


def build_model(data: dict) -> pyscipopt.Model:
    model = pyscipopt.Model('shared_protection')
    quicksum = pyscipopt.quicksum
    n, m = data['num_nodes'], data['num_edges']
    traffic = data['traffic_matrix']
    arcs = []
    outgoing = [[] for v in range(n)]
    incoming = [[] for v in range(n)]
    ending = [0] * n
    total = sum(volume for s, t, volume in traffic)
    for s, t, volume in traffic:
        ending[t] += volume
    x, y = [], []
    for e, (i, j) in enumerate(data['edges']):
        for tail, head in [[i, j], [j, i]]:
            a = len(arcs)
            outgoing[tail].append(a)
            incoming[head].append(a)
            arcs.append([tail, head])
        limit = total - min(ending[i], ending[j])
        x.append(model.addVar(name=f'x_{e}', vtype='B', lb=0, ub=1))
        y.append(model.addVar(name=f'y_{e}', vtype='I', lb=0, ub=limit))
        model.addCons(y[e] <= limit * x[e], name=f'install_{e}')

    p = [[], []]
    for q, (s, t, volume) in enumerate(traffic):
        for r in range(2):
            route = [model.addVar(name=f'p_{r}_{q}_{a}', vtype='B', lb=0, ub=1) for a in range(2 * m)]
            p[r].append(route)
            u = [model.addVar(name=f'u_{r}_{q}_{v}', vtype='C', lb=0, ub=n - 1) for v in range(n)]
            for v in range(n):
                terms = [route[a] for a in outgoing[v]] + [-route[a] for a in incoming[v]]
                if terms:
                    model.addCons(quicksum(terms) == int(v == s) - int(v == t), name=f'balance_{r}_{q}_{v}')
            for a, (i, j) in enumerate(arcs):
                model.addCons(u[j] - u[i] >= 1 - n * (1 - route[a]), name=f'order_{r}_{q}_{a}')
        for e in range(m):
            traversals = quicksum(p[r][q][a] for r in range(2) for a in [2 * e, 2 * e + 1])
            model.addCons(traversals <= x[e], name=f'disjoint_{q}_{e}')

    for a in range(2 * m):
        e = a // 2
        for f in range(m):
            if f == e:
                continue
            loads = []
            for q, (s, t, volume) in enumerate(traffic):
                z = model.addVar(name=f'z_{q}_{a}_{f}', vtype='C', lb=0, ub=volume)
                failed = p[0][q][2 * f] + p[0][q][2 * f + 1]
                model.addCons(z >= volume * (p[1][q][a] + failed - 1), name=f'activation_{q}_{a}_{f}')
                loads.append(volume * p[0][q][a] + z)
            if loads:
                model.addCons(quicksum(loads) <= data['traffic_per_capacity_unit'] * y[e], name=f'capacity_{a}_{f}')
    model.setObjective(quicksum(data['deployment_costs'][e] * x[e] + data['capacity_costs'][e] * y[e] for e in range(m)), 'minimize')
    return model


def solution_from_model(data, values) -> dict:
    m, count = data['num_edges'], data['num_demands']
    solution = {'link_installed': [round(values[f'x_{e}']) for e in range(m)],
                'installed_capacity_units': [round(values[f'y_{e}']) for e in range(m)]}
    for r, field in enumerate(['working_path', 'backup_path']):
        solution[field] = [[round(values[f'p_{r}_{q}_{a}']) for a in range(2 * m)] for q in range(count)]
    return solution


def model_from_solution(data, solution) -> dict:
    values = {}
    for e in range(data['num_edges']):
        values[f'x_{e}'] = solution['link_installed'][e]
        values[f'y_{e}'] = solution['installed_capacity_units'][e]
    for r, field in enumerate(['working_path', 'backup_path']):
        for q, row in enumerate(solution[field]):
            for a, selected in enumerate(row):
                values[f'p_{r}_{q}_{a}'] = selected
    return values
