import math
import random
from pyscipopt import Model, quicksum
from pyscipopt.recipes.nonlinear import set_nonlinear_objective


BOUNDS = ((-100, 100), (-1, 1), (0, 1), (0, 100))
DENSITIES = (0.1, 0.5, 0.75, 1.0)
REPLICATES = 5

parameter_schema = [
    {'name': 'n', 'type': 'integer', 'default': 50, 'minimum': 6, 'maximum': 400, 'role': 'size', 'description': 'Number of selectable indices.'},
    {'name': 'selection_fraction', 'type': 'number', 'default': 0.2, 'minimum': 0, 'maximum': 1, 'role': 'difficulty', 'description': 'Fraction selected, rounded to the nearest count with ties upward.'},
    {'name': 'matrix_family', 'type': 'integer', 'default': 15, 'minimum': 0, 'maximum': 15, 'role': 'data', 'description': 'Active family index 4b+d, where b indexes BOUNDS and d indexes DENSITIES from zero.'},
    {'name': 'matrix_replicate', 'type': 'integer', 'default': 0, 'minimum': 0, 'maximum': 4, 'role': 'data', 'description': 'Zero-based index of the active matrix among the five draws in its family.'}
]

DATA_FIELDS = {
    'n': 'Integer count of selectable indices, labeled 1 through n.',
    'm': 'Required count of selected indices, from 0 through n inclusive.',
    'linear_coefficients': 'Length-n list in objective units. Position i-1 holds the individual cost of selecting index i.',
    'matrix_q': 'Active n-by-n matrix in objective units. Row i-1, column j-1 holds the ordered-pair cost Q_ij, including the diagonal cost when i equals j.',
    'matrix_family': 'Dimensionless index 4b+d of the active family. In order from zero, b selects bounds (-100,100), (-1,1), (0,1), (0,100) and d selects density 0.1, 0.5, 0.75, 1.',
    'matrix_replicate': 'Dimensionless index from 0 through 4 of the active draw within its family.',
    'matrix_catalog': 'matrix_catalog[f][r][i-1][j-1] is the ordered-pair cost in objective units for indices i and j in replicate r of family f, for all 16 families and five replicates per family.'
}

SOLUTION_FIELDS = {
    'selected': 'Length-n binary vector in index order. Position i-1 equals 1 exactly when index i is selected.'
}


def _draw_matrix(rng, n, lower, upper, density):
    eligible = n * (n - 1)
    count = math.floor(density * eligible + 0.5)
    positions = range(eligible)
    if count < eligible:
        positions = rng.sample(positions, count)

    matrix = [[0.0] * n for _ in range(n)]
    for position in positions:
        row, column = divmod(position, n - 1)
        if column >= row:
            column += 1
        # Equal-width bin midpoints keep occupied coefficients strictly inside the bounds.
        unit = (rng.getrandbits(52) + 0.5) / (1 << 52)
        matrix[row][column] = lower + (upper - lower) * unit
    return matrix


def generate_data(seed: int, profile: dict) -> dict:
    n = int(profile['n'])
    m = math.floor(n * float(profile['selection_fraction']) + 0.5)
    family = int(profile['matrix_family'])
    replicate = int(profile['matrix_replicate'])
    witness = {f'x_{i}': int(i <= m) for i in range(1, n + 1)}

    rng = random.Random(seed)
    catalog = []
    for lower, upper in BOUNDS:
        for density in DENSITIES:
            catalog.append([_draw_matrix(rng, n, lower, upper, density) for _ in range(REPLICATES)])

    return {
        'n': n,
        'm': m,
        'linear_coefficients': [0.0] * n,
        'matrix_q': catalog[family][replicate],
        'matrix_family': family,
        'matrix_replicate': replicate,
        'matrix_catalog': catalog,
        'feasibility_witness': witness
    }


def build_model(data: dict) -> Model:
    n = data['n']
    c = data['linear_coefficients']
    q = data['matrix_q']
    model = Model('cbqp')
    x = [model.addVar(name=f'x_{i}', vtype='B', lb=0, ub=1) for i in range(1, n + 1)]
    model.addCons(quicksum(x) == data['m'], name='cardinality')

    terms = [c[i] * x[i] for i in range(n) if c[i] != 0]
    for i in range(n):
        if q[i][i] != 0:
            terms.append(q[i][i] * x[i] * x[i])
        for j in range(i + 1, n):
            cost = q[i][j] + q[j][i]
            if cost != 0:
                terms.append(cost * x[i] * x[j])
    set_nonlinear_objective(model, quicksum(terms), 'minimize')
    return model


def solution_from_model(data: dict, values: dict) -> dict:
    return {'selected': [round(values[f'x_{i}']) for i in range(1, data['n'] + 1)]}


def model_from_solution(data: dict, solution: dict) -> dict:
    return {f'x_{i}': solution['selected'][i - 1] for i in range(1, data['n'] + 1)}