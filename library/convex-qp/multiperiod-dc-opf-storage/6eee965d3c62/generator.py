import math
import random
from pyscipopt import Model, quicksum
from pyscipopt.recipes.nonlinear import set_nonlinear_objective


parameter_schema = [
    {'name': 'districts', 'type': 'integer', 'minimum': 1, 'maximum': 96, 'default': 12, 'role': 'size', 'description': 'Number of three-bus transmission districts.'},
    {'name': 'periods', 'type': 'integer', 'minimum': 2, 'maximum': 168, 'default': 24, 'role': 'size', 'description': 'Number of consecutive hourly periods beginning at 08:00.'}
]

DATA_FIELDS = {
    'n_periods': 'Number of consecutive periods, indexed by t starting at zero.',
    'period_hours': 'Duration of each period in hours.',
    'n_buses': 'Number of buses, indexed by b starting at zero.',
    'n_branches': 'Number of in-service oriented branches, indexed by l starting at zero.',
    'n_generators': 'Number of conventional generators with fixed commitment, indexed by g starting at zero.',
    'n_renewables': 'Number of renewable generating units, indexed by r starting at zero.',
    'n_storage': 'Number of batteries, indexed by s starting at zero.',
    'districts': '[d] district attributes: scale and curtailable_fraction are dimensionless, offset is in hours, fuel_price in $/MMBtu, reactance in pu on 100 MVA for all three local lines, ramp_fractions in capacity fractions per hour in local generator order, wind_mw and solar_mw in MW, wind_phase in radians, duration in hours, eta_in and eta_out in MWh/MWh, loss_rate in fractions per hour.',
    'branch_buses': '[l][endpoint] zero-based bus IDs in from-bus, to-bus order.',
    'branch_flow_coefficient': '[l] DC flow coefficient in MW/radian.',
    'branch_phase_shift': '[l] transformer phase shift in radians in the from-to orientation.',
    'branch_flow_limit': '[l] bidirectional flow rating in MW, with null denoting unlimited flow.',
    'bus_load': '[t][b] active demand before curtailment in MW.',
    'bus_shunt_demand': '[b] fixed active shunt consumption at unit voltage in MW.',
    'curtailable_load': '[t][b] portion of demand eligible for shedding in MW.',
    'curtailment_price': '[t][b] price of unserved curtailable demand in $/MWh.',
    'generator_bus': '[g] connection bus ID of the conventional generator.',
    'generator_min_output': '[t][g] minimum committed active output in MW.',
    'generator_max_output': '[t][g] maximum committed active output in MW.',
    'initial_generator_output': '[g] active output immediately before period zero in MW, or an empty list when the first transition is omitted.',
    'ramp_up_rate': '[t][g] maximum dispatch increase in MW/h on the transition ending in t.',
    'ramp_down_rate': '[t][g] maximum dispatch decrease in MW/h on the transition ending in t.',
    'generation_cost_coefficients': '[t][g][coefficient] hourly quadratic, linear and constant generation cost coefficients in $/(h MW^2), $/MWh and $/h, respectively.',
    'ramp_wear_coefficient': '[t][g] wear cost per squared MW change for the transition ending in t, in $/MW^2.',
    'ramp_up_price': '[t][g] upward dispatch change price in $/MW for one transition.',
    'ramp_down_price': '[t][g] downward dispatch change price in $/MW for one transition.',
    'renewable_bus': '[r] connection bus ID of the renewable unit.',
    'renewable_type': '[r] technology of the renewable unit, wind or solar.',
    'wind_forecasts': '[t][r] two equiprobable wind forecasts in MW, lower then higher, or an empty list for solar.',
    'available_wind': '[t][r] arithmetic mean of the wind forecasts in MW, zero for solar.',
    'renewable_availability': '[t][r] maximum dispatch under the deterministic renewable forecast in MW.',
    'storage_bus': '[s] battery connection bus ID.',
    'charge_limit': '[t][s] maximum grid withdrawal for charging in MW.',
    'discharge_limit': '[t][s] maximum battery injection into the grid in MW.',
    'min_energy': '[t][s] minimum end-of-period energy in MWh.',
    'max_energy': '[t][s] maximum end-of-period energy in MWh.',
    'initial_energy': '[s] stored energy immediately before period zero in MWh.',
    'charge_efficiency': '[t][s] MWh added to storage per grid MWh withdrawn before standing losses.',
    'discharge_efficiency': '[t][s] MWh delivered to the grid per stored MWh withdrawn before standing losses.',
    'storage_loss_rate': '[t][s] fraction of average stored energy lost per hour.',
    'initial_energy_price': '[s] acquisition price in dollars per initial stored MWh.',
    'terminal_energy_price': '[s] terminal credit in dollars per recoverable MWh.'
}

