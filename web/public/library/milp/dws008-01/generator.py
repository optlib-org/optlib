import math
import random
from bisect import bisect_left
from pyscipopt import Model, quicksum


parameter_schema = [{'name': 'num_zones', 'type': 'integer', 'default': 5, 'minimum': 1, 'maximum': 40, 'role': 'size', 'description': 'Number of demand zones above the municipal supply.'}]

DATA_FIELDS = {
    'num_zones': 'Number of demand zones, excluding supply node 0.',
    'num_scenarios': 'Number of distinct building demand states, ordered by increasing total withdrawal.',
    'num_pump_types': 'Number of individual pump types in the purchase catalog.',
    'candidate_pipes': 'Pipe-indexed pairs [upstream node, downstream node], with node 0 at the supply.',
    'zone_elevations': 'Elevation in metres by node, including the supply at index 0.',
    'pipe_friction_head_losses': 'Friction head loss in metres by candidate pipe.',
    'pipe_costs': 'Installation cost in euros by candidate pipe.',
    'supply_head': 'Municipal supply pressure head in metres of water.',
    'minimum_zone_heads': 'Minimum delivery pressure head in metres of water by zone, starting with zone 1.',
    'zone_demands': 'Withdrawal in cubic metres per hour by [scenario, zone], starting with zone 1.',
    'scenario_hours': 'Operating hours over the costing period by demand scenario.',
    'electricity_price': 'Electricity tariff in euros per kWh.',
    'pump_costs': 'Purchase price in euros for one individual pump by catalog type.',
    'max_parallel_pumps': 'Maximum number of identical pumps in one parallel group.',
    'minimum_speeds': 'Minimum running speed as a fraction of rated speed by pump type.',
    'head_coefficients': 'Coefficients by [type, term] for head in metres, multiplying q², qω, ω² in order, with q in m³/h and ω normalized.',
    'power_coefficients': 'Coefficients by [type, term] for individual power in watts, multiplying q³, q²ω, qω², ω³ in order, with q in m³/h and ω normalized.',
    'operating_envelope_rows': 'By [type, row], the coefficients [a,b,c] of a*q+b*g <= c for individual flow q in m³/h and delivered head g in metres.',
    'flow_knots': 'Individual flow in m³/h by [type, increasing flow-knot index].',
    'speed_knots': 'Running speed as a fraction of rated speed by [type, increasing speed-knot index].'
}

SOLUTION_FIELDS = {
    'installed_pipes': 'Binary installation decision by candidate pipe.',
    'installed_pump_counts': 'Number of purchased pumps by [pipe, type].',
    'running_pump_counts': 'Number of running pumps by [scenario, pipe, type].',
    'pump_speeds': 'Common normalized running speed by [scenario, pipe, type], zero for an off group.',
    'pipe_flows': 'Water flow in m³/h by [scenario, pipe].',
    'pump_head_gains': 'Delivered group head in metres by [scenario, pipe, type].',
    'pump_group_powers': 'Total electrical power in watts by [scenario, pipe, type].',
    'node_heads': 'Pressure head in metres of water by [scenario, node], including the supply.'
}


def _name(family, *indices):
    return '_'.join([family] + [str(i) for i in indices])


def _positive_root(a, b, c):
    # Positive root of a*x² + b*x = c for positive a, b and c.
    return 2 * c / (b + math.sqrt(b*b + 4*a*c))


def _catalog():
    qmax = _positive_root(1.05, 12.89, 186.91)
    qpeak = _positive_root(0.35, 95.63, 69.97)
    hmax = -0.35*qpeak**2 + 0.37*qpeak + 47.97
    catalog = {'num_pump_types': 5, 'max_parallel_pumps': 3, 'minimum_speeds': [], 'head_coefficients': [], 'power_coefficients': [], 'operating_envelope_rows': [], 'flow_knots': [], 'speed_knots': [], 'pump_costs': []}
    for diameter, stages in [(1, 1), (1.575, 1), (2.15, 1), (1, 2), (1.575, 2)]:
        b = diameter**3
        c = stages * diameter**2
        e = stages * diameter**5
        q, h = b*qmax, c*hmax
        catalog['pump_costs'].append(-0.952*q*q - 0.00853*h*h + 1.135*q*h + 84.699*q + 5.542*h + 225.387)
        catalog['head_coefficients'].append([-0.35*c/b**2, 0.37*c/b, 47.97*c])
        catalog['power_coefficients'].append([-0.66*e/b**3, 1.15*e/b**2, 125.73*e/b, 276.78*e])
        catalog['operating_envelope_rows'].append([[14/b, -3/c, 43], [-96/b, 1/c, -22]])
        catalog['flow_knots'].append([b*x for x in [0, 2, 4, 6, qmax]])
        catalog['minimum_speeds'].append(0.6)
        catalog['speed_knots'].append([(9+k)/15 for k in range(7)])
    return catalog


