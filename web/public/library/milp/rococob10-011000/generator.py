import bisect
import itertools
import math
import random
import pyscipopt


parameter_schema = [
    {'name': 'node_count', 'type': 'integer', 'default': 10, 'minimum': 4, 'maximum': 80, 'role': 'size', 'description': 'Number of telecommunications sites.'},
    {'name': 'headroom', 'type': 'number', 'default': 1.15, 'minimum': 1.0, 'maximum': 1.8, 'role': 'difficulty', 'description': 'Factor applied to each positive directional capacity before rounding up.'}
]

DATA_FIELDS = {
    'number_of_nodes': 'Total number of network sites, in nodes.',
    'nodes': 'nodes[v] is the integer site identifier v, in ascending order starting at zero.',
    'number_of_bidirectional_arcs': 'Total number of physical links, counting both directions together.',
    'links': 'links[e] is the endpoint pair [i,j] in node identifiers with i < j. Links are in lexicographic order.',
    'choices_of_capacities': 'choices_of_capacities[e] lists positive equipment indices 1 through K for link e. Index 0 denotes its additional null choice.',
    'arc_capacities': 'arc_capacities[e][k][d] is traffic units per copy of configuration k on link e, from i to j for d=0 and j to i for d=1.',
    'link_costs': 'link_costs[e][k] is the joint installation tariff in benchmark cost units per copy of configuration k on physical link e.',
    'minimum_multipliers': 'minimum_multipliers[e][k] is the minimum integer number of copies for selected configuration k on link e.',
    'maximum_multipliers': 'maximum_multipliers[e][k] is the maximum integer number of copies for selected configuration k on link e before the variant restriction.',
    'number_of_demands': 'Total number of demand records, counting separate records with identical endpoints.',
    'demands': 'demands[h] is [origin node, destination node, positive quantity in traffic units] for demand h.',
    'sites': 'sites[v] is [east coordinate in km, north coordinate in km, regional hub flag] for node v, with 1 denoting a hub.',
    'subscribers': 'subscribers[g] is [smaller-to-larger count, larger-to-smaller count] of active one-unit subscriptions for the g-th lexicographically sorted distinct unordered demand pair.',
    'equipment_risk': 'equipment_risk[e][k] is the binary risk indicator for configuration k of link e, with 1 denoting risky equipment.'
}

SOLUTION_FIELDS = {
    'selected_configuration': 'selected_configuration[e] is the chosen configuration index on physical link e, with 0 denoting null.',
    'capacity_multiplier': 'capacity_multiplier[e] is the integer number of copies of the selected configuration on physical link e.',
    'demand_path': 'demand_path[h] is the ordered list of directed [tail node, head node] arcs carrying demand h from origin to destination.'
}


def _pair(i, j):
    return [min(i, j), max(i, j)]


def _pairs(demands):
    ordered = sorted(_pair(p, q) for p, q, amount in demands)
    return [pair for pair, group in itertools.groupby(ordered)]


def _reverse(path):
    return [[j, i] for i, j in reversed(path)]


def _record_paths(demands, pairs, paths):
    records = []
    for p, q, amount in demands:
        path = paths[bisect.bisect_left(pairs, _pair(p, q))]
        records.append([arc[:] for arc in path] if p < q else _reverse(path))
    return records


def _ring_path(s, t, n):
    forward = t - s
    step = 1 if forward <= n - forward else -1
    nodes = [(s + step * h) % n for h in range(min(forward, n - forward) + 1)]
    return [[i, j] for i, j in zip(nodes, nodes[1:])]


def _states(data, e):
    choices = [0] + data['choices_of_capacities'][e]
    lower = data['minimum_multipliers'][e]
    upper = data['maximum_multipliers'][e]
    for k in choices:
        if lower[k] > 0:
            return [[k, lower[k]]]
    return [[k, r] for k in choices for r in range(lower[k], min(1, upper[k]) + 1)]


def _zname(e, k, r):
    return f'z_{e}_{k}_{r}'


def _xname(g, a):
    return f'x_{g}_{a // 2}_{a % 2}'


def _arcs(links):
    return [arc for i, j in links for arc in ([i, j], [j, i])]