SOLUTION_FIELDS = {
    'generator_output': '[t][g] conventional active output in MW.',
    'renewable_output': '[t][r] dispatched renewable active output in MW.',
    'load_curtailed': '[t][b] unserved curtailable demand in MW.',
    'bus_angle': '[t][b] angle in radians relative to the lowest-index bus in the connected component.',
    'branch_flow': '[t][l] active flow in MW, positive from the first branch endpoint to the second.',
    'charge_power': '[t][s] grid withdrawal for battery charging in MW.',
    'discharge_power': '[t][s] battery injection into the grid in MW.',
    'stored_energy': '[t][s] end-of-period stored energy in MWh.'
}

_LAYOUT = {
    'generator_output': ['p', 'n_generators'], 'renewable_output': ['w', 'n_renewables'],
    'load_curtailed': ['shed', 'n_buses'], 'bus_angle': ['theta', 'n_buses'],
    'branch_flow': ['f', 'n_branches'], 'charge_power': ['ch', 'n_storage'],
    'discharge_power': ['dis', 'n_storage'], 'stored_energy': ['e', 'n_storage']
}


def _name(family, t, i):
    return f'{family}_{t}_{i}'


def solution_from_model(data, values) -> dict:
    return {field: [[float(values[_name(family, t, i)]) for i in range(data[count])]
                    for t in range(data['n_periods'])]
            for field, (family, count) in _LAYOUT.items()}


def model_from_solution(data, solution) -> dict:
    values = {_name(family, t, i): float(value)
              for field, (family, _) in _LAYOUT.items()
              for t, row in enumerate(solution[field]) for i, value in enumerate(row)}
    previous = data['initial_generator_output']
    for t, outputs in enumerate(solution['generator_output']):
        for g, (current, prior) in enumerate(zip(outputs, previous)):
            change = current - prior
            values[_name('up', t, g)] = max(change, 0.0)
            values[_name('down', t, g)] = max(-change, 0.0)
        previous = outputs
    return values


def _district(rng, single, has_solar):
    z = 1.0 if single else rng.uniform(0.7, 1.3)
    return {
        'scale': z, 'offset': 0.0 if single else rng.uniform(-1, 1),
        'fuel_price': 4.0 if single else rng.uniform(3, 6),
        'reactance': rng.uniform(0.08, 0.12),
        'ramp_fractions': [rng.uniform(0.2, 0.5) for _ in range(3)],
        'wind_mw': 100 * z, 'solar_mw': 80 * z if has_solar else 0.0,
        'wind_phase': rng.uniform(0, math.tau),
        'duration': 2.5 if single else rng.uniform(1, 4),
        'eta_in': rng.uniform(0.85, 0.95), 'eta_out': rng.uniform(0.85, 0.95),
        'loss_rate': rng.uniform(0.0001, 0.001),
        'curtailable_fraction': 1.0 if single else rng.uniform(0.1, 0.3)
    }


def _demand(district, hour):
    angle = math.tau * (8 + hour + district['offset'] - 19) / 24
    return 450 * district['scale'] * (0.80 + 0.12 * math.cos(angle) + 0.08 * math.cos(2 * angle))


