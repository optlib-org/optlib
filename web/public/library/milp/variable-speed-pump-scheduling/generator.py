import bisect
import math
import random
from collections import deque
import pyscipopt
from pyscipopt import quicksum


parameter_schema = [
    {'name': 'stations', 'type': 'integer', 'minimum': 1, 'maximum': 8, 'default': 1, 'role': 'size'},
    {'name': 'periods', 'type': 'integer', 'minimum': 6, 'maximum': 192, 'default': 24, 'role': 'size'},
    {'name': 'scenario', 'type': 'integer', 'minimum': 0, 'maximum': 80, 'default': 40, 'role': 'data'},
    {'name': 'pipe_segments', 'type': 'integer', 'minimum': 3, 'maximum': 8, 'default': 3, 'role': 'data'}
]

DATA_FIELDS = {
    'num_time_steps': 'Number of scheduling periods. Time position zero is the first period and initial tank observation.',
    'step_hours': 'Duration of each scheduling period in hours.',
    'junctions': 'Junction IDs in row order, including connections with zero withdrawal.',
    'reservoirs': 'Fixed-head reservoir IDs in row order.',
    'tanks': 'Cylindrical storage tank IDs in row order.',
    'pipes': 'Pipe records in row order with id, origin and destination node IDs, length in metres and inside diameter in metres. Positive flow goes from origin to destination.',
    'pumps': 'Pump records in row order with id, suction node ID and discharge node ID. Positive flow goes from suction to discharge.',
    'pump_groups': 'Identical parallel pump IDs by station, ordered from lowest to highest activation priority.',
    'reservoir_heads': 'Fixed head in metres above network datum by reservoir and period.',
    'nodal_demands': 'Prescribed withdrawal in L/s by junction and period.',
    'average_demands': 'Mean withdrawal over the horizon in L/s by withdrawal node in junction order.',
    'demand_phases': 'Diurnal demand timing offset in hours by withdrawal node in junction order.',
    'electricity_tariffs': 'Electricity price in GBP/kWh by period, starting at midnight.',
    'pipe_resistances': 'Signed quadratic headloss coefficient in metres/(L/s)^2 by pipe.',
    'pipe_breakpoints': 'Signed flow in L/s by pipe and increasing breakpoint index, including both endpoints.',
    'tank_elevations': 'Tank depth datum in metres above network datum by tank.',
    'tank_diameters': 'Internal diameter in metres by tank.',
    'initial_tank_levels': 'Initial water depth in metres above tank datum by tank.',
    'minimum_tank_levels': 'Minimum water depth in metres above tank datum by tank and time point.',
    'maximum_tank_levels': 'Maximum water depth in metres above tank datum by tank and time point.',
    'terminal_change_limits': 'Signed upper bound on final minus initial head in metres by tank.',
    'target_terminal_changes': 'Required final minus initial depth in metres by tank, or null for an unspecified target.',
    'pump_speed_bounds': 'On-state speed fractions of nominal speed by pump, ordered minimum then maximum.',
    'pump_power_coefficients': 'Nominal power coefficients by pump in descending degree from three to zero, in kW/(L/s)^degree.',
    'pump_head_coefficients': 'Nominal head coefficients by pump in descending degree from two to zero, in metres/(L/s)^degree.',
    'nominal_efficiency_flows': 'Best-efficiency discharge at nominal speed in L/s by pump.',
    'pump_head_facets': 'Head surface by pump, triangular facet and vertex. Each vertex gives [discharge in L/s, relative speed, gain in metres].'
}

SOLUTION_FIELDS = {
    'pump_on': 'Running status by pump and period, one for on and zero for off.',
    'pump_speeds': 'Relative speed as a fraction of nominal speed by pump and period.',
    'pump_flows': 'Discharge in L/s by pump and period.',
    'pump_powers': 'Electric input power in kW by pump and period.',
    'pipe_flows': 'Signed flow from origin to destination in L/s by pipe and period.',
    'junction_heads': 'Hydraulic head in metres above network datum by junction and period.',
    'tank_heads': 'Water-surface head in metres above network datum by tank and time point.',
    'tank_net_inflows': 'Net incident inflow in L/s by tank and period, positive when filling.',
    'pipe_segment_active': 'Selected headloss interval indicator by pipe, segment and period.',
    'pipe_segment_flows': 'Signed flow contribution in L/s by pipe, segment and period.',
    'pump_facet_active': 'Selected head surface indicator by pump, facet and period.',
    'pump_facet_flows': 'Discharge contribution in L/s by pump, facet and period.',
    'pump_facet_speeds': 'Relative speed contribution by pump, facet and period.'
}

