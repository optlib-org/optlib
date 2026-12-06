import math
import random
from pyscipopt import Model, quicksum


parameter_schema = [
    {'name': 'num_sites', 'type': 'integer', 'default': 60, 'minimum': 18, 'maximum': 500, 'role': 'size', 'description': 'Number of candidate positions sampled from the area survey.'},
    {'name': 'quota_rank', 'type': 'number', 'default': 0.25, 'minimum': 0, 'maximum': 1, 'role': 'difficulty', 'description': 'Relative rank in the eligible area and size quota menu.'}
]

DATA_FIELDS = {
    'num_fixed_terminals': 'Count of required substation vertices.',
    'num_potential_terminals': 'Count of candidate turbine vertices.',
    'num_steiner_nodes': 'Count of optional cable-routing junction vertices.',
    'nodes': 'Graph vertex IDs in consecutive ascending order from zero.',
    'fixed_terminals': 'List of required substation vertex IDs.',
    'potential_terminals': 'Candidate vertex IDs in turbine-data order.',
    'steiner_nodes': 'List of optional cable junction vertex IDs.',
    'root': 'Vertex ID of the substation supplying connectivity flow.',
    'node_coordinates': 'Planar [east,north] coordinates in metres, indexed by vertex ID.',
    'cable_edges': 'Undirected cable connections [u,v] with u<v in lexicographic order.',
    'edge_costs': 'Cable investment in thousands of euros in cable_edges order.',
    'turbine_costs': 'Turbine and foundation investment in thousands of euros in potential_terminals order.',
    'annual_yields': 'Interference-free production in MWh/year in potential_terminals order.',
    'pairwise_interferences': 'Annual loss in MWh/year at candidate j from candidate i, indexed [i][j] in potential_terminals order.',
    'pair_distances': 'Euclidean separation in metres, with both axes in potential_terminals order.',
    'minimum_distance': 'Minimum permitted separation of installed turbines in metres.',
    'energy_quota': 'Minimum net farm energy production in MWh/year.',
    'survey': 'Synthetic area label, lease [east_min,north_min,east_max,north_max] and polygon [east,north] corners in metres, survey-ID-indexed coordinates [east,north] and depths in metres and zero-based cell_ids, initial_sampled and sampled survey IDs in initial and retained order, reserved installed survey IDs in cell order, prevailing downwind bearing clockwise from north in radians and wind_states rows [downwind bearing in radians,speed in m/s,annual frequency].'
}

SOLUTION_FIELDS = {
    'turbine_built': 'Binary turbine installation decisions in potential_terminals order.',
    'cable_arc_selected': 'Binary cable decisions [edge][orientation], forward then reverse for each stored edge.',
    'connectivity_flow': 'Terminal-demand flow [edge][orientation], forward then reverse for each stored edge.',
    'pair_activation': 'Dimensionless pair activations in lexicographic candidate index order i<j.',
    'total_interference': 'Farm-wide interference allowance in MWh/year.'
}


def _pairs(n):
    for i in range(n):
        for j in range(i + 1, n):
            yield i, j


def _arcs(edges):
    for e, (u, v) in enumerate(edges):
        yield e, u, v
        yield e, v, u