def _mesh(data, i):
    flows = data['flow_knots'][i]
    speeds = data['speed_knots'][i]
    a, b, c = data['head_coefficients'][i]
    d, e, f, g = data['power_coefficients'][i]
    vertices = []
    for q in flows:
        for speed in speeds:
            head = a*q*q + b*q*speed + c*speed**2
            power = d*q**3 + e*q*q*speed + f*q*speed**2 + g*speed**3
            vertices.append((q, speed, head, power))
    triangles = []
    width = len(speeds)
    for j in range(len(flows)-1):
        for k in range(width-1):
            low = j*width + k
            right = low + width
            triangles.extend([(low, right, right+1), (low, right+1, low+1)])
    incident = [[] for vertex in vertices]
    for t, triangle in enumerate(triangles):
        for k in triangle:
            incident[k].append(t)
    return vertices, triangles, incident, max(0.0, max(v[2] for v in vertices)), max(abs(v[3]) for v in vertices)


def _cell(knots, value):
    # The lower-index interval owns an interior knot for solution encoding.
    k = min(len(knots)-2, max(0, bisect_left(knots, value)-1))
    return k, (value-knots[k]) / (knots[k+1]-knots[k])


def _point(data, i, q, speed):
    speeds = data['speed_knots'][i]
    col, x = _cell(data['flow_knots'][i], q)
    row, y = _cell(speeds, speed)
    first = 2 * (col*(len(speeds)-1) + row)
    if y <= x:
        return first, (1-x, x-y, y)
    return first+1, (1-y, x, y-x)


def _encode_mode(values, data, mesh, s, a, i, count, flow, speed, full_weights):
    vertices, triangles = mesh[:2]
    selected = -1
    weights = {}
    if count:
        selected, barycentric = _point(data, i, flow/count, speed)
        weights = dict(zip(triangles[selected], barycentric))
    for j in range(1, data['max_parallel_pumps']+1):
        values[_name('r', s, a, i, j)] = int(count == j)
    for t in range(len(triangles)):
        values[_name('z', s, a, i, t)] = int(selected == t)
    for k in range(len(vertices)) if full_weights else weights:
        values[_name('w', s, a, i, k)] = weights.get(k, 0.0)
    return count * sum(weight*vertices[k][3] for k, weight in weights.items())


def _witness(data):
    pipes = data['candidate_pipes']
    types = range(data['num_pump_types'])
    meshes = [_mesh(data, i) for i in types]
    elevations = data['zone_elevations']
    losses = [elevations[v]-elevations[u]+data['pipe_friction_head_losses'][a] for a, (u, v) in enumerate(pipes)]
    path_loss = [0.0] * len(elevations)
    values = {}
    for a, (u, v) in enumerate(pipes):
        chain = v == u+1
        values[_name('x', a)] = int(chain)
        if chain:
            path_loss[v] = path_loss[u] + losses[a]
        for i in types:
            values[_name('y', a, i)] = 3 if u == 0 and v == 1 and i == 2 else 0
    lift = path_loss[-1]
    for s, demands in enumerate(data['zone_demands']):
        values[_name('h', s, 0)] = data['supply_head']
        for v in range(1, len(elevations)):
            values[_name('h', s, v)] = data['supply_head'] + lift - path_loss[v]
        for a, (u, v) in enumerate(pipes):
            flow = sum(demands[v-1:]) if v == u+1 else 0.0
            values[_name('f', s, a)] = flow
            for i in types:
                count = 2 if values[_name('y', a, i)] else 0
                values[_name('g', s, a, i)] = lift if count else 0.0
                values[_name('p', s, a, i)] = _encode_mode(values, data, meshes[i], s, a, i, count, flow, float(count > 0), False)
    return values