_LAYOUT = {
    'pump_on': ['on', 'pumps', None], 'pump_speeds': ['s', 'pumps', None],
    'pump_flows': ['q', 'pumps', None], 'pump_powers': ['P', 'pumps', None],
    'pipe_flows': ['v', 'pipes', None], 'junction_heads': ['h', 'junctions', None],
    'tank_heads': ['t', 'tanks', None], 'tank_net_inflows': ['u', 'tanks', None],
    'pipe_segment_active': ['b', 'pipes', 'pipe_breakpoints'],
    'pipe_segment_flows': ['w', 'pipes', 'pipe_breakpoints'],
    'pump_facet_active': ['y', 'pumps', 'pump_head_facets'],
    'pump_facet_flows': ['z', 'pumps', 'pump_head_facets'],
    'pump_facet_speeds': ['r', 'pumps', 'pump_head_facets']
}


def _name(family, *indices):
    return '_'.join([family] + [str(i) for i in indices])


def _area(diameter):
    return math.pi * diameter ** 2 / 4


def _loss(resistance, flow):
    return resistance * abs(flow) * flow


def _line(resistance, lower, upper):
    left = _loss(resistance, lower)
    slope = (_loss(resistance, upper) - left) / (upper - lower)
    return slope, left - slope * lower


def _breakpoints(flows, mean, count):
    inner = abs(flows[0])
    outer = max(2 * mean, 1.25 * max(map(abs, flows)))
    pieces = (count - 1) // 2
    positive = [inner + (outer - inner) * i / pieces for i in range(pieces)] + [outer]
    return [-x for x in reversed(positive)] + ([0.0] if count % 2 == 0 else []) + positive


def _triangle(vertices):
    (x, s, h), (x1, s1, h1), (x2, s2, h2) = vertices
    dx1, ds1, dh1 = x1 - x, s1 - s, h1 - h
    dx2, ds2, dh2 = x2 - x, s2 - s, h2 - h
    det = dx1 * ds2 - dx2 * ds1
    a = (dh1 * ds2 - dh2 * ds1) / det
    b = (dx1 * dh2 - dx2 * dh1) / det
    sign = 1 if det > 0 else -1
    edges = []
    for i, (qx, sx, _) in enumerate(vertices):
        qy, sy, _ = vertices[(i + 1) % 3]
        nx, ns = sign * (sy - sx), sign * (qx - qy)
        edges.append((nx, ns, nx * qx + ns * sx))
    return (a, b, h - a * x - b * s), edges


def _pump_curves(runout, shutoff):
    nominal = runout / 2
    nominal_head = 0.75 * shutoff
    scale = 0.00981 * nominal * nominal_head / (0.78 * 1.5)
    power = [0.2 * scale / runout ** 3, 0.0, 0.85 * scale / runout, 1.05 * scale]
    head = [-shutoff / runout ** 2, 0.0, shutoff]
    boundary = [[0.0, 0.8, shutoff * 0.8 ** 2], [0.0, 1.35, shutoff * 1.35 ** 2],
                [1.35 * runout, 1.35, 0.0], [0.8 * runout, 0.8, 0.0]]
    centre = [nominal, 1.0, nominal_head]
    facets = [[boundary[i], boundary[(i + 1) % 4], centre] for i in range(4)]
    return power, head, facets


def _tangent(coefficients, nominal):
    a3, a2, a1, a0 = coefficients
    value = ((a3 * nominal + a2) * nominal + a1) * nominal + a0
    slope = (3 * a3 * nominal + 2 * a2) * nominal + a1
    return slope, 3 * value - nominal * slope, -2 * value


def _branch_heads(reservoir, tank, drops):
    header = tank + drops[2]
    return reservoir - drops[0], header + drops[1], header, header - drops[3]


