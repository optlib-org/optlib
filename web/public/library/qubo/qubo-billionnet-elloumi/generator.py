import math
import random
from pyscipopt import Model, quicksum
from pyscipopt.recipes.nonlinear import set_nonlinear_objective


parameter_schema = [
    {'name': 'n', 'type': 'integer', 'default': 120, 'minimum': 32, 'maximum': 960, 'role': 'size', 'description': 'Number of binary decisions and order of Q.'},
    {'name': 'density', 'type': 'number', 'default': 0.3, 'minimum': 0.1, 'maximum': 1.0, 'role': 'difficulty', 'description': 'Probability that an unordered pair has a nonzero coefficient.'},
]

DATA_FIELDS = {
    'n': 'Dimensionless number of binary decisions, labeled 1 through n.',
    'diagonal_coefficients': 'Entry i-1 is the integer Q[i,i] in objective units for decision i.',
    'off_diagonal_nonzeros': 'Row i-1 lists in increasing order the labels j > i with dimensionless indicator 1. All omitted upper-triangle indicators are 0.',
    'off_diagonal_coefficients': 'Entry k of row i-1 is the integer Q[i,j] = Q[j,i] in objective units for j at position k of the corresponding indicator row, with k counted from zero.',
    'q': 'Row i-1, column j-1 holds the integer Q[i,j] in objective units in the maximization convention, including zeros at inactive pairs.',
    'seed': 'Dimensionless integer seed identifying this realization within its size and density class.',
}

SOLUTION_FIELDS = {
    'x': 'Length-n binary list in ascending decision order. Entry i-1 is 1 if decision i is selected and 0 otherwise.',
}


def _active_columns(n, density, rng):
    if density == 1.0:
        return [list(range(i + 2, n + 1)) for i in range(n)]

    log_failure = math.log1p(-density)
    offset = math.floor(math.log1p(-rng.random()) / log_failure)
    columns = [[] for i in range(n)]
    for i in range(n):
        width = n - i - 1
        while offset < width:
            columns[i].append(i + 2 + offset)
            offset += 1 + math.floor(math.log1p(-rng.random()) / log_failure)
        # Carry the unused part of the gap into the next upper-triangle row.
        offset -= width
    return columns


def generate_data(seed: int, profile: dict) -> dict:
    n = int(profile['n'])
    density = float(profile['density'])
    rng = random.Random(seed)
    witness = {f'x_{i}': 0 for i in range(1, n + 1)}
    diagonal = [rng.randint(-100, 100) for i in range(n)]
    columns = _active_columns(n, density, rng)
    coefficients = [[] for i in range(n)]
    q = [[0] * n for i in range(n)]
    for i, row in enumerate(columns):
        q[i][i] = diagonal[i]
        for j in row:
            draw = rng.randrange(-50, 50)
            value = draw if draw < 0 else draw + 1
            coefficients[i].append(value)
            q[i][j - 1] = q[j - 1][i] = value
    return {
        'n': n,
        'diagonal_coefficients': diagonal,
        'off_diagonal_nonzeros': columns,
        'off_diagonal_coefficients': coefficients,
        'q': q,
        'seed': seed,
        'feasibility_witness': witness,
    }


def build_model(data: dict) -> Model:
    model = Model('bequbo')
    x = [model.addVar(name=f'x_{i}', vtype='B', lb=0, ub=1)
         for i in range(1, data['n'] + 1)]
    linear = quicksum(c * x[i] for i, c in enumerate(data['diagonal_coefficients']))
    interactions = quicksum(
        2 * c * x[i] * x[j - 1]
        for i, row in enumerate(data['off_diagonal_nonzeros'])
        for j, c in zip(row, data['off_diagonal_coefficients'][i])
    )
    set_nonlinear_objective(model, linear + interactions, 'maximize')
    return model


def solution_from_model(data: dict, values: dict) -> dict:
    return {'x': [int(round(values[f'x_{i}'])) for i in range(1, data['n'] + 1)]}


def model_from_solution(data: dict, solution: dict) -> dict:
    return {f'x_{i}': solution['x'][i - 1] for i in range(1, data['n'] + 1)}
