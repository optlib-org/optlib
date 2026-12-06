import random
from pyscipopt import Model, quicksum
from pyscipopt.recipes.nonlinear import set_nonlinear_objective


parameter_schema = [
    {'name': 'num_origins', 'type': 'integer', 'default': 15, 'minimum': 4, 'maximum': 120, 'role': 'size', 'description': 'Number of origins and equally many destinations.'},
    {'name': 'slack_level', 'type': 'integer', 'default': 4, 'minimum': 0, 'maximum': 4, 'role': 'difficulty', 'description': 'Index into the common door capacity slack percentages [5, 10, 15, 20, 30].'},
]

DATA_FIELDS = {
    'num_origins': 'Number of freight origins, indexed by m starting at zero.',
    'num_destinations': 'Number of freight destinations, indexed by n starting at zero.',
    'num_strip_doors': 'Number of inbound strip doors, indexed by i from zero in physical order along the dock.',
    'num_stack_doors': 'Number of outbound stack doors, indexed by j from zero starting at the same end as the strip doors.',
    'trip_counts': 'Entry [m][n] counts forklift trips from origin m to destination n during the transfer operation. Zero denotes no flow.',
    'door_distances': 'Entry [i][j] gives travel distance from strip door i to stack door j in door-spacing units.',
    'origin_volumes': 'Entry [m] gives the total freight sent by origin m in forklift-load units.',
    'destination_demands': 'Entry [n] gives the total freight received by destination n in forklift-load units.',
    'strip_capacities': 'Entry [i] gives the maximum freight strip door i can receive in forklift-load units.',
    'stack_capacities': 'Entry [j] gives the maximum freight stack door j can dispatch in forklift-load units.',
}

SOLUTION_FIELDS = {
    'origin_strip_assignment': 'Binary matrix indexed by origin m then strip door i. Entry [m][i] is 1 exactly when origin m uses door i.',
    'destination_stack_assignment': 'Binary matrix indexed by destination n then stack door j. Entry [n][j] is 1 exactly when destination n uses door j.',
}


def _greedy_witness(volumes, doors, slack, family):
    loads = [0] * doors
    assigned = [0] * len(volumes)
    for entity in sorted(range(len(volumes)), key=lambda k: (-volumes[k], k)):
        door = min(range(doors), key=lambda d: loads[d])
        assigned[entity] = door
        loads[door] += volumes[entity]
    if 100 * doors * max(loads) > (100 + slack) * sum(volumes):
        return None
    return {f'{family}_{k}_{d}': int(d == chosen)
            for k, chosen in enumerate(assigned) for d in range(doors)}


def generate_data(seed: int, profile: dict) -> dict:
    rng = random.Random(seed)
    size = int(profile['num_origins'])
    level = int(profile['slack_level'])
    slack = [5, 10, 15, 20, 30][level]
    doors = min(10, size // 2)
    trips = [[0] * size for _ in range(size)]
    for row in trips:
        n = rng.randrange(size)
        row[n] = rng.randint(10, 50)
    for n in range(size):
        if all(row[n] == 0 for row in trips):
            m = rng.randrange(size)
            trips[m][n] = rng.randint(10, 50)

    empty = [m * size + n for m, row in enumerate(trips)
             for n, count in enumerate(row) if count == 0]
    filled = size * size - len(empty)
    target = (size * size + 3) // 4
    for cell in rng.sample(empty, max(0, target - filled)):
        m, n = divmod(cell, size)
        trips[m][n] = rng.randint(10, 50)

    volumes = [sum(row) for row in trips]
    demands = [sum(column) for column in zip(*trips)]
    capacity = sum(volumes) * (100 + slack) / (100 * doors)
    data = {
        'num_origins': size,
        'num_destinations': size,
        'num_strip_doors': doors,
        'num_stack_doors': doors,
        'trip_counts': trips,
        'door_distances': [[8 + abs(i - j) for j in range(doors)] for i in range(doors)],
        'origin_volumes': volumes,
        'destination_demands': demands,
        'strip_capacities': [capacity] * doors,
        'stack_capacities': [capacity] * doors,
    }
    inbound = _greedy_witness(volumes, doors, slack, 'x')
    outbound = _greedy_witness(demands, doors, slack, 'y')
    if inbound is not None and outbound is not None:
        data['feasibility_witness'] = {**inbound, **outbound}
    return data


def build_model(data: dict) -> Model:
    model = Model('CDAP')
    origins = range(data['num_origins'])
    destinations = range(data['num_destinations'])
    strips = range(data['num_strip_doors'])
    stacks = range(data['num_stack_doors'])
    x = [[model.addVar(name=f'x_{m}_{i}', vtype='B', lb=0, ub=1)
          for i in strips] for m in origins]
    y = [[model.addVar(name=f'y_{n}_{j}', vtype='B', lb=0, ub=1)
          for j in stacks] for n in destinations]

    for m in origins:
        model.addCons(quicksum(x[m]) == 1, name=f'assignorigin_{m}')
    for n in destinations:
        model.addCons(quicksum(y[n]) == 1, name=f'assigndestination_{n}')
    for i in strips:
        load = quicksum(data['origin_volumes'][m] * x[m][i] for m in origins)
        model.addCons(load <= data['strip_capacities'][i], name=f'stripcapacity_{i}')
    for j in stacks:
        load = quicksum(data['destination_demands'][n] * y[n][j] for n in destinations)
        model.addCons(load <= data['stack_capacities'][j], name=f'stackcapacity_{j}')

    distances = data['door_distances']
    travel = quicksum(count * distances[i][j] * x[m][i] * y[n][j]
                      for m, row in enumerate(data['trip_counts'])
                      for n, count in enumerate(row) if count > 0
                      for i in strips for j in stacks)
    set_nonlinear_objective(model, travel, 'minimize')
    return model


def solution_from_model(data, values) -> dict:
    return {
        'origin_strip_assignment': [
            [int(round(values[f'x_{m}_{i}'])) for i in range(data['num_strip_doors'])]
            for m in range(data['num_origins'])],
        'destination_stack_assignment': [
            [int(round(values[f'y_{n}_{j}'])) for j in range(data['num_stack_doors'])]
            for n in range(data['num_destinations'])],
    }


def model_from_solution(data, solution) -> dict:
    x = solution['origin_strip_assignment']
    y = solution['destination_stack_assignment']
    values = {f'x_{m}_{i}': x[m][i] for m in range(data['num_origins'])
              for i in range(data['num_strip_doors'])}
    values.update({f'y_{n}_{j}': y[n][j] for n in range(data['num_destinations'])
                   for j in range(data['num_stack_doors'])})
    return values