def _district_witness(data, station, flows, tank_heads, runout, shutoff, count):
    first_pipe = 4 * station
    periods = range(data['num_time_steps'])
    resistances = data['pipe_resistances'][first_pipe:first_pipe + 4]
    reservoir = data['reservoir_heads'][0]
    simulated_speeds = []
    for k in periods:
        drops = [_loss(resistances[i], flows[i][k]) for i in range(4)]
        suction, discharge, _, _ = _branch_heads(reservoir[k], tank_heads[k], drops)
        simulated_speeds.append(math.sqrt((discharge - suction) / shutoff + (flows[0][k] / (2 * runout)) ** 2))

    witness = data['feasibility_witness']
    mean = data['average_demands'][station]
    losses = []
    for i, series in enumerate(flows):
        e = first_pipe + i
        points = _breakpoints(series, mean, count)
        data['pipe_breakpoints'].append(points)
        lines = [_line(resistances[i], lo, hi) for lo, hi in zip(points, points[1:])]
        drops = []
        for k, flow in enumerate(series):
            active = bisect.bisect_left(points, flow, 1) - 1
            slope, intercept = lines[active]
            drops.append(slope * flow + intercept)
            for seg in range(count):
                witness[_name('b', e, seg, k)] = int(seg == active)
        losses.append(drops)

    geometry = [_triangle(v) for v in data['pump_head_facets'][2 * station]]
    for k in periods:
        suction, discharge, _, _ = _branch_heads(reservoir[k], tank_heads[k], [row[k] for row in losses])
        flow = flows[0][k] / 2
        lift = discharge - suction
        for active, ((a, b, c), edges) in enumerate(geometry):
            # Correct the nonlinear operating speed to the exact plane height at fixed flow.
            initial_speed = simulated_speeds[k]
            speed = initial_speed + (lift - (a * flow + b * initial_speed + c)) / b
            if all(nx * flow + ns * speed <= rhs + 1e-10 for nx, ns, rhs in edges):
                break
        else:
            raise ArithmeticError('Pump lift outside the constructed head surface')
        for p in range(2 * station, 2 * station + 2):
            witness[_name('on', p, k)] = 1
            for f in range(len(geometry)):
                witness[_name('y', p, f, k)] = int(f == active)


