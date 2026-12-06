import math
import random
import pyscipopt


parameter_schema = {
    'additional_buses': {'type': 'integer', 'default': 30, 'minimum': 0, 'maximum': 250, 'description': 'Number of buses beyond the initial 50.'},
    'rating_factor': {'type': 'number', 'default': 1.0, 'minimum': 0.6, 'maximum': 1.5, 'description': 'Dimensionless multiplier on usable circuit ampacity.'}
}

DATA_FIELDS = {
    'num_buses': 'Number of buses in the grid.',
    'num_lines': 'Number of transmission circuits in the grid.',
    'buses': 'Consecutive bus IDs starting at 1, in ascending order. Bus 1 is the angle reference.',
    'lines': 'Endpoint bus IDs [i, j] by zero-based line ID. Positive flow travels from i to j.',
    'switchable_lines': 'Ascending zero-based IDs of circuits eligible for disconnection. The remaining circuits form the fixed tree.',
    'baseline_demand': 'Nominal active demand in MW at bus n, stored at position n-1.',
    'demand': 'Realized active demand in MW at bus n, stored at position n-1.',
    'min_generation': 'Minimum generator output in MW at bus n, stored at position n-1.',
    'max_generation': 'Maximum generator output in MW at bus n, stored at position n-1.',
    'marginal_cost': 'Marginal generation cost in currency units per MWh at bus n, stored at position n-1.',
    'susceptance': 'Positive DC transfer coefficient in MW per radian by zero-based line ID.',
    'forward_limit': 'Maximum MW from the first endpoint to the second by zero-based line ID.',
    'reverse_limit': 'Maximum MW from the second endpoint to the first by zero-based line ID.',
    'location': 'Substation coordinates [east, north] in km at bus n, stored at position n-1.',
    'customers': 'Number of equivalent customer connections at bus n, stored at position n-1.',
    'plant_type': 'Generator technology, steam or peaker, at bus n, stored at position n-1.',
    'heat_rate': 'Generator fuel consumption in GJ per MWh at bus n, stored at position n-1.',
    'conductor': 'Conductor class, heavy or standard, by zero-based line ID.'
}

SOLUTION_FIELDS = {
    'line_in_service': 'Binary statuses in switchable_lines order, with 1 for energized and 0 for open.',
    'dispatch': 'Active generation in MW in ascending bus ID order.',
    'flow': 'Signed active power in MW in line ID order, positive from the first endpoint to the second.',
    'voltage_angle': 'Voltage phase angle in radians in ascending bus ID order, relative to bus 1.'
}


