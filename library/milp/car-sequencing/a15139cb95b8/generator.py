import math
import random
import pyscipopt


DATA_FIELDS = {
    'num_cars': 'Total number of cars and sequence positions, equal to the sum of class_demands.',
    'num_options': 'Number of installation options, in the order shared by the station arrays and requirement columns.',
    'num_classes': 'Number of car classes, in the order shared by the demands and requirement rows.',
    'class_demands': 'class_demands[c] is the number of cars ordered from class c, in cars.',
    'class_option_requirements': 'class_option_requirements[c][o] is 1 if each car of class c requires option o and 0 otherwise.',
    'option_window_sizes': 'option_window_sizes[o] is the length of a full window for option o, in consecutive sequence positions.',
    'option_capacities': 'option_capacities[o] is the maximum number of cars requiring option o in one full window, in cars.'
}

SOLUTION_FIELDS = {
    'class_at_position': 'class_at_position[c][t] is 1 if a car of class c occupies position t and 0 otherwise, with both indices starting at zero.'
}


def _x(c, t):
    return f'x_{c}_{t}'


def _synthetic_order(rng, n, idle, windows, capacities):
    active = []
    for o, q in enumerate(windows):
        residues = active[1] if o == 2 else range(q)
        active.append(rng.sample(residues, capacities[o]))
    k = math.floor(idle * max(0, n - 30))
    pauses = [set(rng.sample(range(30, n), k)) for o in range(len(windows))]
    slot = [0] * len(windows)
    cars = []
    catalog = []
    for t in range(n):
        row = [0] * len(windows)
        for o, q in enumerate(windows):
            if t not in pauses[o]:
                row[o] = int(slot[o] % q in active[o])
                slot[o] += 1
        cars.append(row)
        if row not in catalog:
            catalog.append(row)
    catalog.sort()
    initial = cars[:30]
    while len(catalog) > 30:
        # The sorted catalog resolves equal frequencies and equal subset sizes lexicographically.
        rare = min((row for row in catalog if row not in initial), key=cars.count)
        subsets = [row for row in catalog if row != rare and all(a <= b for a, b in zip(row, rare))]
        replacement = max(subsets, key=sum)
        cars = [replacement if row == rare else row for row in cars]
        catalog.remove(rare)
    return [catalog, [catalog.index(row) for row in cars]]


def generate_data(seed: int, profile: dict) -> dict:
    n = int(profile['num_cars'])
    idle = float(profile['idle_fraction'])
    windows = [2, 3, 3, 5, 5]
    capacities = [1, 2, 1, 2, 1]
    if n == 10:
        catalog = [[1, 0, 1, 1, 0], [0, 0, 0, 1, 0], [0, 1, 0, 0, 1], [0, 1, 0, 1, 0], [1, 0, 1, 0, 0], [1, 1, 0, 0, 0]]
        sequence = [0, 1, 5, 2, 4, 3, 3, 4, 2, 5]
    else:
        catalog, sequence = _synthetic_order(random.Random(seed), n, idle, windows, capacities)
    classes = range(len(catalog))
    return {
        'num_cars': n,
        'num_options': len(windows),
        'num_classes': len(catalog),
        'class_demands': [sequence.count(c) for c in classes],
        'class_option_requirements': catalog,
        'option_window_sizes': windows,
        'option_capacities': capacities,
        'feasibility_witness': {_x(c, t): int(chosen == c) for c in classes for t, chosen in enumerate(sequence)}
    }


def build_model(data: dict) -> pyscipopt.Model:
    model = pyscipopt.Model('carsequencing')
    n = data['num_cars']
    classes = range(data['num_classes'])
    positions = range(n)
    x = [[model.addVar(name=_x(c, t), vtype='B', lb=0, ub=1) for t in positions] for c in classes]
    for t in positions:
        model.addCons(pyscipopt.quicksum(x[c][t] for c in classes) == 1, name=f'occupancy_{t}')
    for c in classes:
        model.addCons(pyscipopt.quicksum(x[c]) == data['class_demands'][c], name=f'demand_{c}')
    for o in range(data['num_options']):
        required = [c for c in classes if data['class_option_requirements'][c][o]]
        q = data['option_window_sizes'][o]
        for s in range(n - q + 1):
            terms = [x[c][t] for c in required for t in range(s, s + q)]
            if terms:
                model.addCons(pyscipopt.quicksum(terms) <= data['option_capacities'][o], name=f'capacity_{o}_{s}')
    model.setObjective(0, sense='minimize')
    return model


def solution_from_model(data, values) -> dict:
    return {'class_at_position': [[int(values[_x(c, t)] > 0.5) for t in range(data['num_cars'])] for c in range(data['num_classes'])]}


def model_from_solution(data, solution) -> dict:
    assignment = solution['class_at_position']
    return {_x(c, t): assignment[c][t] for c in range(data['num_classes']) for t in range(data['num_cars'])}