def generate_data(seed: int, profile: dict) -> dict:
    rng = random.Random(seed)
    n = int(profile['node_count'])
    headroom = float(profile['headroom'])
    nodes = list(range(n))
    regions = (n + 3) // 4
    radius = 10 * regions
    sites = []
    for v in nodes:
        angle = math.tau * (v // 4) / regions
        east = radius * math.cos(angle) + rng.randint(-6, 6)
        north = radius * math.sin(angle) + rng.randint(-6, 6)
        sites.append([east, north, int(v % 4 == 0)])

    def length(pair):
        i, j = pair
        return math.hypot(sites[i][0] - sites[j][0], sites[i][1] - sites[j][1])

    all_pairs = [[i, j] for i in nodes for j in range(i + 1, n)]
    ring = [[i, i + 1] for i in range(n - 1)] + [[0, n - 1]]
    chords = [pair for pair in all_pairs if pair not in ring]
    chords.sort(key=lambda p: (length(p) / (1 + sites[p[0]][2] + sites[p[1]][2]), p))
    links = sorted(ring + chords[:8])
    m = len(links)

    pairs = [[i, i + 1] for i in range(0, n - 1, 2)]
    if n % 2:
        pairs.append([0, n - 1])
    pool = [pair for pair in all_pairs if pair not in pairs]
    weights = [(1 + sites[i][2] + sites[j][2]) * (1 + int(i // 4 != j // 4)) for i, j in pool]
    target = min(len(all_pairs), 18 + n // 2)
    for unused in range(target - len(pairs)):
        index = rng.choices(range(len(pool)), weights=weights, k=1)[0]
        pairs.append(pool.pop(index))
        weights.pop(index)
    pairs.sort()
    paths = [_ring_path(s, t, n) for s, t in pairs]
    existing = rng.randrange(m)
    copies = [2 if e == existing else 1 for e in range(m)]

    subscribers = []
    demands = []
    for s, t in pairs:
        counts = []
        for p, q in ([s, t], [t, s]):
            count = rng.choice([27, 73, 128, 187]) if rng.randrange(2) == 0 else rng.randint(1, 191)
            counts.append(count)
            if count >= 2 and rng.randrange(4) == 0:
                first = rng.randint(1, count - 1)
                demands.extend([[p, q, first], [p, q, count - first]])
            else:
                demands.append([p, q, count])
        subscribers.append(counts)

    record_paths = _record_paths(demands, pairs, paths)
    loads = [[0, 0] for link in links]
    for demand, path in zip(demands, record_paths):
        for i, j in path:
            e = bisect.bisect_left(links, _pair(i, j))
            loads[e][int(i > j)] += demand[2]

    ratings = [32, 64, 128, 256, 480, 960, 1440, 1920]
    top = len(ratings)
    choices = [list(range(1, top + 1)) for link in links]
    capacities = []
    costs = []
    minima = []
    maxima = []
    risks = []
    for e, link in enumerate(links):
        base_cost = 100 + 5 * length(link)
        row = [[0, 0]]
        for k in choices[e]:
            nominal = ratings[k - 1]
            sizes = [max(nominal, load) for load in loads[e]] if k == top else [nominal, nominal]
            row.append([math.ceil(headroom * size) for size in sizes])
        capacities.append(row)
        costs.append([0] + [round(base_cost * (1 + k / 2)) for k in choices[e]])
        minima.append([0] * (top + 1))
        maxima.append([0, 3] + [1] * (top - 1))
        risks.append([0] + [int(k % 2 == 0) for k in choices[e]])
    minima[existing][top] = copies[existing]
    maxima[existing][top] = copies[existing]
    data = {'number_of_nodes': n, 'nodes': nodes, 'number_of_bidirectional_arcs': m,
            'links': links, 'choices_of_capacities': choices, 'arc_capacities': capacities,
            'link_costs': costs, 'minimum_multipliers': minima, 'maximum_multipliers': maxima,
            'number_of_demands': len(demands), 'demands': demands, 'sites': sites,
            'subscribers': subscribers, 'equipment_risk': risks}
    planted = {'selected_configuration': [top] * m, 'capacity_multiplier': copies, 'demand_path': record_paths}
    data['feasibility_witness'] = model_from_solution(data, planted)
    return data


def build_model(data: dict) -> pyscipopt.Model:
    model = pyscipopt.Model('rococo011000')
    total = pyscipopt.quicksum
    n = data['number_of_nodes']
    links = data['links']
    arcs = _arcs(links)
    pairs = _pairs(data['demands'])
    traffic = [[0, 0] for pair in pairs]
    for p, q, amount in data['demands']:
        g = bisect.bisect_left(pairs, _pair(p, q))
        traffic[g][int(p > q)] += amount

    installed = []
    tariff = []
    for e in range(len(links)):
        states = _states(data, e)
        z = [model.addVar(name=_zname(e, k, r), vtype='B', lb=0, ub=1) for k, r in states]
        model.addCons(total(z) == 1, name=f'choose_{e}')
        tariff.extend(data['link_costs'][e][k] * r * var for (k, r), var in zip(states, z))
        for d in range(2):
            installed.append(total(data['arc_capacities'][e][k][d] * r * var for (k, r), var in zip(states, z)))

    outgoing = [[] for v in data['nodes']]
    incoming = [[] for v in data['nodes']]
    for a, (i, j) in enumerate(arcs):
        outgoing[i].append(a)
        incoming[j].append(a)
    routes = []
    for g, (s, t) in enumerate(pairs):
        x = [model.addVar(name=_xname(g, a), vtype='B', lb=0, ub=1) for a in range(len(arcs))]
        routes.append(x)
        u = [model.addVar(name=f'u_{g}_{v}', vtype='C', lb=0, ub=0 if v == s else n - 1) for v in data['nodes']]
        for v in data['nodes']:
            terms = [x[a] for a in outgoing[v]] + [-x[a] for a in incoming[v]]
            if terms:
                model.addCons(total(terms) == int(v == s) - int(v == t), name=f'balance_{g}_{v}')
        for a, (i, j) in enumerate(arcs):
            model.addCons(u[j] - u[i] >= 1 - n * (1 - x[a]), name=f'order_{g}_{a // 2}_{a % 2}')
    for a in range(len(arcs)):
        terms = [forward * routes[g][a] + reverse * routes[g][a ^ 1] for g, (forward, reverse) in enumerate(traffic)]
        if terms:
            model.addCons(total(terms) <= installed[a], name=f'capacity_{a // 2}_{a % 2}')
    model.setObjective(total(tariff), 'minimize')
    return model


def solution_from_model(data, values) -> dict:
    selected = []
    copies = []
    for e in range(len(data['links'])):
        k, r = next(state for state in _states(data, e) if values[_zname(e, *state)] > 0.5)
        selected.append(k)
        copies.append(r)
    pairs = _pairs(data['demands'])
    arcs = _arcs(data['links'])
    paths = []
    for g, (s, t) in enumerate(pairs):
        successor = [None] * data['number_of_nodes']
        for a, (i, j) in enumerate(arcs):
            if values[_xname(g, a)] > 0.5:
                successor[i] = j
        path = []
        v = s
        while v != t:
            w = successor[v]
            if w is None or len(path) >= len(successor) - 1:
                raise ValueError('Routing values do not define an endpoint path.')
            path.append([v, w])
            v = w
        paths.append(path)
    return {'selected_configuration': selected, 'capacity_multiplier': copies,
            'demand_path': _record_paths(data['demands'], pairs, paths)}


def model_from_solution(data, solution) -> dict:
    values = {}
    for e in range(len(data['links'])):
        chosen = [solution['selected_configuration'][e], solution['capacity_multiplier'][e]]
        states = _states(data, e)
        if chosen not in states:
            raise ValueError('Illegal configuration or copy count.')
        for k, r in states:
            values[_zname(e, k, r)] = int([k, r] == chosen)
    pairs = _pairs(data['demands'])
    paths = [None] * len(pairs)
    for h, (p, q, amount) in enumerate(data['demands']):
        g = bisect.bisect_left(pairs, _pair(p, q))
        path = solution['demand_path'][h]
        canonical = path if p < q else _reverse(path)
        if paths[g] is not None and paths[g] != canonical:
            raise ValueError('Demand records disagree on their shared path.')
        paths[g] = canonical
    arcs = _arcs(data['links'])
    for g, path in enumerate(paths):
        s, t = pairs[g]
        visited = {s}
        v = s
        for i, j in path:
            if i != v or j in visited or [i, j] not in arcs:
                raise ValueError('Demand path must follow adjacent arcs without repeating a node.')
            visited.add(j)
            v = j
        if v != t:
            raise ValueError('Demand path ends at the wrong node.')
        for a, arc in enumerate(arcs):
            values[_xname(g, a)] = int(arc in path)
    return values