def _survey(area):
    region = ['A', 'B', 'C'].index(area)
    bays = [21, 41, 43][region]
    axis = (2 * region + 1) * math.pi / 8
    cosine, sine = math.cos(axis), math.sin(axis)

    def point(a, b):
        return [a * cosine - b * sine, a * sine + b * cosine]

    end = (bays - 1) * 1420.0 + 90.0
    polygon = [point(a, b) for a, b in [(-90, -850), (end, -850), (end, 850), (-90, 850)]]
    lease = [min(p[0] for p in polygon), min(p[1] for p in polygon),
             max(p[0] for p in polygon), max(p[1] for p in polygon)]
    coords, depths, membership = [], [], []
    for bay in range(bays):
        for lane in range(3):
            phase = 0.73 * bay + 1.17 * lane + region
            for k in range(6):
                da = 70.0 * (k + 0.5) / 6.0
                db = 40.0 * math.sin(phase + k * 2.3999632297)
                for sign in [-1, 1]:
                    a = bay * 1420.0 + sign * da
                    b = (lane - 1) * 800.0 + sign * db
                    z = b / 800.0
                    depth = (29.0 + 3.7 * math.sin(math.tau * a / 7600.0 + 1.6 * z + region)
                             + 2.6 * math.cos(math.tau * a / 4900.0 - 1.3 * z + 0.7 * region)
                             + 1.8 * math.sin(math.tau * a / 12300.0 + 2.8 * z))
                    coords.append(point(a, b))
                    depths.append(depth)
                    membership.append(bay)
    angles = [66, 69, 246, 249, 48, 132, 90, 270]
    strong = [v + 0.1 * region for v in [11.0, 11.6, 11.2, 11.5]]
    secondary = [[7.2, 7.4, 7.8, 7.6], [5.0, 5.3, 5.5, 5.2], [5.3, 5.4, 5.2, 5.1]][region]
    weights = [0.34, 0.26, 0.16, 0.08, 0.04, 0.04, 0.05, 0.03]
    states = [[(math.pi / 2 - axis - math.radians(angle)) % math.tau, speed, weight]
              for angle, speed, weight in zip(angles, strong + secondary, weights)]
    return {'area': area, 'lease': lease, 'polygon': polygon, 'coordinates': coords,
            'depths': depths, 'cell_ids': membership, 'prevailing': states[0][0], 'wind_states': states}


def _power(speed):
    return 15.0 * min(1.0, (speed / 12.0) ** 3)


def _overlap(wake, offset):
    rotor = 120.0
    if offset >= wake + rotor:
        return 0.0
    if offset <= wake - rotor:
        return 1.0
    chord = (offset * offset - (wake - rotor) * (wake + rotor)) / (2.0 * offset)
    height = math.sqrt(max(0.0, rotor * rotor - chord * chord))
    area = (rotor * rotor * math.atan2(height, chord)
            + wake * wake * math.atan2(height, offset - chord) - offset * height)
    return min(1.0, max(0.0, area / (math.pi * rotor * rotor)))


def _loss(dx, dy, weather):
    loss = 0.0
    for east, north, speed, power, hours in weather:
        along = dx * east + dy * north
        if along > 0.0:
            wake = 120.0 + 0.05 * along
            across = abs(dx * north - dy * east)
            if across < wake + 120.0:
                deficit = (1.0 - math.sqrt(0.2)) * (120.0 / wake) ** 2 * _overlap(wake, across)
                loss += hours * (power - _power(speed * (1.0 - deficit)))
    return loss


