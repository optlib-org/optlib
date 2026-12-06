import heapq
import math
import random
import pyscipopt


parameter_schema = [
    {'name': 'junctions', 'type': 'integer', 'default': 128, 'minimum': 16, 'maximum': 1024, 'role': 'size', 'description': 'Number of road junctions.'},
    {'name': 'relative_tolerance', 'type': 'number', 'default': 0.0001, 'minimum': 0, 'maximum': 0.001, 'role': 'difficulty', 'description': 'Fraction of experienced delay allowed as equilibrium slack on an above-threshold arc.'}
]

DATA_FIELDS = {
    'num_nodes': 'Number of distinct junctions appearing as arc endpoints.',
    'num_arcs': 'Number of distinct directed road arcs.',
    'num_od_pairs': 'Number of distinct ordered origin-destination markets.',
    'nodes': 'nodes[v] is the junction identifier at node position v.',
    'arcs': 'arcs[a] gives the ordered [tail, head] junction identifiers for directed arc a.',
    'od_pairs': 'od_pairs[k] gives the ordered [origin, destination] junction identifiers for commodity k.',
    'system_optimal_flows': 'system_optimal_flows[k][str(a)] is commodity k traffic on arc a in vehicles per hour at minimum total travel time. Missing entries mean zero.',
    'arc_delays': 'arc_delays[a] is travel time in minutes per vehicle on arc a at aggregate system-optimal flow.',
    'epsilon': 'epsilon[k][str(a)] is the equilibrium allowance in minutes for commodity k on arc a. Missing entries mean zero.',
    'min_flow': 'Strict threshold for used traffic in vehicles per hour.',
    'max_toll': 'Maximum charge on one selected directed arc in equivalent travel minutes.',
    'coordinates': 'coordinates[v] gives the east and north coordinates in kilometers at node position v.',
    'lanes': 'lanes[a] is the number of traffic lanes in the direction of arc a.',
    'demand': 'demand[k] is traffic entering at the origin and leaving at the destination of commodity k in vehicles per hour.',
    'free_time': 'free_time[a] is travel time in minutes per vehicle on arc a at zero flow.',
    'slope': 'slope[a] is the increase in travel minutes on arc a per additional vehicle per hour.'
}

SOLUTION_FIELDS = {
    'toll_selected': 'toll_selected[a] is one if directed arc a is selected for tolling and zero otherwise.',
    'toll_charge': 'toll_charge[a] is the charge for traversing arc a in equivalent minutes, common to all commodities.',
    'node_potential': 'node_potential[k][v] is the equilibrium potential in minutes for commodity k at node position v.'
}


def _spacing(rng):
    # One tick represents 0.00001 minute at nominal traversal speed.
    ticket = rng.randrange(56384)
    for ticks, mass in [(371000, 1454), (543000, 827), (286000, 540), (106000, 516), (119000, 470), (58000, 458)]:
        if ticket < mass:
            return ticks
        ticket -= mass
    quantiles = [(0, 1316), (0.05, 36000), (0.25, 108000), (0.5, 240000), (0.75, 498000), (0.95, 1818000), (1, 9507000)]
    u = rng.random()
    for (lo, left), (hi, right) in zip(quantiles, quantiles[1:]):
        if u <= hi:
            return round(left + (right - left) * (u - lo) / (hi - lo))


def _axis(rng, count):
    positions = [0]
    for _ in range(1, count):
        positions.append(positions[-1] + _spacing(rng))
    return positions


def _weighted_index(rng, weights):
    ticket = rng.randrange(sum(weights))
    for i, weight in enumerate(weights):
        if ticket < weight:
            return i
        ticket -= weight


def _markets(rng, n, width):
    dest_weight = [4 if 2 * width <= 3 * (2 * (v % width) + 1) <= 4 * width else 1 for v in range(n)]
    origin_weight = [4 if v % width in (0, width - 1) else 1 for v in range(n)]
    total = sum(dest_weight)
    remaining = [origin_weight[v] * (total - dest_weight[v]) for v in range(n)]
    excluded = [{v} for v in range(n)]
    pairs = [[0, width + 1]]
    excluded[0].add(width + 1)
    remaining[0] -= origin_weight[0] * dest_weight[width + 1]
    count = math.isqrt(121 * n - 1) // 5 + 1
    for _ in range(1, count):
        origin = _weighted_index(rng, remaining)
        destination = _weighted_index(rng, [0 if v in excluded[origin] else w for v, w in enumerate(dest_weight)])
        pairs.append([origin, destination])
        excluded[origin].add(destination)
        remaining[origin] -= origin_weight[origin] * dest_weight[destination]
    return pairs


