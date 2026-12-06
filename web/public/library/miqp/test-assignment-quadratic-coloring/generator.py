import math
import random
from pyscipopt import Model, quicksum
from pyscipopt.recipes.nonlinear import set_nonlinear_objective


parameter_schema = [
    {'name': 'num_desks', 'type': 'integer', 'default': 60, 'minimum': 6, 'maximum': 480, 'role': 'size', 'description': 'Number of desks in the classroom.'},
    {'name': 'num_variants', 'type': 'integer', 'default': 5, 'minimum': 2, 'maximum': 8, 'role': 'difficulty', 'description': 'Number of labeled exam variants available at each desk.'},
]

DATA_FIELDS = {
    'num_desks': 'Count of classroom desks, indexed from 0 through num_desks - 1.',
    'num_variants': 'Count of exam variants, indexed from 0 through num_variants - 1.',
    'desk_positions': 'desk_positions[i] gives the center of desk i in meters as [horizontal position, front-to-back position].',
    'proximity_weights': 'proximity_weights[i][j-i-1] gives the same-variant penalty in points for desks i < j, including zero penalties. The final row is empty.',
}

SOLUTION_FIELDS = {
    'desk_variant_assignment': 'desk_variant_assignment[i][v] is 1 if desk i receives variant v and 0 otherwise. Each desk row contains exactly one 1.',
}


def generate_data(seed: int, profile: dict) -> dict:
    n = int(profile['num_desks'])
    k = int(profile['num_variants'])
    witness = {f'x_{i}_{v}': int(v == 0) for i in range(n) for v in range(k)}
    rng = random.Random(seed)
    columns = math.ceil(math.sqrt(n))
    positions = []
    for i in range(n):
        row, col = divmod(i, columns)
        horizontal = 1.0 + 1.05 * col + 0.90 * (col // 4)
        depth = 1.0 + 1.25 * row
        positions.append([rng.uniform(horizontal - 0.08, horizontal + 0.08),
                          rng.uniform(depth - 0.08, depth + 0.08)])

    weights = []
    for i in range(n):
        pair_weights = []
        for j in range(i + 1, n):
            distance = math.dist(positions[i], positions[j])
            pair_weights.append(4.0 * max(0.0, 1.0 - distance / 5.0) ** 2)
        weights.append(pair_weights)
    return {'num_desks': n, 'num_variants': k, 'desk_positions': positions,
            'proximity_weights': weights, 'feasibility_witness': witness}


def build_model(data: dict) -> Model:
    model = Model('test_assignment')
    n = data['num_desks']
    k = data['num_variants']
    x = []
    for i in range(n):
        row = [model.addVar(name=f'x_{i}_{v}', vtype='B', lb=0, ub=1) for v in range(k)]
        x.append(row)
        model.addCons(quicksum(row) == 1, name=f'assign_{i}')

    objective = quicksum(
        (weight / 2.0) * ((x[i][v] + x[j][v]) ** 2 - x[i][v] - x[j][v])
        for i, weights in enumerate(data['proximity_weights'])
        for j, weight in enumerate(weights, start=i + 1) if weight > 0.0
        for v in range(k)
    )
    set_nonlinear_objective(model, objective, 'minimize')
    return model


def solution_from_model(data: dict, values: dict) -> dict:
    assignment = [[int(round(values[f'x_{i}_{v}'])) for v in range(data['num_variants'])]
                  for i in range(data['num_desks'])]
    return {'desk_variant_assignment': assignment}


def model_from_solution(data: dict, solution: dict) -> dict:
    assignment = solution['desk_variant_assignment']
    return {f'x_{i}_{v}': assignment[i][v]
            for i in range(data['num_desks']) for v in range(data['num_variants'])}
