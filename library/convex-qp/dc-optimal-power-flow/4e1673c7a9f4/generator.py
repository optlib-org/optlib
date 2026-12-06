import math
import random
from pyscipopt import Model, quicksum
from pyscipopt.recipes.nonlinear import set_nonlinear_objective


parameter_schema = [
    {'name': 'num_buses', 'type': 'integer', 'role': 'size', 'default': 2000, 'minimum': 3, 'maximum': 16000, 'description': 'Number of sites, including hubs, plant terminals and outlying substations.'},
    {'name': 'rating_margin', 'type': 'number', 'role': 'difficulty', 'default': 0.15, 'minimum': 0, 'maximum': 2, 'description': 'Fractional margin above each positive baseline circuit rating.'}
]

DATA_FIELDS = {
    'num_buses': 'Count of buses including reference buses.',
    'num_branches': 'Count of in-service circuits including each parallel circuit.',
    'num_generators': 'Count of in-service units including each colocated unit.',
    'base_mva': 'System power base in MVA.',
    'bus_ids': 'Internal bus identifiers 1 through num_buses in bus order. Bus i occupies position i-1.',
    'reference_buses': 'Bus identifiers with specified angles, in reference order.',
    'reference_angles_rad': 'Specified VA in radians, converted from degrees, in reference order.',
    'demand_mw': 'Fixed real demand PD in MW by bus, positive for consumption.',
    'shunt_demand_mw': 'Real shunt consumption GS at unit voltage magnitude in MW by bus.',
    'branch_endpoints': 'Ordered [from_bus_id, to_bus_id] in circuit order.',
    'branch_reactance_pu': 'Series reactance BR_X in per unit on the system base, in circuit order.',
    'branch_tap_ratio': 'Effective dimensionless from-end tap magnitude in circuit order, with a raw TAP of zero decoded as one.',
    'branch_shift_rad': 'From-end phase shift SHIFT in radians in circuit order, subtracted from the sending minus receiving angle.',
    'branch_rating_mw': 'Long-term RATE_A applied numerically in MW in circuit order. Zero denotes unlimited flow.',
    'generator_buses': 'Connection bus identifiers in generator order.',
    'generator_min_mw': 'Minimum real output PMIN in MW in generator order.',
    'generator_max_mw': 'Maximum real output PMAX in MW in generator order.',
    'generator_cost_coefficients': 'Polynomial coefficients [c2, c1, c0] in generator order, in USD/(h MW^2), USD/(h MW) and USD/h respectively, with leading zeros for lower degrees.',
    'synthetic_assets': 'Sites, circuits and units in bus, branch and generator order respectively. Each circuit and unit has a boolean in_service flag, true for every modeled asset. Site coordinates are [x,y] in km, town IDs are zero-based, fractions and rating_margin are dimensionless, and physical field names include their units.'
}

SOLUTION_FIELDS = {
    'generator_output_mw': 'Real-power output in MW in generator order.',
    'bus_angle_rad': 'Voltage angle in radians in internal bus order.'
}


