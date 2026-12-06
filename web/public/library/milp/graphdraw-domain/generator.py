import math
import random
import pyscipopt


DATA_FIELDS = {
    'canvas': 'Greatest outline coordinate B in grid units on either axis. The least coordinate is 1.',
    'clearance': 'Required outline gap in grid units on the certified separation axis of each symbol pair.',
    'symbols': 'Records in zero-based symbol-ID order. Each has a core or detail role and an extent [width, height] in grid units.',
    'connections': 'Undirected connections in edge-ID order. Each [i, j] gives two zero-based symbol IDs with i < j, joined at their centers.'
}

SOLUTION_FIELDS = {
    'positions': 'Integer lower-left [horizontal, vertical] coordinates in grid units, in symbol-ID order.'
}


def _name(family, *indices):
    return family + '_' + '_'.join(str(k) for k in indices)


def _geometry(data):
    canvas = data['canvas']
    gap = data['clearance']
    extent = [symbol['extent'] for symbol in data['symbols']]
    coord_ub = [[canvas - size for size in axes] for axes in extent]
    offset = [[(extent[i][a] - extent[j][a]) / 2 for a in range(2)]
              for i, j in data['connections']]
    return {
        'coord_ub': coord_ub,
        'target': [[(hi + 1) / 2 for hi in axes] for axes in coord_ub],
        'center_ub': [[(hi - 1) / 2 for hi in axes] for axes in coord_ub],
        'big_m': [[canvas + size + gap for size in axes] for axes in extent],
        'offset': offset,
        'dist_ub': [[canvas + abs(delta) for delta in axes] for axes in offset],
        'length': [[gap + (extent[i][a] + extent[j][a]) / 2 for a in range(2)]
                   for i, j in data['connections']],
        'dist_weight': 2 * (canvas + 1),
        'center_weight': 1
    }


def model_from_solution(data, solution) -> dict:
    symbols = data['symbols']
    gap = data['clearance']
    pos = solution['positions']
    values = {}
    for i in range(len(symbols)):
        for a in range(2):
            values[_name('x', i, a)] = pos[i][a]
        for j in range(i + 1, len(symbols)):
            chosen = False
            for a in range(2):
                for s, (u, v) in enumerate(((i, j), (j, i))):
                    fits = pos[u][a] + symbols[u]['extent'][a] + gap <= pos[v][a]
                    take = fits and not chosen
                    values[_name('zV', i, j, a, s)] = int(take)
                    chosen = chosen or take
            if not chosen:
                raise ValueError(f'Symbols {i} and {j} lack the required clearance')
    return values


def solution_from_model(data, values) -> dict:
    return {'positions': [[int(round(values[_name('x', i, a)])) for a in range(2)]
                          for i in range(len(data['symbols']))]}


def _planted_witness(data, positions):
    geom = _geometry(data)
    values = model_from_solution(data, {'positions': positions})
    midpoint = (data['canvas'] + 1) / 2
    centers = [[positions[i][a] + symbol['extent'][a] / 2 for a in range(2)]
               for i, symbol in enumerate(data['symbols'])]
    displacement = 0
    route_length = 0
    for i, axes in enumerate(positions):
        for a, coord in enumerate(axes):
            deviation = abs(coord - geom['target'][i][a])
            if not 1 <= coord <= geom['coord_ub'][i][a] or deviation > geom['center_ub'][i][a]:
                raise ValueError('Planted symbol exceeds its coordinate or displacement bound')
            values[_name('center', i, a)] = deviation
            displacement += abs(centers[i][a] - midpoint)
    for e, (i, j) in enumerate(data['connections']):
        for a in range(2):
            distance = abs(positions[i][a] - positions[j][a] + geom['offset'][e][a])
            if distance > geom['dist_ub'][e][a]:
                raise ValueError('Planted connection exceeds its distance bound')
            values[_name('dist', e, a)] = distance
            route_length += abs(centers[i][a] - centers[j][a])

    # Check the completed allowances against the weighted cost of the physical centers.
    w = geom['dist_weight']
    c = geom['center_weight']
    witness_cost = (w * sum(values[_name('dist', e, a)] for e in range(len(data['connections'])) for a in range(2))
                    + c * sum(values[_name('center', i, a)] for i in range(len(positions)) for a in range(2)))
    if witness_cost != w * route_length + c * displacement:
        raise ValueError('Planted objective differs from the geometric placement cost')
    return values