def generate_data(seed: int, profile: dict) -> dict:
    n = int(profile['num_zones'])
    rng = random.Random(seed)
    height = rng.choice([100, 150, 200])
    states = rng.randint(1, 3)
    totals = sorted(rng.sample([25, 30, 35], states))
    hours = rng.choice([10000, 15000, 20000, 25000])
    elevations = [v*height/n for v in range(n+1)]
    pipes = [[u, v] for u in range(n) for v in range(u+1, n+1)]
    lengths = [elevations[v]-elevations[u] for u, v in pipes]
    data = _catalog()
    data.update({'num_zones': n, 'num_scenarios': states, 'candidate_pipes': pipes,
                 'zone_elevations': elevations, 'pipe_friction_head_losses': [0.05*l for l in lengths],
                 'pipe_costs': [5*l for l in lengths], 'supply_head': 0.0, 'minimum_zone_heads': [0.0]*n,
                 'zone_demands': [[total/n]*n for total in totals], 'electricity_price': 0.30,
                 'scenario_hours': [hours*(states-s)/(states*(states+1)/2) for s in range(states)]})
    data['feasibility_witness'] = _witness(data)
    return data


def _add_group(model, data, mesh, indices, flow, demand, purchased):
    s, a, i = indices
    vertices, triangles, incident, head_bound, power_bound = mesh
    limit = data['max_parallel_pumps']
    counts = range(1, limit+1)
    r = [model.addVar(name=_name('r', s, a, i, j), vtype='B', lb=0, ub=1) for j in counts]
    z = [model.addVar(name=_name('z', s, a, i, t), vtype='B', lb=0, ub=1) for t in range(len(triangles))]
    w = [model.addVar(name=_name('w', s, a, i, k), vtype='C', lb=0, ub=1) for k in range(len(vertices))]
    gain = model.addVar(name=_name('g', s, a, i), vtype='C', lb=0, ub=head_bound)
    power = model.addVar(name=_name('p', s, a, i), vtype='C', lb=0, ub=limit*power_bound)
    running = quicksum(r)
    model.addCons(running <= 1, name=_name('switch', s, a, i))
    model.addCons(quicksum(j*r[j-1] for j in counts) <= purchased, name=_name('availability', s, a, i))
    model.addCons(quicksum(z) == running, name=_name('triangle', s, a, i))
    model.addCons(quicksum(w) == running, name=_name('normalize', s, a, i))
    for k, neighbors in enumerate(incident):
        model.addCons(w[k] <= quicksum(z[t] for t in neighbors), name=_name('support', s, a, i, k))
    unit_flow, available_head, unit_power = [quicksum(vertex[col]*weight for vertex, weight in zip(vertices, w)) for col in (0, 2, 3)]
    model.addCons(gain <= available_head, name=_name('boost', s, a, i))
    for e, (alpha, beta, rhs) in enumerate(data['operating_envelope_rows'][i]):
        model.addCons(alpha*unit_flow + beta*gain <= rhs*running, name=_name('envelope', s, a, i, e))
    model.addCons(power <= limit*power_bound*running, name=_name('shutdown', s, a, i))
    for j, selector in zip(counts, r):
        inactive = 1-selector
        difference = flow-j*unit_flow
        model.addCons(difference >= -j*data['flow_knots'][i][-1]*inactive, name=_name('sharing', s, a, i, j, 0))
        model.addCons(difference <= demand*inactive, name=_name('sharing', s, a, i, j, 1))
        residual = power-j*unit_power
        margin = 2*limit*power_bound*inactive
        model.addCons(residual >= -margin, name=_name('consumption', s, a, i, j, 0))
        model.addCons(residual <= margin, name=_name('consumption', s, a, i, j, 1))
    return gain, power