def _network(n, rng):
    sites, angles, hubs = [], [], []
    endpoints, circuits = [], []
    towns = (n + 5) // 6
    width = math.ceil(math.sqrt(towns))
    size, extra = divmod(n, towns)

    def connect(i, j, kind):
        if kind != 'transformer' and j < i:
            i, j = j, i
        length = math.dist(sites[i-1]['xy_km'], sites[j-1]['xy_km'])
        endpoints.append([i, j])
        circuits.append({'kind': kind, 'length_km': length, 'in_service': True})

    for town in range(towns):
        count = size + int(town < extra)
        row, col = divmod(town, width)
        x, y = 55.0 * col, 55.0 * row
        hub = len(sites) + 1
        hubs.append(hub)
        hub_deg = rng.uniform(-1.0, 1.0)
        sector = math.tau / (count - 2)
        for j in range(count):
            radius, jitter = 0.0, 0.0
            xy = [x, y]
            if j == 0:
                role, offset = 'hub', 0.0
            elif j == 1:
                role, offset = 'plant', rng.uniform(2.0, 4.0)
            else:
                role, offset = 'substation', -rng.uniform(0.4, 1.2)
                jitter = rng.uniform(-sector / 4, sector / 4)
                radius = rng.uniform(5.0, 20.0)
                bearing = (j - 2) * sector + jitter
                xy = [x + radius * math.cos(bearing), y + radius * math.sin(bearing)]
            sites.append({'town_id': town, 'role': role, 'xy_km': xy, 'radius_km': radius,
                          'sector_jitter_rad': jitter, 'planted_angle_deg': hub_deg + offset,
                          'offset_from_hub_deg': offset})
            angles.append(math.radians(hub_deg + offset))
        connect(hub + 1, hub, 'transformer')
        outer = list(range(hub + 2, hub + count))
        for i in outer:
            connect(hub, i, 'spoke')
        for i, j in zip(outer, outer[1:]):
            connect(i, j, 'loop')
        if len(outer) >= 3:
            connect(outer[-1], outer[0], 'loop')
        neighbors = []
        if col > 0:
            neighbors.append(hubs[town - 1])
        if row > 0:
            neighbors.append(hubs[town - width])
        for neighbor in neighbors:
            connect(neighbor, hub, 'intertown')
            if rng.random() < 0.2:
                connect(neighbor, hub, 'intertown')
    return sites, angles, endpoints, circuits


def _flow(data, k, angles):
    i, j = data['branch_endpoints'][k]
    gain = data['base_mva'] / (data['branch_reactance_pu'][k] * data['branch_tap_ratio'][k])
    return gain * (angles[i-1] - angles[j-1] - data['branch_shift_rad'][k])


def generate_data(seed: int, profile: dict) -> dict:
    rng = random.Random(seed)
    n = int(profile['num_buses'])
    margin = float(profile['rating_margin'])
    sites, angles, endpoints, circuits = _network(n, rng)
    units = []
    data = {key: [] for key in DATA_FIELDS}
    data.update(num_buses=n, num_branches=len(endpoints), base_mva=100.0,
                bus_ids=list(range(1, n + 1)), branch_endpoints=endpoints,
                reference_buses=[1], reference_angles_rad=[angles[0]],
                synthetic_assets={'sites': sites, 'circuits': circuits, 'units': units,
                                  'rating_margin': margin})
    export = [0.0] * n
    for k, circuit in enumerate(circuits):
        kind = circuit['kind']
        shift_deg = 0.0
        if kind == 'transformer':
            reactance = rng.uniform(0.05, 0.12)
            tap = rng.choice([0.975, 1.0, 1.025])
            if rng.random() < 0.1:
                shift_deg = rng.uniform(-1.0, 1.0)
            floor_mw = 25.0
        else:
            reactance = 0.012 + 0.0012 * circuit['length_km']
            tap, floor_mw = 1.0, 10.0
        data['branch_reactance_pu'].append(reactance)
        data['branch_tap_ratio'].append(tap)
        data['branch_shift_rad'].append(math.radians(shift_deg))
        flow = _flow(data, k, angles)
        i, j = endpoints[k]
        export[i-1] += flow
        export[j-1] -= flow
        baseline = max(abs(flow), floor_mw)
        unlimited = kind == 'loop' and rng.random() < 0.05
        circuit.update(shift_deg=shift_deg, baseline_rating_mw=baseline)
        data['branch_rating_mw'].append(0.0 if unlimited else baseline * (1.0 + margin))

    outputs = []
    for pos, net in enumerate(export):
        site = sites[pos]
        consumption = max(-net, 0.0)
        shunt_fraction = rng.uniform(0.0, 0.02) if consumption > 0 else 0.0
        shunt = shunt_fraction * consumption
        site['shunt_fraction'] = shunt_fraction
        data['shunt_demand_mw'].append(shunt)
        data['demand_mw'].append(consumption - shunt)
        shares = []
        if net > 0:
            shares = [1.0]
            if rng.random() < 0.3:
                first = rng.uniform(0.35, 0.65)
                shares = [first, 1.0 - first]
        elif net < 0 and site['role'] != 'plant' and rng.random() < 0.15:
            shares = [0.0]
        for share in shares:
            output = share * max(net, 0.0)
            if share == 0.0:
                kind, operating = 'peaker', 0.0
                capacity = rng.uniform(15.0, 60.0)
                minimum = 0.0
                price = rng.uniform(7.0, 10.0)
            else:
                kind, operating = 'exporter', rng.uniform(0.55, 0.85)
                capacity = output / operating
                minimum = 0.2 * capacity
                price = rng.uniform(2.0, 4.0) if site['role'] == 'plant' else rng.uniform(4.0, 7.0)
            heat = rng.uniform(7.0, 10.0)
            rise = rng.uniform(1.0, 3.0)
            idle = rng.uniform(0.05, 0.2)
            units.append({'kind': kind, 'in_service': True, 'export_share': share,
                          'operating_fraction': operating, 'fuel_usd_per_mmbtu': price,
                          'base_heat_mmbtu_per_mwh': heat, 'heat_rise_mmbtu_per_mwh': rise,
                          'idle_mmbtu_per_h_per_mw': idle})
            data['generator_buses'].append(pos + 1)
            data['generator_min_mw'].append(minimum)
            data['generator_max_mw'].append(capacity)
            data['generator_cost_coefficients'].append([price * rise / (2.0 * capacity),
                                                        price * heat, price * idle * capacity])
            outputs.append(output)
    data['num_generators'] = len(outputs)
    data['feasibility_witness'] = model_from_solution(data, {'bus_angle_rad': angles,
                                                            'generator_output_mw': outputs})
    return data


