"""Balanced fixed-charge transportation with continuous shipments.

The supplied problem definition specifies the complete route set, exact balances,
benchmark totals and cost ranges. Synthetic margins use independent uniform
positive integer compositions. Untabulated dimensions use 1000 units per source.
Route prices use independent discrete uniform draws within the specified ranges.
"""

import math
import random
import pyscipopt


parameter_schema = [
    {'name': 'n_sources', 'type': 'integer', 'role': 'size', 'minimum': 1, 'maximum': 80, 'default': 10, 'description': 'Number of supply origins.'},
    {'name': 'n_sinks', 'type': 'integer', 'role': 'size', 'minimum': 1, 'maximum': 240, 'default': 30, 'description': 'Number of demand destinations.'},
    {'name': 'charge_type', 'type': 'integer', 'role': 'data', 'minimum': 0, 'maximum': 7, 'default': 0, 'description': 'Instance-wide fixed-charge type, numbered from 0 for A through 7 for H.'}
]

DATA_FIELDS = {
    'n_sources': 'Number of sources, indexed by i from zero through n_sources minus one.',
    'n_sinks': 'Number of sinks, indexed by j from zero through n_sinks minus one.',
    'supplies': 'supplies[i] is the positive integer supply at source i in commodity units.',
    'demands': 'demands[j] is the positive integer demand at sink j in commodity units. Total demand equals total supply.',
    'routes': 'All directed source-to-sink pairs [i, j], ordered first by source i and then by sink j.',
    'unit_costs': 'unit_costs[i][j] is the shipping cost from source i to sink j in currency units per commodity unit.',
    'fixed_costs': 'fixed_costs[i][j] is the one-time charge in currency units for positive shipment from source i to sink j.'
}

SOLUTION_FIELDS = {
    'shipments': 'shipments[i][j] is the nonnegative continuous quantity shipped from source i to sink j in commodity units.',
    'route_used': 'route_used[i][j] is 1 exactly when shipments[i][j] is positive and is 0 otherwise.'
}


def _partition(rng, total, count):
    cuts = sorted(rng.sample(range(1, total), count - 1))
    return [0] + cuts + [total]


def generate_data(seed: int, profile: dict) -> dict:
    rng = random.Random(seed)
    n = int(profile['n_sources'])
    m = int(profile['n_sinks'])
    charge_type = int(profile['charge_type'])
    total = 15000 if n == 10 and m in (20, 30) else 1000 * n
    source = _partition(rng, total, n)
    sink = _partition(rng, total, m)
    routes = [[i, j] for i in range(n) for j in range(m)]
    witness = {}
    # Interval intersections exhaust both margins and fit within both endpoints' quantities.
    for i, j in routes:
        start = max(source[i], sink[j])
        end = min(source[i + 1], sink[j + 1])
        quantity = max(0, end - start)
        witness[f'x_{i}_{j}'] = quantity
        witness[f'y_{i}_{j}'] = int(quantity > 0)

    low = 50 * 2 ** charge_type
    return {
        'n_sources': n,
        'n_sinks': m,
        'supplies': [source[i + 1] - source[i] for i in range(n)],
        'demands': [sink[j + 1] - sink[j] for j in range(m)],
        'routes': routes,
        'unit_costs': [[rng.randint(3, 8) for j in range(m)] for i in range(n)],
        'fixed_costs': [[rng.randint(low, 4 * low) for j in range(m)] for i in range(n)],
        'feasibility_witness': witness
    }


def build_model(data: dict) -> pyscipopt.Model:
    model = pyscipopt.Model('fixed_charge_transportation')
    supplies = data['supplies']
    demands = data['demands']
    outgoing = [[] for _ in supplies]
    incoming = [[] for _ in demands]
    costs = []
    for i, j in data['routes']:
        capacity = min(supplies[i], demands[j])
        x = model.addVar(name=f'x_{i}_{j}', vtype='C', lb=0, ub=capacity)
        y = model.addVar(name=f'y_{i}_{j}', vtype='B', lb=0, ub=1)
        model.addCons(x <= capacity * y, name=f'activation_{i}_{j}')
        outgoing[i].append(x)
        incoming[j].append(x)
        costs.append(data['unit_costs'][i][j] * x + data['fixed_costs'][i][j] * y)

    for i, terms in enumerate(outgoing):
        if terms:
            model.addCons(pyscipopt.quicksum(terms) == supplies[i], name=f'supply_{i}')
    for j, terms in enumerate(incoming):
        if terms:
            model.addCons(pyscipopt.quicksum(terms) == demands[j], name=f'demand_{j}')
    model.setObjective(pyscipopt.quicksum(costs), 'minimize')
    return model


def _check_route(i, j, quantity, used):
    if not math.isfinite(quantity) or quantity < 0:
        raise ValueError(f'Invalid shipment on route [{i}, {j}].')
    if used not in (0, 1) or used != int(quantity > 0):
        raise ValueError(f'Route indicator disagrees with shipment on route [{i}, {j}].')


def solution_from_model(data: dict, values: dict) -> dict:
    n = data['n_sources']
    m = data['n_sinks']
    shipments = [[0.0] * m for i in range(n)]
    route_used = [[0] * m for i in range(n)]
    tolerance = 1e-6
    for i, j in data['routes']:
        indicator = values[f'y_{i}_{j}']
        if abs(indicator) <= tolerance:
            used = 0
        elif abs(indicator - 1) <= tolerance:
            used = 1
        else:
            raise ValueError(f'Invalid binary activation on route [{i}, {j}].')
        quantity = float(values[f'x_{i}_{j}'])
        # A closed route has exactly zero flow in the mathematical model.
        if used == 0 and abs(quantity) <= tolerance:
            quantity = 0.0
        _check_route(i, j, quantity, used)
        shipments[i][j] = quantity
        route_used[i][j] = used
    return {'shipments': shipments, 'route_used': route_used}


def model_from_solution(data: dict, solution: dict) -> dict:
    values = {}
    for i, j in data['routes']:
        quantity = solution['shipments'][i][j]
        used = solution['route_used'][i][j]
        _check_route(i, j, quantity, used)
        values[f'x_{i}_{j}'] = quantity
        values[f'y_{i}_{j}'] = int(used)
    return values