def _layout(survey, sampled, level):
    groups = [[[] for _ in range(3)] for _ in range(max(survey['cell_ids']) + 1)]
    for sid in sampled:
        groups[survey['cell_ids'][sid]][sid // 12 % 3].append(sid)
    middle = len(groups) // 2
    occupied = [c for c, lanes in enumerate(groups) if c == middle or any(lanes)]
    left = right = occupied.index(middle)
    while left and occupied[left] - occupied[left - 1] <= 2:
        left -= 1
    while right + 1 < len(occupied) and occupied[right + 1] - occupied[right] <= 2:
        right += 1
    component = [c for c in occupied[left:right + 1] if any(groups[c])]
    maximum = []
    for c in component:
        low, centre, high = groups[c]
        if low and high:
            maximum.extend([low[0], high[0]])
        else:
            maximum.append((centre or low or high)[0])
    if len(maximum) > level:
        return maximum
    if len(maximum) < level or len(component) < level:
        return []
    # At exactly the quota in gross units every chosen pair must be wake-free.
    paths = {1: []}
    previous = -2
    for c in component:
        following = {}
        for lane, pool in enumerate(groups[c]):
            if pool:
                for old, path in paths.items():
                    if c - previous > 1 or abs(lane - old) < 2:
                        following[lane] = path + [pool[0]]
                        break
        paths, previous = following, c
    return next(iter(paths.values()), [])


def _pick(rng, weights):
    ticket = rng.randrange(sum(weights))
    for i, weight in enumerate(weights):
        if ticket < weight:
            return i
        ticket -= weight


def _conditioned_sample(rng, bays, n, level):
    middle = bays // 2
    width = 3 * bays + 1
    base = 1 << width
    digit = base - 1
    free = [(1 + base) ** (3 * length) for length in range(bays + 1)]
    memo = {}

    def advance(c, state, mask):
        count, gap, sides = state
        if count < 0:
            return state
        if mask:
            double = (mask & 5) == 5
            count = min(level + 1, count + 1 + int(double))
            gap = 0
            if double or count > level:
                sides = 0
            elif sides and (mask & 2):
                sides = 3
            else:
                sides &= (mask & 1) | ((mask & 4) >> 1)
        else:
            if gap and c != middle:
                if c > middle:
                    return (-2, 0, 0)
                count, sides = 0, 3
            gap = int(c != middle)
            sides = 3 if sides else 0
        if c >= middle and (count > level or (count == level and sides)):
            return (-1, 0, 0)
        return (count, gap, sides)

    def polynomial(c, state):
        count, gap, sides = state
        if count == -1:
            return free[bays - c]
        if count == -2 or c == bays or count + 2 * (bays - c) < level:
            return 0
        # Swapping the two outer lanes preserves the number of feasible suffixes.
        state = (count, gap, 1 if sides == 2 else sides)
        key = (c, state)
        if key not in memo:
            memo[key] = sum(polynomial(c + 1, advance(c, state, mask)) << (width * mask.bit_count())
                            for mask in range(8))
        return memo[key]

    start = (0, 1, 3)
    counts = polynomial(0, start)
    limit = min(3 * bays, n)
    choose = [math.comb(12, j) for j in range(13)]
    # fill[p][s] counts s-position subsets occupying each of p specified patches.
    fill = [[0] * (n + 1) for _ in range(limit + 1)]
    fill[0][0] = 1
    for p in range(1, limit + 1):
        prev = fill[p - 1]
        for s in range(p, min(n, 12 * p) + 1):
            fill[p][s] = sum(choose[j] * prev[s - j] for j in range(1, min(12, s - p + 1) + 1))
    remaining = _pick(rng, [((counts >> (p * width)) & digit) * fill[p][n] for p in range(limit + 1)])
    state, pools = start, []
    for c in range(bays):
        weights = []
        for mask in range(8):
            rest = remaining - mask.bit_count()
            if rest < 0:
                weights.append(0)
            else:
                suffix = polynomial(c + 1, advance(c, state, mask))
                weights.append((suffix >> (rest * width)) & digit)
        mask = _pick(rng, weights)
        pools.extend(3 * c + j for j in range(3) if mask & (1 << j))
        state = advance(c, state, mask)
        remaining -= mask.bit_count()
    sampled, needed = [], n
    for index, pool in enumerate(pools):
        after = len(pools) - index - 1
        weights = [0] + [choose[j] * fill[after][needed - j] for j in range(1, min(12, needed) + 1)]
        size = _pick(rng, weights)
        sampled.extend(rng.sample(range(12 * pool, 12 * pool + 12), size))
        needed -= size
    rng.shuffle(sampled)
    return sampled


def _witness(data, installed):
    nodes, sites, root = data['nodes'], data['potential_terminals'], data['root']
    active = {sites[i] for i in installed} | {root}
    built = [int(v in active) for v in sites]
    witness = {f'y_{i}': bit for i, bit in enumerate(built)}
    adjacent = [[] for _ in nodes]
    for _, u, v in _arcs(data['cable_edges']):
        witness[f'x_{u}_{v}'] = 0
        witness[f'f_{u}_{v}'] = 0
        if u in active and v in active:
            adjacent[u].append(v)

    parent = [-1] * len(nodes)
    depth = [0] * len(nodes)
    parent[root] = root
    queue = [root]
    for u in queue:
        for v in adjacent[u]:
            if parent[v] == -1:
                parent[v] = u
                depth[v] = depth[u] + 1
                queue.append(v)
                witness[f'x_{u}_{v}'] = 1
    assert set(queue) == active
    for v in nodes:
        witness[f'h_{v}'] = depth[v]
        if v != root:
            witness[f'entered_{v}'] = int(parent[v] != -1)

    # Each child receives one unit for every installed turbine in its subtree.
    demand = [0] * len(nodes)
    for i, v in enumerate(sites):
        demand[v] = built[i]
    for v in reversed(queue[1:]):
        u = parent[v]
        witness[f'f_{u}_{v}'] = demand[v]
        demand[u] += demand[v]
    assert demand[root] == sum(built)

    losses = data['pairwise_interferences']
    charges = []
    for i, j in _pairs(len(sites)):
        product = built[i] * built[j]
        witness[f'm_{i}_{j}'] = product
        if product:
            assert data['pair_distances'][i][j] >= data['minimum_distance']
            charges.append(losses[i][j] + losses[j][i])
    witness['I'] = math.fsum(charges)
    gross = math.fsum(data['annual_yields'][i] for i in installed)
    assert gross - witness['I'] >= data['energy_quota']
    return witness


def generate_data(seed: int, profile: dict) -> dict:
    rng = random.Random(seed)
    n, rank = int(profile['num_sites']), float(profile['quota_rank'])
    area = rng.choice(['A', 'B', 'C'])
    survey = _survey(area)
    full = survey['coordinates']
    initial = rng.sample(range(len(full)), n)
    levels = [10, 20]
    if area != 'A':
        levels.append(40)
    if (area == 'B' and n >= 200) or (area == 'C' and n >= 500):
        levels.append(60)
    levels = [k for k in levels if k <= n]
    level = levels[math.floor(rank * (len(levels) - 1) + 0.5)]
    sampled = initial
    layout = _layout(survey, sampled, level)
    if not layout:
        sampled = _conditioned_sample(rng, max(survey['cell_ids']) + 1, n, level)
        layout = _layout(survey, sampled, level)
    survey['initial_sampled'], survey['sampled'], survey['reserved'] = initial, sampled, layout
    weather = [(math.sin(b), math.cos(b), v, _power(v), 8760.0 * w) for b, v, w in survey['wind_states']]
    gross = math.fsum(power * hours for _, _, _, power, hours in weather)
    centre = [math.fsum(p[a] for p in full) / len(full) for a in range(2)]
    coords = [centre] + [full[s] for s in sampled]
    nodes = list(range(n + 1))
    sites = nodes[1:]
    distances = [[math.dist(coords[u], coords[v]) for v in sites] for u in sites]
    losses = [[0.0] * n for _ in sites]
    for i, j in _pairs(n):
        u, v = sites[i], sites[j]
        dx, dy = coords[v][0] - coords[u][0], coords[v][1] - coords[u][1]
        losses[i][j] = _loss(dx, dy, weather)
        losses[j][i] = _loss(-dx, -dy, weather)
    edges, costs = [], []
    for u, v in _pairs(len(nodes)):
        distance = math.dist(coords[u], coords[v])
        if distance <= 3500.0:
            edges.append([u, v])
            costs.append(504.0 * distance / 1000.0)
    data = {'num_fixed_terminals': 1, 'num_potential_terminals': n, 'num_steiner_nodes': 0,
            'nodes': nodes, 'fixed_terminals': [0], 'potential_terminals': sites, 'steiner_nodes': [],
            'root': 0, 'node_coordinates': coords, 'cable_edges': edges, 'edge_costs': costs,
            'turbine_costs': [15000.0 + 220.0 * survey['depths'][s] for s in sampled],
            'annual_yields': [gross] * n, 'pairwise_interferences': losses, 'pair_distances': distances,
            'minimum_distance': 1200.0, 'energy_quota': level * gross, 'survey': survey}
    reserved = set(layout)
    data['feasibility_witness'] = _witness(data, [i for i, sid in enumerate(sampled) if sid in reserved])
    return data


def build_model(data: dict) -> Model:
    model = Model('WindFarm')
    nodes, sites, root = data['nodes'], data['potential_terminals'], data['root']
    fixed = set(data['fixed_terminals'])
    site_index = {v: i for i, v in enumerate(sites)}
    n, size = len(sites), len(nodes)
    capacity = len(fixed) + n
    yields, quota = data['annual_yields'], data['energy_quota']
    loss = data['pairwise_interferences']
    y = [model.addVar(name=f'y_{i}', vtype='B', lb=0, ub=1) for i in range(n)]
    h = [model.addVar(name=f'h_{v}', vtype='C', lb=0, ub=0 if v == root else size - 1) for v in nodes]
    interference = model.addVar(name='I', vtype='C', lb=0, ub=max(0.0, math.fsum(yields) - quota))
    model.addCons(quicksum(q * bit for q, bit in zip(yields, y)) - interference >= quota, name='quota')
    charges = []
    for i, j in _pairs(n):
        m = model.addVar(name=f'm_{i}_{j}', vtype='C', lb=0, ub=1)
        model.addCons(m >= y[i] + y[j] - 1, name=f'activation_{i}_{j}')
        coefficient = loss[i][j] + loss[j][i]
        if coefficient:
            charges.append(coefficient * m)
        if data['pair_distances'][i][j] < data['minimum_distance']:
            model.addCons(y[i] + y[j] <= 1, name=f'spacing_{i}_{j}')
    model.addCons(interference >= (quicksum(charges) if charges else 0), name='interference')
    incoming = [[] for _ in nodes]
    balance = [[] for _ in nodes]
    entered = {v: model.addVar(name=f'entered_{v}', vtype='C', lb=0, ub=1) for v in nodes if v != root}
    objective = []
    for e, u, v in _arcs(data['cable_edges']):
        x = model.addVar(name=f'x_{u}_{v}', vtype='B', lb=0, ub=int(v != root))
        f = model.addVar(name=f'f_{u}_{v}', vtype='C', lb=0, ub=capacity)
        incoming[v].append(x)
        balance[v].append(f)
        balance[u].append(-f)
        cost = data['edge_costs'][e]
        if v in site_index:
            i = site_index[v]
            cost = cost + data['turbine_costs'][i]
            model.addCons(x <= y[i], name=f'installation_{u}_{i}')
        objective.append(cost * x)
        model.addCons(f <= capacity * x, name=f'capacity_{u}_{v}')
        model.addCons(h[v] >= h[u] + 1 - size * (1 - x), name=f'order_{u}_{v}')
        if u != root:
            model.addCons(x <= entered[u], name=f'attachment_{u}_{v}')
    for v in nodes:
        if v != root:
            if incoming[v]:
                count = quicksum(incoming[v])
                model.addCons(count <= 1, name=f'parent_{v}')
                model.addCons(entered[v] == count, name=f'entrysum_{v}')
            else:
                model.addCons(entered[v] == 0, name=f'entrysum_{v}')
        if v == root:
            demand = -(len(fixed) - 1 + quicksum(y))
        elif v in site_index:
            demand = y[site_index[v]]
        else:
            demand = int(v in fixed)
        net = quicksum(balance[v]) if balance[v] else 0 * h[v]
        model.addCons(net == demand, name=f'balance_{v}')
    model.setObjective(quicksum(objective), 'minimize')
    return model


def solution_from_model(data, values) -> dict:
    n = data['num_potential_terminals']
    selected, flows = [], []
    for u, v in data['cable_edges']:
        selected.append([int(round(values[f'x_{u}_{v}'])), int(round(values[f'x_{v}_{u}']))])
        flows.append([float(values[f'f_{u}_{v}']), float(values[f'f_{v}_{u}'])])
    return {'turbine_built': [int(round(values[f'y_{i}'])) for i in range(n)],
            'cable_arc_selected': selected, 'connectivity_flow': flows,
            'pair_activation': [float(values[f'm_{i}_{j}']) for i, j in _pairs(n)],
            'total_interference': float(values['I'])}


def model_from_solution(data, solution) -> dict:
    values = {f'y_{i}': bit for i, bit in enumerate(solution['turbine_built'])}
    for e, (u, v) in enumerate(data['cable_edges']):
        for direction, (a, b) in enumerate(((u, v), (v, u))):
            values[f'x_{a}_{b}'] = solution['cable_arc_selected'][e][direction]
            values[f'f_{a}_{b}'] = solution['connectivity_flow'][e][direction]
    for (i, j), activation in zip(_pairs(data['num_potential_terminals']), solution['pair_activation']):
        values[f'm_{i}_{j}'] = min(1.0, activation)
    values['I'] = solution['total_interference']
    return values
