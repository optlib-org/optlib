import math
import random
from pyscipopt import Model, quicksum
from pyscipopt.recipes.nonlinear import set_nonlinear_objective


parameter_schema = [
    {'name': 'n', 'type': 'integer', 'default': 20, 'minimum': 2, 'maximum': 160,
     'role': 'size', 'description': 'Number of facilities and number of available plant bays.'}
]

DATA_FIELDS = {
    'n': 'Number of facilities and number of locations, each labeled 1 through n.',
    'facility': 'facility[i-1] gives the parent facility label and the batches exchanged with that parent in each direction per period. Facility 1 has record [0, 0].',
    'location': 'location[k-1] gives the horizontal and vertical coordinates of bay k in aisle-length units.',
    'flow': 'flow[i-1][j-1] is the traffic from facility i to facility j in batches per period.',
    'distance': 'distance[k-1][l-1] is the rectilinear travel distance from bay k to bay l in aisle-length units.'
}

SOLUTION_FIELDS = {
    'assignment': 'assignment[i-1][k-1] is 1 exactly when facility i occupies bay k and 0 otherwise.'
}


def _x_name(i, k):
    return f'x_{i + 1}_{k + 1}'


def generate_data(seed: int, profile: dict) -> dict:
    n = int(profile['n'])
    rng = random.Random(seed)
    witness = {_x_name(i, k): int(i == k) for i in range(n) for k in range(n)}

    facility = [[0, 0]]
    for child in range(2, n + 1):
        facility.append([rng.randint(1, child - 1), rng.randint(1, 12)])

    width = math.isqrt(n - 1) + 1
    location = []
    for k in range(n):
        row, column = divmod(k, width)
        location.append([4 * column + rng.randint(0, 2), 4 * row + rng.randint(0, 2)])

    flow = [[0] * n for _ in range(n)]
    for i in range(1, n):
        parent, batches = facility[i]
        flow[i][parent - 1] = flow[parent - 1][i] = batches

    distance = [[0] * n for _ in range(n)]
    for k in range(n):
        xk, yk = location[k]
        for l in range(k + 1, n):
            xl, yl = location[l]
            distance[k][l] = distance[l][k] = abs(xk - xl) + abs(yk - yl)

    return {'n': n, 'facility': facility, 'location': location, 'flow': flow,
            'distance': distance, 'feasibility_witness': witness}


def build_model(data: dict) -> Model:
    n = data['n']
    flow = data['flow']
    distance = data['distance']
    model = Model('QAP')
    x = [[model.addVar(name=_x_name(i, k), vtype='B', lb=0, ub=1)
          for k in range(n)] for i in range(n)]

    for i in range(n):
        model.addCons(quicksum(x[i]) == 1, name=f'placement_{i + 1}')
    for k in range(n):
        model.addCons(quicksum(x[i][k] for i in range(n)) == 1, name=f'occupancy_{k + 1}')

    # Symmetry combines the two traffic directions for each facility edge.
    objective = quicksum(
        2 * flow[i][j] * distance[k][l] * x[i][k] * x[j][l]
        for i in range(n) for j in range(i + 1, n) if flow[i][j]
        for k in range(n) for l in range(n) if k != l
    )
    set_nonlinear_objective(model, objective, 'minimize')
    return model


def solution_from_model(data: dict, values: dict) -> dict:
    n = data['n']
    return {'assignment': [[int(values[_x_name(i, k)] >= 0.5) for k in range(n)]
                           for i in range(n)]}


def model_from_solution(data: dict, solution: dict) -> dict:
    n = data['n']
    assignment = solution['assignment']
    return {_x_name(i, k): assignment[i][k] for i in range(n) for k in range(n)}