def generate_data(seed: int, profile: dict) -> dict:
    n = int(profile['symbols'])
    if not 3 <= n <= 80:
        raise ValueError('symbols must be between 3 and 80 inclusive')
    rng = random.Random(seed)
    cols = math.ceil(math.sqrt(9 * n / 10))
    rows = (n + cols - 1) // cols
    order = list(range(n))
    rng.shuffle(order)
    positions = [[] for i in range(n)]
    for slot, i in enumerate(order):
        positions[i] = [1 + 14 * (slot % cols), 1 + 10 * (slot // cols)]

    cores = (n + 1) // 2
    connections = [[0, 1]]
    for i in range(2, cores):
        u, v = rng.choice(connections)
        connections.extend([[u, i], [v, i]])
    core_edge_count = len(connections)
    for i in range(cores, n):
        u, v = connections[rng.randrange(core_edge_count)]
        connections.extend([[u, i], [v, i]])

    symbols = []
    for i in range(n):
        if i < cores:
            role = 'core'
            extent = [rng.randint(9, 11), rng.randint(6, 8)]
        else:
            role = 'detail'
            extent = [rng.randint(9, 13), rng.randint(5, 9)]
        symbols.append({'role': role, 'extent': extent})
    data = {'canvas': max(14 * cols, 10 * rows), 'clearance': 1,
            'symbols': symbols, 'connections': connections}
    data['feasibility_witness'] = _planted_witness(data, positions)
    return data


def build_model(data: dict) -> pyscipopt.Model:
    model = pyscipopt.Model('graphdraw')
    geom = _geometry(data)
    canvas = data['canvas']
    n = len(data['symbols'])
    x = {}
    center = {}
    z = {}
    dist = {}
    for i in range(n):
        for a in range(2):
            x[i, a] = model.addVar(name=_name('x', i, a), vtype='I', lb=1, ub=geom['coord_ub'][i][a])
            center[i, a] = model.addVar(name=_name('center', i, a), vtype='C', lb=0, ub=geom['center_ub'][i][a])
            for s, sign in enumerate((1, -1)):
                model.addCons(center[i, a] - sign * x[i, a] >= -sign * geom['target'][i][a],
                              name=_name('centerDistAxis', i, a, s))
    model.addCons(pyscipopt.quicksum(center.values()) >= 3 * n, name='CenterDistSumLB')

    for i in range(n):
        for j in range(i + 1, n):
            choices = []
            for a in range(2):
                for s in range(2):
                    z[i, j, a, s] = model.addVar(name=_name('zV', i, j, a, s), vtype='B', lb=0, ub=1)
                    choices.append(z[i, j, a, s])
                model.addCons(x[j, a] - x[i, a] - geom['big_m'][i][a] * z[i, j, a, 0] >= -canvas,
                              name=_name('axisVdifLB', i, j, a))
                model.addCons(x[i, a] - x[j, a] - geom['big_m'][j][a] * z[i, j, a, 1] >= -canvas,
                              name=_name('axisVdifRT', i, j, a))
            model.addCons(pyscipopt.quicksum(choices) == 1, name=_name('choose', i, j))

    for i in range(n):
        for j in range(i + 1, n):
            for k in range(j + 1, n):
                for a in range(2):
                    for s in range(2):
                        model.addCons(z[i, j, a, s] + z[j, k, a, s] + z[i, k, a, 1 - s] <= 2,
                                      name=_name('triangle', i, j, k, a, s))

    for e, (i, j) in enumerate(data['connections']):
        lengths = geom['length'][e]
        for a in range(2):
            dist[e, a] = model.addVar(name=_name('dist', e, a), vtype='C', lb=0, ub=geom['dist_ub'][e][a])
            for s, sign in enumerate((1, -1)):
                model.addCons(dist[e, a] - sign * (x[i, a] - x[j, a]) >= sign * geom['offset'][e][a],
                              name=_name('compDistAxis', e, a, s))
            b = 1 - a
            model.addCons(dist[e, a] + lengths[a] * (z[i, j, b, 0] + z[i, j, b, 1]) >= lengths[a],
                          name=_name('DistAxisLB', e, a))
        model.addCons(dist[e, 0] + dist[e, 1] >= min(lengths), name=_name('DistSumLB', e))

    model.setObjective(geom['dist_weight'] * pyscipopt.quicksum(dist.values())
                       + geom['center_weight'] * pyscipopt.quicksum(center.values()), 'minimize')
    return model