def generate_data(seed: int, profile: dict) -> dict:
    rng = random.Random(seed)
    n = int(profile['districts'])
    periods = int(profile['periods'])
    districts = [_district(rng, n == 1, d % 2 == 1) for d in range(n)]
    edges, coefficients, ratings = [], [], []
    renewable_bus, technologies = [], []
    for d, site in enumerate(districts):
        a = 3 * d
        edges.extend([[a, a + 1], [a, a + 2], [a + 1, a + 2]])
        coefficients.extend([100 / site['reactance']] * 3)
        ratings.extend([limit * site['scale'] for limit in [300, 240, 300]])
        renewable_bus.append(a + 1)
        technologies.append('wind')
        if site['solar_mw']:
            renewable_bus.append(a + 2)
            technologies.append('solar')
    ties = [[3 * d, 3 * (d + 1)] for d in range(n - 1)]
    if n >= 3:
        ties.append([3 * (n - 1), 0])
    edges.extend(ties)
    coefficients.extend([100 / 0.15] * len(ties))
    ratings.extend([100.0] * len(ties))

    capacities = [mw * site['scale'] for site in districts for mw in [200, 200, 500]]
    ramps = [mw * districts[g // 3]['ramp_fractions'][g % 3] for g, mw in enumerate(capacities)]
    ramp_prices = [price for _ in districts for price in [0, 0, 10]]
    fuel = [site['fuel_price'] for site in districts for _ in range(3)]
    power = [80 * site['scale'] for site in districts]
    energy = [mw * site['duration'] for mw, site in zip(power, districts)]
    energy_prices = [7 * site['fuel_price'] for site in districts]
    data = {
        'n_periods': periods, 'period_hours': 1.0, 'districts': districts,
        'n_buses': 3 * n, 'n_generators': 3 * n, 'n_branches': len(edges),
        'n_renewables': len(renewable_bus), 'n_storage': n,
        'branch_buses': edges, 'branch_flow_coefficient': coefficients,
        'branch_phase_shift': [0.0] * len(edges), 'branch_flow_limit': ratings,
        'bus_shunt_demand': [0.0] * (3 * n),
        'generator_bus': [3 * d + k for d in range(n) for k in [0, 0, 1]],
        'initial_generator_output': [_demand(site, -1) * share for site in districts for share in [0.25, 0.25, 0.5]],
        'generation_cost_coefficients': [[[0.002 * price, 7 * price, 0.0] for price in fuel] for _ in range(periods)],
        'renewable_bus': renewable_bus, 'renewable_type': technologies,
        'storage_bus': [3 * d + 2 for d in range(n)], 'initial_energy': [cap / 2 for cap in energy],
        'initial_energy_price': energy_prices, 'terminal_energy_price': energy_prices.copy(),
        'bus_load': [], 'curtailable_load': [], 'wind_forecasts': [], 'available_wind': [], 'renewable_availability': []
    }
    stationary = {
        'curtailment_price': [1000.0] * (3 * n), 'generator_min_output': [0.0] * (3 * n),
        'generator_max_output': capacities, 'ramp_up_rate': ramps, 'ramp_down_rate': ramps,
        'ramp_wear_coefficient': [0.01] * (3 * n), 'ramp_up_price': ramp_prices, 'ramp_down_price': ramp_prices,
        'charge_limit': power, 'discharge_limit': power, 'max_energy': energy, 'min_energy': [0.0] * n,
        'charge_efficiency': [site['eta_in'] for site in districts],
        'discharge_efficiency': [site['eta_out'] for site in districts],
        'storage_loss_rate': [site['loss_rate'] for site in districts]
    }
    for key, row in stationary.items():
        data[key] = [row.copy() for _ in range(periods)]
    for t in range(periods):
        load = [mw for site in districts for mw in [0.0, 0.0, _demand(site, t)]]
        data['bus_load'].append(load)
        data['curtailable_load'].append([mw * districts[b // 3]['curtailable_fraction'] for b, mw in enumerate(load)])
        forecasts, wind, availability = [], [], []
        for b, technology in zip(renewable_bus, technologies):
            site = districts[b // 3]
            if technology == 'wind':
                center = 0.5 + 0.25 * math.cos(math.tau * t / 36 + site['wind_phase'])
                pair = [site['wind_mw'] * (center + offset) for offset in [-0.1, 0.1]]
                forecasts.append(pair)
                wind.append(sum(pair) / 2)
                availability.append(wind[-1])
            else:
                local_hour = (8 + t + site['offset']) % 24
                sunlight = math.sin(math.pi * (local_hour - 6) / 12) if 6 < local_hour < 18 else 0.0
                forecasts.append([])
                wind.append(0.0)
                availability.append(site['solar_mw'] * sunlight)
        data['wind_forecasts'].append(forecasts)
        data['available_wind'].append(wind)
        data['renewable_availability'].append(availability)
    data['feasibility_witness'] = _witness(data)
    return data


def _witness(data):
    periods = data['n_periods']
    schedule = {field: [[0.0] * data[count] for _ in range(periods)] for field, (_, count) in _LAYOUT.items()}
    prior_energy = data['initial_energy']
    for t in range(periods):
        angles = schedule['bus_angle'][t]
        outputs = schedule['generator_output'][t]
        for s, b in enumerate(data['storage_bus']):
            demand = data['bus_load'][t][b]
            first = 3 * s
            outputs[first:first + 3] = [demand / 4, demand / 4, demand / 2]
            angles[b] = -demand / (2 * data['branch_flow_coefficient'][first + 1])
            half_loss = data['period_hours'] * data['storage_loss_rate'][t][s] / 2
            schedule['stored_energy'][t][s] = prior_energy[s] * (1 - half_loss) / (1 + half_loss)
        prior_energy = schedule['stored_energy'][t]
        for l, (a, b) in enumerate(data['branch_buses']):
            schedule['branch_flow'][t][l] = data['branch_flow_coefficient'][l] * (angles[a] - angles[b] - data['branch_phase_shift'][l])
    return model_from_solution(data, schedule)


def _reference_buses(n, edges):
    neighbors = [[] for _ in range(n)]
    for a, b in edges:
        neighbors[a].append(b)
        neighbors[b].append(a)
    seen = [False] * n
    references = set()
    for root in range(n):
        if seen[root]:
            continue
        references.add(root)
        seen[root] = True
        stack = [root]
        while stack:
            for b in neighbors[stack.pop()]:
                if not seen[b]:
                    seen[b] = True
                    stack.append(b)
    return references


def _row(model, family, t, lower, upper):
    return [model.addVar(name=_name(family, t, i), vtype='C', lb=lo, ub=hi)
            for i, (lo, hi) in enumerate(zip(lower, upper))]


def build_model(data: dict) -> Model:
    model = Model('MOST')
    h = data['period_hours']
    buses = data['n_buses']
    edges = data['branch_buses']
    references = _reference_buses(buses, edges)
    angle_bounds = [0.0 if b in references else None for b in range(buses)]
    ratings = data['branch_flow_limit']
    flow_lower = [-limit if limit is not None else None for limit in ratings]
    prior_p = data['initial_generator_output']
    prior_e = data['initial_energy']
    gen_zero = [0.0] * data['n_generators']
    storage_zero = [0.0] * data['n_storage']
    costs = []
    for t in range(data['n_periods']):
        p = _row(model, 'p', t, data['generator_min_output'][t], data['generator_max_output'][t])
        w = _row(model, 'w', t, [0.0] * data['n_renewables'], data['renewable_availability'][t])
        shed = _row(model, 'shed', t, [0.0] * buses, data['curtailable_load'][t])
        theta = _row(model, 'theta', t, angle_bounds, angle_bounds)
        f = _row(model, 'f', t, flow_lower, ratings)
        ch = _row(model, 'ch', t, storage_zero, data['charge_limit'][t])
        dis = _row(model, 'dis', t, storage_zero, data['discharge_limit'][t])
        e = _row(model, 'e', t, data['min_energy'][t], data['max_energy'][t])
        injection = [[shed[b]] for b in range(buses)]
        for g, b in enumerate(data['generator_bus']):
            injection[b].append(p[g])
            quadratic, linear, fixed = data['generation_cost_coefficients'][t][g]
            costs.append(h * (quadratic * p[g] * p[g] + linear * p[g] + fixed))
        for r, b in enumerate(data['renewable_bus']):
            injection[b].append(w[r])
        for l, (a, b) in enumerate(edges):
            difference = theta[a] - theta[b] - data['branch_phase_shift'][l]
            model.addCons(f[l] == data['branch_flow_coefficient'][l] * difference, name=_name('flow', t, l))
            injection[a].append(-f[l])
            injection[b].append(f[l])
        for s, b in enumerate(data['storage_bus']):
            injection[b].append(dis[s] - ch[s])
            transfer = data['charge_efficiency'][t][s] * ch[s] - dis[s] / data['discharge_efficiency'][t][s]
            loss = (prior_e[s] + e[s]) * (data['storage_loss_rate'][t][s] / 2)
            model.addCons(e[s] - prior_e[s] == h * (transfer - loss), name=_name('energy', t, s))
        for b, terms in enumerate(injection):
            model.addCons(quicksum(terms) == data['bus_load'][t][b] + data['bus_shunt_demand'][b], name=_name('balance', t, b))
            costs.append(h * data['curtailment_price'][t][b] * shed[b])
        if prior_p:
            up = _row(model, 'up', t, gen_zero, [h * rate for rate in data['ramp_up_rate'][t]])
            down = _row(model, 'down', t, gen_zero, [h * rate for rate in data['ramp_down_rate'][t]])
            for g, output in enumerate(p):
                change = output - prior_p[g]
                model.addCons(up[g] - down[g] == change, name=_name('ramp', t, g))
                costs.append(data['ramp_wear_coefficient'][t][g] * change * change
                             + data['ramp_up_price'][t][g] * up[g] + data['ramp_down_price'][t][g] * down[g])
        prior_p, prior_e = p, e
    for s, final_energy in enumerate(prior_e):
        recoverable = data['discharge_efficiency'][-1][s] * final_energy
        costs.append(data['initial_energy_price'][s] * data['initial_energy'][s] - data['terminal_energy_price'][s] * recoverable)
    set_nonlinear_objective(model, quicksum(costs), 'minimize')
    return model