def generate_data(seed: int, profile: dict) -> dict:
    rng = random.Random(seed)
    stations = int(profile['stations'])
    horizon = int(profile['periods'])
    case = int(profile['scenario'])
    segments = int(profile['pipe_segments'])
    elevation = [225.0, 230.0, 235.0][case // 27]
    change = [-0.5, 0.0, 0.5][case // 9 % 3]
    mean = [34.16, 42.70, 47.00][case // 3 % 3]
    diameter = [12.75, 15.0, 17.25][case % 3]
    periods = range(horizon)
    data = {key: [] for key in DATA_FIELDS}
    data.update(num_time_steps=horizon, step_hours=1.0, reservoirs=['reservoir'],
                reservoir_heads=[[205.0] * horizon], junctions=['header'],
                nodal_demands=[[0.0] * horizon], feasibility_witness={},
                electricity_tariffs=[0.24 if 7 <= k % 24 < 23 else 0.10 for k in periods])

    def geometry():
        return [rng.uniform(100.0, 300.0), rng.uniform(0.30, 0.40)]

    tank_geometry = geometry()
    initial = 2.5
    tank_heads = [elevation + initial + change * k / (horizon - 1) for k in periods]
    fill = [3.0] + [_area(diameter) * change / (3.6 * data['step_hours'] * (horizon - 1))] * (horizon - 1)
    runout = 1.6 * mean
    shutoff = 1.35 * (elevation + initial - data['reservoir_heads'][0][0])
    power, head, facets = _pump_curves(runout, shutoff)
    for station in range(stations):
        suction, discharge, customer, tank = [f'{label}{station}' for label in ['suction', 'discharge', 'customer', 'tank']]
        phase = rng.uniform(-1.0, 1.0)
        wave = [0.1 * math.cos(2 * math.pi * (k % 24 - 13 - phase) / 24)
                + 0.1 * math.cos(4 * math.pi * (k % 24 - 7 - phase) / 24) for k in periods]
        centre = sum(wave) / horizon
        demand = [mean * (1 + g - centre) for g in wave]
        data['junctions'].extend([suction, discharge, customer])
        data['nodal_demands'].extend([[0.0] * horizon, [0.0] * horizon, demand])
        data['average_demands'].append(mean)
        data['demand_phases'].append(phase)
        data['tanks'].append(tank)
        data['tank_diameters'].append(diameter)
        data['tank_elevations'].append(elevation)
        data['initial_tank_levels'].append(initial)
        data['minimum_tank_levels'].append([0.5] * horizon)
        data['maximum_tank_levels'].append([4.5] * horizon)
        data['terminal_change_limits'].append(change)
        data['target_terminal_changes'].append(change)
        links = [['reservoir', suction], [discharge, 'header'], ['header', tank], ['header', customer]]
        for i, (origin, destination) in enumerate(links):
            length, bore = tank_geometry if i == 2 else geometry()
            data['pipes'].append({'id': _name('pipe', station, i), 'origin': origin, 'destination': destination,
                                  'length': length, 'diameter': bore})
            data['pipe_resistances'].append(8 * 0.02 * length * 1e-6 / (9.81 * math.pi ** 2 * bore ** 5))
        group = []
        for i in range(2):
            identifier = _name('pump', station, i)
            group.append(identifier)
            data['pumps'].append({'id': identifier, 'suction': suction, 'discharge': discharge})
            data['pump_speed_bounds'].append([0.80, 1.35])
            data['pump_head_coefficients'].append(head.copy())
            data['pump_power_coefficients'].append(power.copy())
            data['nominal_efficiency_flows'].append(runout / 2)
            data['pump_head_facets'].append([[vertex.copy() for vertex in face] for face in facets])
        data['pump_groups'].append(group)
        supply = [demand[k] + fill[k] for k in periods]
        _district_witness(data, station, [supply, supply, fill, demand], tank_heads, runout, shutoff, segments)
    return data


def build_model(data: dict) -> pyscipopt.Model:
    model = pyscipopt.Model('WaterPumping')
    pipes, pumps = data['pipes'], data['pumps']
    junctions, tanks, reservoirs = data['junctions'], data['tanks'], data['reservoirs']
    nodes = junctions + tanks + reservoirs
    neighbours = {node: [] for node in nodes}
    incident_capacity = {node: 0.0 for node in nodes}
    pipe_lines = []
    for e, pipe in enumerate(pipes):
        points = data['pipe_breakpoints'][e]
        resistance = data['pipe_resistances'][e]
        cap = max(abs(points[0]), abs(points[-1]))
        drop = resistance * cap ** 2
        origin, dest = pipe['origin'], pipe['destination']
        neighbours[origin].append((dest, drop))
        neighbours[dest].append((origin, drop))
        incident_capacity[origin] += cap
        incident_capacity[dest] += cap
        pipe_lines.append([_line(resistance, lo, hi) for lo, hi in zip(points, points[1:])])
    pump_data = []
    for p, pump in enumerate(pumps):
        facets = data['pump_head_facets'][p]
        vertices = [vertex for face in facets for vertex in face]
        cap = max(vertex[0] for vertex in vertices)
        mq, ms, intercept = _tangent(data['pump_power_coefficients'][p], data['nominal_efficiency_flows'][p])
        pmax = max([0.0] + [mq * x + ms * s + intercept for x, s, _ in vertices])
        pump_data.append((cap, pmax, mq, ms, intercept, [_triangle(face) for face in facets]))
        incident_capacity[pump['suction']] += cap
        incident_capacity[pump['discharge']] += cap
    pump_index = {record['id']: p for p, record in enumerate(pumps)}
    tank_history = [[] for _ in tanks]
    cost = []

    def var(family, indices, lower, upper, kind='C'):
        return model.addVar(name=_name(family, *indices), vtype=kind, lb=lower, ub=upper)

    def row(family, indices, expression):
        model.addCons(expression, name=_name(family, *indices))

    for k in range(data['num_time_steps']):
        heads = {node: data['reservoir_heads'][i][k] for i, node in enumerate(reservoirs)}
        bounds = {node: (value, value) for node, value in heads.items()}
        incident = {node: [] for node in nodes}
        for a, node in enumerate(tanks):
            elevation = data['tank_elevations'][a]
            lo = elevation + data['minimum_tank_levels'][a][k]
            hi = elevation + data['maximum_tank_levels'][a][k]
            bounds[node] = (lo, hi)
            heads[node] = var('t', (a, k), lo, hi)
            tank_history[a].append(heads[node])
        queue = deque(bounds)
        while queue:
            node = queue.popleft()
            lo, hi = bounds[node]
            for other, max_drop in neighbours[node]:
                if other not in bounds:
                    bounds[other] = (lo - max_drop, hi + max_drop)
                    queue.append(other)
        for j, node in enumerate(junctions):
            heads[node] = var('h', (j, k), *bounds[node])

        for e, pipe in enumerate(pipes):
            points = data['pipe_breakpoints'][e]
            flow = var('v', (e, k), points[0], points[-1])
            origin, dest = pipe['origin'], pipe['destination']
            incident[origin].append(-flow)
            incident[dest].append(flow)
            selectors, flows, drops = [], [], []
            for i, (slope, intercept) in enumerate(pipe_lines[e]):
                lo, hi = points[i:i + 2]
                idx = (e, i, k)
                b = var('b', idx, 0, 1, 'B')
                w = var('w', idx, min(0, lo), max(0, hi))
                row('interval', (*idx, 0), w >= lo * b)
                row('interval', (*idx, 1), w <= hi * b)
                selectors.append(b)
                flows.append(w)
                drops.append(slope * w + intercept * b)
            row('segment', (e, k), quicksum(selectors) == 1)
            row('pipeflow', (e, k), flow == quicksum(flows))
            row('loss', (e, k), quicksum(drops) == heads[origin] - heads[dest])

        running = []
        for p, pump in enumerate(pumps):
            cap, pmax, mq, ms, intercept, geometry = pump_data[p]
            smin, smax = data['pump_speed_bounds'][p]
            idx = (p, k)
            on = var('on', idx, 0, 1, 'B')
            running.append(on)
            speed = var('s', idx, 0, smax)
            flow = var('q', idx, 0, cap)
            power = var('P', idx, 0, pmax)
            suction, discharge = pump['suction'], pump['discharge']
            incident[suction].append(-flow)
            incident[discharge].append(flow)
            selectors, flows, speeds, lifts = [], [], [], []
            for f, ((a, b, c), edges) in enumerate(geometry):
                face = (p, f, k)
                y = var('y', face, 0, 1, 'B')
                z = var('z', face, 0, cap)
                r = var('r', face, 0, smax)
                row('speedrange', (*face, 0), r >= smin * y)
                row('speedrange', (*face, 1), r <= smax * y)
                row('flowrange', face, z <= cap * y)
                for side, (nx, ns, rhs) in enumerate(edges):
                    row('triangle', (*face, side), nx * z + ns * r <= rhs * y)
                selectors.append(y)
                flows.append(z)
                speeds.append(r)
                lifts.append(a * z + b * r + c * y)
            row('facet', idx, quicksum(selectors) == on)
            row('discharge', idx, flow == quicksum(flows))
            row('speed', idx, speed == quicksum(speeds))
            difference = heads[discharge] - heads[suction] - quicksum(lifts)
            dlo = bounds[discharge][0] - bounds[suction][1]
            dhi = bounds[discharge][1] - bounds[suction][0]
            row('gain', (*idx, 0), difference >= dlo * (1 - on))
            row('gain', (*idx, 1), difference <= dhi * (1 - on))
            row('power', idx, power == mq * flow + ms * speed + intercept * on)
            cost.append(data['step_hours'] * data['electricity_tariffs'][k] * power)
        for g, group in enumerate(data['pump_groups']):
            for i, (lower, higher) in enumerate(zip(group, group[1:])):
                row('priority', (g, i, k), running[pump_index[lower]] <= running[pump_index[higher]])
        for j, node in enumerate(junctions):
            terms = incident[node]
            if terms:
                row('demand', (j, k), quicksum(terms) == data['nodal_demands'][j][k])
        for a, node in enumerate(tanks):
            cap = incident_capacity[node]
            net = var('u', (a, k), -cap, cap)
            terms = incident[node]
            row('inflow', (a, k), net == (quicksum(terms) if terms else 0))
            if k == 0:
                row('initial', (a,), heads[node] == data['tank_elevations'][a] + data['initial_tank_levels'][a])
            else:
                volume = _area(data['tank_diameters'][a]) * (heads[node] - tank_history[a][k - 1])
                row('storage', (a, k), volume == 3.6 * data['step_hours'] * net)
    for a, history in enumerate(tank_history):
        change = history[-1] - history[0]
        row('terminal', (a,), change <= data['terminal_change_limits'][a])
        target = data['target_terminal_changes'][a]
        if target is not None:
            row('target', (a,), change == target)
    model.setObjective(quicksum(cost), 'minimize')
    return model


def solution_from_model(data, values) -> dict:
    solution = {}
    for field, (family, parent, children) in _LAYOUT.items():
        def series(*indices):
            numbers = [float(values[_name(family, *indices, k)]) for k in range(data['num_time_steps'])]
            return [round(x) for x in numbers] if family in ('on', 'b', 'y') else numbers

        rows = []
        for i in range(len(data[parent])):
            if children is None:
                rows.append(series(i))
            else:
                count = len(data[children][i]) - int(children == 'pipe_breakpoints')
                rows.append([series(i, j) for j in range(count)])
        solution[field] = rows
    return solution


def model_from_solution(data, solution) -> dict:
    values = {}
    for field, (family, parent, children) in _LAYOUT.items():
        for i in range(len(data[parent])):
            item = solution[field][i]
            series = [((), item)] if children is None else [((j,), part) for j, part in enumerate(item)]
            for middle, numbers in series:
                for k in range(data['num_time_steps']):
                    values[_name(family, i, *middle, k)] = numbers[k]
    return values