def build_model(data: dict) -> Model:
    model = Model('water')
    n = data['num_zones']
    pipes = data['candidate_pipes']
    types = range(data['num_pump_types'])
    limit = data['max_parallel_pumps']
    meshes = [_mesh(data, i) for i in types]
    supply = data['supply_head']
    bound = supply + n*sum(mesh[3] for mesh in meshes)
    elevations = data['zone_elevations']
    incoming = [[] for v in range(n+1)]
    outgoing = [[] for v in range(n+1)]
    x, y, objective = [], [], []
    for a, (u, v) in enumerate(pipes):
        incoming[v].append(a)
        outgoing[u].append(a)
        x.append(model.addVar(name=_name('x', a), vtype='B', lb=0, ub=1))
        objective.append(data['pipe_costs'][a]*x[a])
        y.append([])
        for i in types:
            bought = model.addVar(name=_name('y', a, i), vtype='I', lb=0, ub=limit)
            y[a].append(bought)
            model.addCons(bought <= limit*x[a], name=_name('purchase', a, i))
            objective.append(data['pump_costs'][i]*bought)
    for v in range(1, n+1):
        parents = [x[a] for a in incoming[v]]
        if parents:
            model.addCons(quicksum(parents) == 1, name=_name('parent', v))
    for s, withdrawals in enumerate(data['zone_demands']):
        demand = sum(withdrawals)
        price = data['electricity_price']*data['scenario_hours'][s]/1000
        h = [model.addVar(name=_name('h', s, 0), vtype='C', lb=supply, ub=supply)]
        for v in range(1, n+1):
            h.append(model.addVar(name=_name('h', s, v), vtype='C', lb=data['minimum_zone_heads'][v-1], ub=bound))
        f = []
        for a, (u, v) in enumerate(pipes):
            flow = model.addVar(name=_name('f', s, a), vtype='C', lb=0, ub=demand)
            f.append(flow)
            model.addCons(flow <= demand*x[a], name=_name('capacity', s, a))
            gains = []
            for i in types:
                gain, power = _add_group(model, data, meshes[i], (s, a, i), flow, demand, y[a][i])
                gains.append(gain)
                objective.append(price*power)
            loss = elevations[v]-elevations[u]+data['pipe_friction_head_losses'][a]
            residual = h[v]-h[u]+loss-quicksum(gains)
            margin = (bound+loss)*(1-x[a])
            model.addCons(residual >= -margin, name=_name('pressure', s, a, 0))
            model.addCons(residual <= margin, name=_name('pressure', s, a, 1))
        for v in range(1, n+1):
            terms = [f[a] for a in incoming[v]] + [-f[a] for a in outgoing[v]]
            if terms:
                model.addCons(quicksum(terms) == withdrawals[v-1], name=_name('balance', s, v))
    model.setObjective(quicksum(objective), 'minimize')
    return model


def _array(shape, read, indices=()):
    if not shape:
        return read(*indices)
    return [_array(shape[1:], read, indices+(k,)) for k in range(shape[0])]


def solution_from_model(data, values) -> dict:
    pipes = len(data['candidate_pipes'])
    types = data['num_pump_types']
    states = data['num_scenarios']
    groups = (states, pipes, types)
    meshes = [_mesh(data, i) for i in range(types)]
    def read(family, *indices):
        return float(values[_name(family, *indices)])
    def count(s, a, i):
        return sum(j*round(read('r', s, a, i, j)) for j in range(1, data['max_parallel_pumps']+1))
    def speed(s, a, i):
        return sum(vertex[1]*read('w', s, a, i, k) for k, vertex in enumerate(meshes[i][0]))
    return {
        'installed_pipes': _array((pipes,), lambda a: round(read('x', a))),
        'installed_pump_counts': _array((pipes, types), lambda a, i: round(read('y', a, i))),
        'running_pump_counts': _array(groups, count), 'pump_speeds': _array(groups, speed),
        'pipe_flows': _array((states, pipes), lambda s, a: read('f', s, a)),
        'pump_head_gains': _array(groups, lambda s, a, i: read('g', s, a, i)),
        'pump_group_powers': _array(groups, lambda s, a, i: read('p', s, a, i)),
        'node_heads': _array((states, data['num_zones']+1), lambda s, v: read('h', s, v))
    }


def model_from_solution(data, solution) -> dict:
    values = {}
    types = range(data['num_pump_types'])
    meshes = [_mesh(data, i) for i in types]
    for a, installed in enumerate(solution['installed_pipes']):
        values[_name('x', a)] = installed
        for i in types:
            values[_name('y', a, i)] = solution['installed_pump_counts'][a][i]
    for s in range(data['num_scenarios']):
        for v, head in enumerate(solution['node_heads'][s]):
            values[_name('h', s, v)] = head
        for a, flow in enumerate(solution['pipe_flows'][s]):
            values[_name('f', s, a)] = flow
            for i in types:
                count = solution['running_pump_counts'][s][a][i]
                speed = solution['pump_speeds'][s][a][i]
                _encode_mode(values, data, meshes[i], s, a, i, count, flow, speed, True)
                values[_name('g', s, a, i)] = solution['pump_head_gains'][s][a][i]
                values[_name('p', s, a, i)] = solution['pump_group_powers'][s][a][i]
    return values