def _assignment(origin, destination, demand, incoming, outgoing, length, lanes):
    distance = [math.inf] * len(incoming)
    distance[destination] = 0
    queue = [(0, destination)]
    order = []
    while queue:
        cost, v = heapq.heappop(queue)
        if cost != distance[v]:
            continue
        order.append(v)
        for u, a in incoming[v]:
            candidate = cost + length[a]
            if candidate < distance[u]:
                distance[u] = candidate
                heapq.heappush(queue, (candidate, u))
    traffic = [0.0] * len(incoming)
    traffic[origin] = demand
    flow = {}
    for u in reversed(order):
        if u == destination or traffic[u] == 0:
            continue
        exits = [(v, a) for v, a in outgoing[u] if distance[u] == length[a] + distance[v]]
        lane_count = sum(lanes[a] for v, a in exits)
        for v, a in exits:
            flow[str(a)] = traffic[u] * lanes[a] / lane_count
            traffic[v] += flow[str(a)]
    return flow, [d / 100000 for d in distance]


def generate_data(seed: int, profile: dict) -> dict:
    rng = random.Random(seed)
    n = int(profile['junctions'])
    tolerance = float(profile['relative_tolerance'])
    width = math.isqrt(n)
    east = _axis(rng, width)
    north = _axis(rng, (n + width - 1) // width)
    coordinates = [[east[v % width] / 200000, north[v // width] / 200000] for v in range(n)]
    arcs = []
    length = []
    for u in range(n):
        row, col = divmod(u, width)
        neighbors = []
        if col + 1 < width and u + 1 < n and (col != width // 2 - 1 or row % 3 == 0):
            neighbors.append((u + 1, east[col + 1] - east[col]))
        if u + width < n:
            neighbors.append((u + width, north[row + 1] - north[row]))
        for v, ticks in neighbors:
            arcs.extend([[u, v], [v, u]])
            length.extend([ticks, ticks])
    nodes = sorted({v for arc in arcs for v in arc})
    incoming = [[] for _ in nodes]
    outgoing = [[] for _ in nodes]
    lanes = []
    for a, (u, v) in enumerate(arcs):
        incoming[v].append((u, a))
        outgoing[u].append((v, a))
        if (u, v) in ((0, 1), (1, width + 1)):
            lanes.append(1)
        elif (u, v) in ((0, width), (width, width + 1)):
            lanes.append(3)
        else:
            lanes.append(rng.randint(1, 3))
    pairs = _markets(rng, n, width)
    demand = [rng.randint(100, 900) for _ in pairs]
    flows = []
    potentials = []
    load = [0.0] * len(arcs)
    for k, (origin, destination) in enumerate(pairs):
        flow, potential = _assignment(origin, destination, demand[k], incoming, outgoing, length, lanes)
        flows.append(flow)
        potentials.append(potential)
        for key, volume in flow.items():
            load[int(key)] += volume
    free_time = []
    slope = []
    delays = []
    charges = []
    for a, volume in enumerate(load):
        minutes = length[a] / 100000
        g = 0.36 / lanes[a] if volume > 0 else 0.0
        # The derivative of total arc travel time at this load equals its nominal time.
        free_time.append(minutes * (1 - 2 * g))
        slope.append(g * minutes / volume if volume > 0 else minutes / 900)
        charges.append(volume * slope[a])
        delays.append(free_time[a] + charges[a])
    threshold = 0.001
    epsilon = [{key: tolerance * delays[int(key)] for key, volume in flow.items() if volume > threshold} for flow in flows]
    data = {
        'num_nodes': len(nodes), 'num_arcs': len(arcs), 'num_od_pairs': len(pairs),
        'nodes': nodes, 'arcs': arcs, 'od_pairs': pairs, 'system_optimal_flows': flows,
        'arc_delays': delays, 'epsilon': epsilon, 'min_flow': threshold, 'max_toll': 1000,
        'coordinates': coordinates, 'lanes': lanes, 'demand': demand, 'free_time': free_time, 'slope': slope
    }
    data['feasibility_witness'] = model_from_solution(data, {
        'toll_selected': [1] * len(arcs), 'toll_charge': charges, 'node_potential': potentials
    })
    return data


def _endpoints(data):
    position = {node: v for v, node in enumerate(data['nodes'])}
    return [(position[i], position[j]) for i, j in data['arcs']]


def _used_lower(data, k, a):
    key = str(a)
    if data['system_optimal_flows'][k].get(key, 0) > data['min_flow']:
        return data['arc_delays'][a] - data['epsilon'][k].get(key, 0)
    return None


def build_model(data: dict) -> pyscipopt.Model:
    model = pyscipopt.Model('stockholm')
    cap = data['max_toll']
    delays = data['arc_delays']
    nodes = data['nodes']
    bound = (len(nodes) - 1) * (max(delays) + cap)
    endpoints = _endpoints(data)
    y = []
    t = []
    for a in range(data['num_arcs']):
        y.append(model.addVar(name=f'y_{a}', vtype='B', lb=0, ub=1))
        t.append(model.addVar(name=f't_{a}', vtype='C', lb=0, ub=cap))
        model.addCons(t[a] <= cap * y[a], name=f'link_{a}')
    for k, (_, destination) in enumerate(data['od_pairs']):
        p = []
        for v, node in enumerate(nodes):
            limit = 0 if node == destination else bound
            p.append(model.addVar(name=f'p_{k}_{v}', vtype='C', lb=-limit, ub=limit))
        for a, (i, j) in enumerate(endpoints):
            difference = p[i] - p[j] - t[a]
            model.addCons(difference <= delays[a], name=f'equilibrium_{k}_{a}')
            lower = _used_lower(data, k, a)
            if lower is not None:
                model.addCons(difference >= lower, name=f'usage_{k}_{a}')
    model.setObjective(pyscipopt.quicksum(y), 'minimize')
    return model


def _continuous_rows(data, endpoints, selected):
    # Continuous coordinates are charges followed by commodity-major potentials.
    for a, bit in enumerate(selected):
        yield [(a, -1)], 0
        yield [(a, 1)], data['max_toll'] * bit
    for k in range(data['num_od_pairs']):
        offset = len(selected) + k * data['num_nodes']
        for a, (i, j) in enumerate(endpoints):
            yield [(offset + i, 1), (offset + j, -1), (a, -1)], data['arc_delays'][a]
            lower = _used_lower(data, k, a)
            if lower is not None:
                yield [(offset + i, -1), (offset + j, 1), (a, 1)], -lower


def _valid(data, endpoints, selected, point):
    if any(not 0 <= point[a] <= bit * data['max_toll'] for a, bit in enumerate(selected)):
        return False
    return all(math.fsum(sign * point[j] for j, sign in terms) <= rhs + 1e-9
               for terms, rhs in _continuous_rows(data, endpoints, selected))


def _refit(data, endpoints, selected, initial, anchors):
    # Solve continuous feasibility at fixed selections. Corrections around the
    # incumbent are differences of nonnegative variables. Fixed coordinates have none.
    m = len(selected)
    point = initial.copy()
    fixed = set(anchors)
    for a, bit in enumerate(selected):
        point[a] = min(max(0.0, point[a]), data['max_toll'] * bit)
        if not bit:
            fixed.add(a)
    if _valid(data, endpoints, selected, point):
        return point
    ratios = [x.as_integer_ratio() for x in point]
    rows = []
    basis = []
    first_slack = 2 * len(point)
    for terms, rhs in _continuous_rows(data, endpoints, selected):
        numerator, denominator = rhs.as_integer_ratio()
        scale = max([denominator] + [ratios[j][1] for j, sign in terms])
        constant = -numerator * (scale // denominator)
        slack = first_slack + len(rows)
        row = {slack: scale}
        for j, sign in terms:
            num, den = ratios[j]
            constant += sign * num * (scale // den)
            if j not in fixed:
                row[2 * j] = sign * scale
                row[2 * j + 1] = -sign * scale
        row[-1] = constant
        rows.append(row)
        basis.append(slack)
    # Each sparse equation has a positive basic coefficient. A positive constant
    # means a negative basic value. Bland's dual-simplex pivots use integer row
    # operations so cancellation cannot change a feasibility or pivot sign.
    while True:
        leaving = min((i for i, row in enumerate(rows) if row.get(-1, 0) > 0), key=lambda i: basis[i], default=None)
        if leaving is None:
            break
        row = rows[leaving]
        entering = min((j for j, c in row.items() if j >= 0 and c < 0), default=None)
        if entering is None:
            return None
        pivot_row = {j: -c for j, c in row.items() if c}
        pivot = pivot_row[entering]
        rows[leaving] = pivot_row
        basis[leaving] = entering
        for i, other in enumerate(rows):
            factor = other.get(entering, 0)
            if i == leaving or not factor:
                continue
            divisor = math.gcd(pivot, factor)
            left, right = pivot // divisor, factor // divisor
            updated = {j: left * c for j, c in other.items()}
            for j, c in pivot_row.items():
                updated[j] = updated.get(j, 0) - right * c
            common = math.gcd(*updated.values())
            rows[i] = {j: c // common for j, c in updated.items() if c}
    for j, row in zip(basis, rows):
        if j < first_slack:
            index = j // 2
            num, den = ratios[index]
            basic = row[j]
            correction = row.get(-1, 0) if j % 2 else -row.get(-1, 0)
            point[index] = (num * basic + correction * den) / (den * basic)
    if not _valid(data, endpoints, selected, point):
        raise ArithmeticError('Continuous certificate failed export validation.')
    return point


def _pack(data, selected, point):
    m = len(selected)
    n = data['num_nodes']
    return {'toll_selected': selected, 'toll_charge': point[:m],
            'node_potential': [point[m + k * n:m + (k + 1) * n] for k in range(data['num_od_pairs'])]}


def solution_from_model(data, values) -> dict:
    m, n = data['num_arcs'], data['num_nodes']
    selected = [round(values[f'y_{a}']) for a in range(m)]
    initial = [float(values[f't_{a}']) for a in range(m)]
    anchors = []
    for k, (_, destination) in enumerate(data['od_pairs']):
        v_dest = data['nodes'].index(destination)
        offset = values[f'p_{k}_{v_dest}']
        anchors.append(m + k * n + v_dest)
        initial.extend(float(values[f'p_{k}_{v}'] - offset) for v in range(n))
    endpoints = _endpoints(data)
    point = _refit(data, endpoints, selected, initial, anchors)
    if point is not None:
        return _pack(data, selected, point)

    # Look for a different certificate at the incumbent's cardinality. If a
    # feasible charge vector uses more than the budget, at least one arc in any
    # budget-plus-one subset of its positive charges must be free of charge.
    budget = sum(selected)
    pending = [frozenset()]
    seen = set()
    best = None
    best_count = m + 1
    while pending:
        closed = pending.pop()
        if closed in seen:
            continue
        seen.add(closed)
        allowed = [int(a not in closed) for a in range(m)]
        point = _refit(data, endpoints, allowed, initial, anchors)
        if point is None:
            continue
        positive = [a for a in range(m) if point[a] > 0]
        bits = [int(point[a] > 0) for a in range(m)]
        if len(positive) <= budget:
            for a in sorted(range(m), key=lambda a: -selected[a]):
                if sum(bits) == budget:
                    break
                bits[a] = 1
            if _valid(data, endpoints, bits, point):
                return _pack(data, bits, point)
        if len(positive) < best_count and _valid(data, endpoints, bits, point):
            best = _pack(data, bits, point)
            best_count = len(positive)
        branch = sorted(positive, key=lambda a: (point[a], a))[:budget + 1]
        pending.extend(closed.union([a]) for a in reversed(branch))
    if best is None:
        raise ValueError('No feasible toll certificate exists for the supplied instance.')
    return best


def model_from_solution(data, solution) -> dict:
    values = {}
    for a in range(data['num_arcs']):
        values[f'y_{a}'] = solution['toll_selected'][a]
        values[f't_{a}'] = solution['toll_charge'][a]
    for k, (_, destination) in enumerate(data['od_pairs']):
        row = solution['node_potential'][k]
        offset = row[data['nodes'].index(destination)]
        for v, potential in enumerate(row):
            values[f'p_{k}_{v}'] = potential - offset
    return values
