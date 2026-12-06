import random
import pyscipopt


DATA_FIELDS = {
    'num_orders': 'Number of indivisible orders in the order book, measured in orders.',
    'num_slab_sizes': 'Number of distinct casting capacity options.',
    'slab_sizes': 'slab_sizes[j] is the capacity of option j in order-weight units, in increasing order.',
    'num_colours': 'Number of available mill route labels, including routes absent from this order book.',
    'orders': 'orders[i] is [weight, colour] for order i, with weight in slab-capacity units and route colour in 1 through num_colours.',
    'max_colours_per_slab': 'Maximum number of distinct route colours allowed on one slab, measured in colours per slab.'
}

SOLUTION_FIELDS = {
    'order_to_slab': 'order_to_slab[i][s] is 1 if slab slot s receives the entire order i, and 0 otherwise.',
    'slab_size_choice': 'slab_size_choice[s][j] is 1 if slot s casts size option j, and 0 otherwise. The sum of all entries counts the slabs cast.',
    'colour_used': 'colour_used[s][c-1] is 1 if slot s contains an order of route colour c, and 0 otherwise. Each row covers the full route catalogue.'
}

parameter_schema = [
    {'name': 'num_orders', 'type': 'integer', 'default': 20, 'minimum': 20, 'maximum': 120,
     'role': 'size', 'description': 'Number of orders in the synthetic order book.'}
]

SLAB_SIZES = [12, 14, 17, 18, 19, 20, 23, 24, 25, 26, 27, 28, 29, 30, 32, 35, 39, 42, 43, 44]

REFERENCE_ORDERS = [
    [4,1], [22,2], [9,3], [5,4], [8,5], [3,6], [3,4], [4,7], [7,4], [7,8],
    [3,6], [2,6], [2,4], [8,9], [5,10], [7,11], [4,7], [7,11], [5,10], [7,11],
    [8,9], [3,1], [25,12], [14,13], [3,6], [22,14], [19,15], [19,15], [22,16], [22,17],
    [22,18], [20,19], [22,20], [5,21], [4,22], [10,23], [26,24], [17,25], [20,26], [16,27],
    [10,28], [19,29], [10,30], [10,31], [23,32], [22,33], [26,34], [27,35], [22,36], [27,37],
    [22,38], [22,39], [13,40], [14,41], [16,27], [26,34], [26,42], [27,35], [22,36], [20,43],
    [26,24], [22,44], [13,45], [19,46], [20,47], [16,48], [15,49], [17,50], [10,28], [20,51],
    [5,52], [26,24], [19,53], [15,54], [10,55], [10,56], [13,57], [13,58], [13,59], [12,60],
    [12,61], [18,62], [10,63], [18,64], [16,65], [20,66], [12,67], [6,68], [6,68], [15,69],
    [15,70], [15,70], [21,71], [30,72], [30,73], [30,74], [30,75], [23,76], [15,77], [15,78],
    [27,79], [27,80], [27,81], [27,82], [27,83], [27,84], [27,79], [27,85], [27,86], [10,87],
    [3,88]
]


def _colours(data):
    return sorted({colour for weight, colour in data['orders']})


def generate_data(seed: int, profile: dict) -> dict:
    rng = random.Random(seed)
    d = int(profile['num_orders'])
    orders = [rng.choice(REFERENCE_ORDERS).copy() for i in range(d)]
    data = {
        'num_orders': d,
        'num_slab_sizes': len(SLAB_SIZES),
        'slab_sizes': SLAB_SIZES.copy(),
        'num_colours': 88,
        'orders': orders,
        'max_colours_per_slab': 2
    }
    ranked = sorted(range(d), key=lambda i: (-orders[i][0], i))
    colours = _colours(data)
    witness = {}
    for s, owner in enumerate(ranked):
        for i in range(d):
            witness[f'x_{i}_{s}'] = int(i == owner)
        for j, size in enumerate(data['slab_sizes']):
            witness[f'y_{s}_{j}'] = int(size == 44)
        for c in colours:
            witness[f'z_{s}_{c}'] = int(c == orders[owner][1])
    data['feasibility_witness'] = witness
    return data


def build_model(data: dict) -> pyscipopt.Model:
    model = pyscipopt.Model('steel038')
    slots = range(data['num_orders'])
    options = range(data['num_slab_sizes'])
    sizes = data['slab_sizes']
    orders = data['orders']
    members = {c: [] for c in _colours(data)}
    for i, (weight, colour) in enumerate(orders):
        members[colour].append(i)

    def binary(name):
        return model.addVar(name=name, vtype='B', lb=0, ub=1)

    x = [[binary(f'x_{i}_{s}') for s in slots] for i in range(len(orders))]
    y = [[binary(f'y_{s}_{j}') for j in options] for s in slots]
    z = [{c: binary(f'z_{s}_{c}') for c in members} for s in slots]
    total = pyscipopt.quicksum
    loads = []
    capacities = []
    for i, (weight, colour) in enumerate(orders):
        model.addCons(total(x[i]) == 1, name=f'assign_{i}')
        for s in slots:
            model.addCons(x[i][s] <= z[s][colour], name=f'presence_{i}_{s}')

    for s in slots:
        count = total(y[s])
        load = total(weight * x[i][s] for i, (weight, colour) in enumerate(orders))
        capacity = total(sizes[j] * y[s][j] for j in options)
        loads.append(load)
        capacities.append(capacity)
        model.addCons(count <= 1, name=f'choice_{s}')
        model.addCons(load <= capacity, name=f'capacity_{s}')
        model.addCons(count <= total(row[s] for row in x), name=f'nonempty_{s}')
        for c, indices in members.items():
            model.addCons(z[s][c] <= total(x[i][s] for i in indices), name=f'support_{s}_{c}')
        model.addCons(total(z[s].values()) <= data['max_colours_per_slab'], name=f'colourlimit_{s}')

    for s in range(len(loads) - 1):
        model.addCons(loads[s] >= loads[s + 1], name=f'loadorder_{s}')
    model.setObjective(total(capacities), 'minimize')
    return model


def solution_from_model(data, values) -> dict:
    slots = range(data['num_orders'])
    options = range(data['num_slab_sizes'])
    colours = _colours(data)
    colour_used = [[0] * data['num_colours'] for s in slots]
    for s in slots:
        for c in colours:
            colour_used[s][c - 1] = int(values[f'z_{s}_{c}'] > 0.5)
    return {
        'order_to_slab': [[int(values[f'x_{i}_{s}'] > 0.5) for s in slots] for i in slots],
        'slab_size_choice': [[int(values[f'y_{s}_{j}'] > 0.5) for j in options] for s in slots],
        'colour_used': colour_used
    }


def model_from_solution(data, solution) -> dict:
    slots = range(data['num_orders'])
    assignment = solution['order_to_slab']
    orders = data['orders']
    loads = [sum(weight * assignment[i][s] for i, (weight, colour) in enumerate(orders)) for s in slots]
    ranked = sorted(slots, key=lambda s: (-loads[s], s))
    colours = _colours(data)
    values = {}
    for s, original in enumerate(ranked):
        for i in slots:
            values[f'x_{i}_{s}'] = int(assignment[i][original])
        for j in range(data['num_slab_sizes']):
            values[f'y_{s}_{j}'] = int(solution['slab_size_choice'][original][j])
        for c in colours:
            values[f'z_{s}_{c}'] = int(solution['colour_used'][original][c - 1])
    return values