def _spanning_tree(num_buses, lines, order):
    parent = list(range(num_buses + 1))

    def root(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    tree = set()
    for e in order:
        i, j = lines[e]
        a, b = root(i), root(j)
        if a != b:
            parent[b] = a
            tree.add(e)
            if len(tree) == num_buses - 1:
                break
    return tree


def generate_data(seed: int, profile: dict) -> dict:
    rng = random.Random(seed)
    count = 50 + int(profile['additional_buses'])
    rating_factor = float(profile['rating_factor'])
    line_count = round(count * 186 / 118)
    buses = list(range(1, count + 1))
    width = math.ceil(math.sqrt(count))
    location = [[25 * (k % width) + rng.uniform(-6, 6),
                 25 * (k // width) + rng.uniform(-6, 6)] for k in range(count)]

    # Stable distance ordering preserves bus-ID order on ties.
    pairs = [[i, j] for i in buses for j in range(i + 1, count + 1)]
    pairs.sort(key=lambda pair: math.dist(location[pair[0] - 1], location[pair[1] - 1]))
    corridors = _spanning_tree(count, pairs, range(len(pairs)))
    for e in range(len(pairs)):
        if len(corridors) == line_count:
            break
        corridors.add(e)
    lines = sorted(pairs[e] for e in corridors)
    order = list(range(line_count))
    rng.shuffle(order)
    fixed = _spanning_tree(count, lines, order)
    switchable = [e for e in range(line_count) if e not in fixed]

    centers = [location[k] for k in range(count)
               if (k % width) % 4 == 0 and (k // width) % 4 == 0]
    radius = [min(math.dist(point, center) for center in centers) for point in location]
    customers = [rng.randint(4000, math.floor(12000 + 55000 * math.exp(-r / 35))) for r in radius]
    baseline = [0.0015 * customers_at_bus for customers_at_bus in customers]
    demand = [rng.uniform(0.9 * load, 1.1 * load) for load in baseline]

    plant_type = ['peaker'] * count
    for first in range(0, count, 6):
        block = range(first, min(first + 6, count))
        plant_type[max(block, key=lambda k: radius[k])] = 'steam'
    capacity = [math.ceil(1.1 * load) + (140 if kind == 'steam' else 5)
                for load, kind in zip(baseline, plant_type)]
    heat_rate = [rng.uniform(9, 11) if kind == 'steam' else rng.uniform(10, 14) for kind in plant_type]
    marginal_cost = [rate * (2.5 if kind == 'steam' else 7) for rate, kind in zip(heat_rate, plant_type)]

    conductor = ['heavy' if rng.random() < 0.35 else 'standard' for _ in lines]
    susceptance = []
    rating = []
    for (i, j), kind in zip(lines, conductor):
        length = math.dist(location[i - 1], location[j - 1])
        reactance, ampacity = (0.32, 0.55) if kind == 'heavy' else (0.42, 0.30)
        susceptance.append(115 ** 2 / (length * reactance))
        rating.append(math.sqrt(3) * 115 * ampacity * rating_factor)

    data = {
        'num_buses': count, 'num_lines': line_count, 'buses': buses, 'lines': lines,
        'switchable_lines': switchable, 'baseline_demand': baseline, 'demand': demand,
        'min_generation': [0] * count, 'max_generation': capacity, 'marginal_cost': marginal_cost,
        'susceptance': susceptance, 'forward_limit': rating, 'reverse_limit': rating.copy(),
        'location': location, 'customers': customers, 'plant_type': plant_type,
        'heat_rate': heat_rate, 'conductor': conductor
    }
    data['feasibility_witness'] = model_from_solution(data, {
        'line_in_service': [1] * len(switchable), 'dispatch': demand,
        'flow': [0] * line_count, 'voltage_angle': [0] * count
    })
    return data


def _path_lengths(tree, start):
    '''Return the directed lengths from start to each bus and from each bus to start.'''
    outward = [0.0] * len(tree)
    inward = [0.0] * len(tree)
    stack = [(start, 0)]
    while stack:
        i, parent = stack.pop()
        for j, forward, reverse in tree[i]:
            if j != parent:
                outward[j] = outward[i] + forward
                inward[j] = inward[i] + reverse
                stack.append((j, i))
    return outward, inward


def build_model(data: dict) -> pyscipopt.Model:
    model = pyscipopt.Model('DCOTS')
    buses = data['buses']
    lines = data['lines']
    switchable = set(data['switchable_lines'])
    coefficient = data['susceptance']
    forward = data['forward_limit']
    reverse = data['reverse_limit']
    tree = [[] for _ in range(data['num_buses'] + 1)]
    for e, (i, j) in enumerate(lines):
        if e not in switchable:
            ahead = forward[e] / coefficient[e]
            back = reverse[e] / coefficient[e]
            tree[i].append((j, ahead, back))
            tree[j].append((i, back, ahead))

    from_ref, to_ref = _path_lengths(tree, 1)
    theta = [model.addVar(name=f'theta_{n}', vtype='C', lb=-from_ref[n], ub=to_ref[n]) for n in buses]
    p = [model.addVar(name=f'p_{n}', vtype='C', lb=data['min_generation'][n - 1],
                      ub=data['max_generation'][n - 1]) for n in buses]
    f = [model.addVar(name=f'f_{e}', vtype='C', lb=-reverse[e], ub=forward[e]) for e in range(len(lines))]
    incidence = [[] for _ in buses]
    for e, (i, j) in enumerate(lines):
        incidence[i - 1].append(f[e])
        incidence[j - 1].append(-f[e])
        dc_flow = coefficient[e] * (theta[i - 1] - theta[j - 1])
        if e not in switchable:
            model.addCons(f[e] == dc_flow, name=f'fixedflow_{e}')
            continue
        x = model.addVar(name=f'x_{e}', vtype='B', lb=0, ub=1)
        outward, inward = _path_lengths(tree, i)
        m_forward = coefficient[e] * outward[j]
        m_reverse = coefficient[e] * inward[j]
        model.addCons(f[e] >= dc_flow - m_forward * (1 - x), name=f'dclower_{e}')
        model.addCons(f[e] <= dc_flow + m_reverse * (1 - x), name=f'dcupper_{e}')
        model.addCons(f[e] <= forward[e] * x, name=f'forward_{e}')
        model.addCons(f[e] >= -reverse[e] * x, name=f'reverse_{e}')

    for n in buses:
        k = n - 1
        terms = [p[k]] + [-flow for flow in incidence[k]]
        model.addCons(pyscipopt.quicksum(terms) == data['demand'][k], name=f'balance_{n}')
    model.setObjective(pyscipopt.quicksum(cost * output for cost, output in zip(data['marginal_cost'], p)), 'minimize')
    return model


def solution_from_model(data, values) -> dict:
    return {
        'line_in_service': [int(round(values[f'x_{e}'])) for e in data['switchable_lines']],
        'dispatch': [float(values[f'p_{n}']) for n in data['buses']],
        'flow': [float(values[f'f_{e}']) for e in range(data['num_lines'])],
        'voltage_angle': [float(values[f'theta_{n}']) for n in data['buses']]
    }


def model_from_solution(data, solution) -> dict:
    values = {f'x_{e}': solution['line_in_service'][k] for k, e in enumerate(data['switchable_lines'])}
    for k, n in enumerate(data['buses']):
        values[f'p_{n}'] = solution['dispatch'][k]
        values[f'theta_{n}'] = solution['voltage_angle'][k]
    for e in range(data['num_lines']):
        values[f'f_{e}'] = solution['flow'][e]
    return values
