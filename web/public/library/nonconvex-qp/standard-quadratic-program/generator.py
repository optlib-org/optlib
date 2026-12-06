import random
from pyscipopt import Model, quicksum
from pyscipopt.recipes.nonlinear import set_nonlinear_objective


parameter_schema = [
    {'name': 'n', 'type': 'integer', 'default': 200, 'minimum': 30, 'maximum': 1600, 'role': 'size', 'description': 'Number of simplex coordinates.'}
]

DATA_FIELDS = {
    'n': 'Count of simplex coordinates, equal to the number of rows and columns of Q.',
    'quadratic_coefficients': 'Entry [i][j] is the dimensionless coefficient Q[i,j] for the ordered pair of coordinates i and j in x. The two symmetric entries together contribute 2 Q[i,j] x[i] x[j] when i < j.'
}

SOLUTION_FIELDS = {
    'x': 'List of n dimensionless continuous weights in coordinate order. Each weight lies in [0,1] and their sum is one.'
}


def generate_data(seed: int, profile: dict) -> dict:
    n = int(profile['n'])
    witness = {f'x_{i}': int(i == 0) for i in range(n)}
    rng = random.Random(seed)
    q = [[0.0] * n for i in range(n)]
    for i in range(n):
        for j in range(i, n):
            coefficient = 1.0 - rng.random()
            q[i][j] = q[j][i] = coefficient

    has_concave_edge = any(
        2.0 * q[i][j] > q[i][i] + q[j][j]
        for i in range(n) for j in range(i + 1, n)
    )
    if not has_concave_edge:
        q[0][0] = q[1][1] = 0.25
        q[0][1] = q[1][0] = 0.75
    return {'n': n, 'quadratic_coefficients': q, 'feasibility_witness': witness}


def build_model(data: dict) -> Model:
    n = data['n']
    q = data['quadratic_coefficients']
    model = Model('StQP')
    x = [model.addVar(name=f'x_{i}', vtype='C', lb=0.0, ub=1.0) for i in range(n)]
    model.addCons(quicksum(x) == 1.0, name='normalization')
    objective = quicksum(q[i][i] * x[i] * x[i] for i in range(n)) + quicksum(
        2.0 * q[i][j] * x[i] * x[j] for i in range(n) for j in range(i + 1, n)
    )
    set_nonlinear_objective(model, objective, 'minimize')
    return model


def solution_from_model(data: dict, values: dict) -> dict:
    return {'x': [float(values[f'x_{i}']) for i in range(data['n'])]}


def model_from_solution(data: dict, solution: dict) -> dict:
    return {f'x_{i}': float(solution['x'][i]) for i in range(data['n'])}