def build_model(data: dict) -> Model:
    model = Model('dcopf')
    buses = data['bus_ids']
    fixed = [None] * len(buses)
    for i, angle in zip(data['reference_buses'], data['reference_angles_rad']):
        fixed[i-1] = angle
    theta = [model.addVar(name=f'theta_{i}', vtype='C', lb=fixed[i-1], ub=fixed[i-1]) for i in buses]
    p = []
    balance = [[] for i in buses]
    for g, i in enumerate(data['generator_buses']):
        unit = model.addVar(name=f'p_{g}', vtype='C', lb=data['generator_min_mw'][g],
                            ub=data['generator_max_mw'][g])
        p.append(unit)
        balance[i-1].append(unit)
    for k, (i, j) in enumerate(data['branch_endpoints']):
        flow = _flow(data, k, theta)
        balance[i-1].append(-flow)
        balance[j-1].append(flow)
        rating = data['branch_rating_mw'][k]
        if rating > 0:
            model.addCons(flow <= rating, name=f'rating_{k}_0')
            model.addCons(-flow <= rating, name=f'rating_{k}_1')
    for i in buses:
        terms = balance[i-1]
        if terms:
            load = data['demand_mw'][i-1] + data['shunt_demand_mw'][i-1]
            model.addCons(quicksum(terms) == load, name=f'balance_{i}')
    objective = quicksum(c2 * unit * unit + c1 * unit + c0
                         for unit, (c2, c1, c0) in zip(p, data['generator_cost_coefficients']))
    set_nonlinear_objective(model, objective, 'minimize')
    return model


def solution_from_model(data, values) -> dict:
    return {'generator_output_mw': [float(values[f'p_{g}']) for g in range(data['num_generators'])],
            'bus_angle_rad': [float(values[f'theta_{i}']) for i in data['bus_ids']]}


def model_from_solution(data, solution) -> dict:
    values = {f'p_{g}': solution['generator_output_mw'][g] for g in range(data['num_generators'])}
    values.update({f'theta_{i}': solution['bus_angle_rad'][i-1] for i in data['bus_ids']})
    return values
