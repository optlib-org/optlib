import math
import random
from pyscipopt import Model, quicksum
from pyscipopt.recipes.nonlinear import set_nonlinear_objective


parameter_schema = {
    'm': {'type': 'integer', 'minimum': 2, 'maximum': 640, 'default': 80},
    'n': {'type': 'integer', 'minimum': 2, 'maximum': 6400, 'default': 800},
}

DATA_FIELDS = {
    'm': 'Number of input inequality rows, excluding coordinate lower bounds.',
    'n': 'Number of continuous decision coordinates.',
    'asi': 'asi[s][i] is the dimensionless coefficient of coordinate i in inequality row s, in row-then-coordinate order.',
    'b_s': 'b_s[s] is the dimensionless upper bound of inequality row s, in row order.',
    'mu': 'mu[s] is half the dimensionless slack of row s at the all-ones point, in row order.',
    'c_j': 'c_j[j][i] is the dimensionless coefficient of coordinate i in affine factor j, in factor-then-coordinate order.',
    'd_j': 'd_j[j] is the dimensionless offset of affine factor j, in factor order.',
    'polytope': 'The feasible set has matrix and upper_bounds naming its input arrays, a dimensionless common lower_bound, and positive_row giving the one-based label of a strictly positive row.',
    'affine_factors': 'Two records in factor order, each with a one-based label and JSON pointers to its dimensionless coefficient vector and offset.',
}

SOLUTION_FIELDS = {
    'x': 'x[i] is the dimensionless nonnegative value of decision coordinate i, in coordinate order.',
}


def _midpoint(rng, half=None):
    if half is None:
        index = rng.getrandbits(24)
    else:
        index = half * 8388608 + rng.getrandbits(23)
    return (index + 0.5) / 16777216


def generate_data(seed: int, profile: dict) -> dict:
    m = int(profile['m'])
    n = int(profile['n'])
    rng = random.Random(seed)
    planted = {'x': [1.0] * n}
    positive_row = rng.randrange(m)
    asi = []
    for s in range(m):
        row = []
        for i in range(n):
            magnitude = _midpoint(rng)
            positive = s == positive_row or rng.randrange(2 * (m - 1)) < m - 2
            row.append(magnitude if positive else -magnitude)
        asi.append(row)
    mu = [_midpoint(rng) for s in range(m)]
    b_s = [math.fsum(row) + 2 * mu[s] for s, row in enumerate(asi)]

    first_half = rng.getrandbits(1)
    c_j = []
    for j in range(2):
        half = (first_half + j) % 2
        coeff = [_midpoint(rng, half), _midpoint(rng, 1 - half)]
        coeff.extend(_midpoint(rng) for i in range(2, n))
        c_j.append(coeff)
    d_j = [_midpoint(rng) for j in range(2)]
    data = {
        'm': m, 'n': n, 'asi': asi, 'b_s': b_s, 'mu': mu, 'c_j': c_j, 'd_j': d_j,
        'polytope': {'matrix': 'asi', 'upper_bounds': 'b_s', 'lower_bound': 0.0, 'positive_row': positive_row + 1},
        'affine_factors': [
            {'label': j + 1, 'coefficients': f'/c_j/{j}', 'offset': f'/d_j/{j}'} for j in range(2)
        ],
    }
    data['feasibility_witness'] = model_from_solution(data, planted)
    return data


def solution_from_model(data: dict, values: dict) -> dict:
    return {'x': [float(values[f'x_{i + 1}']) for i in range(data['n'])]}


def model_from_solution(data: dict, solution: dict) -> dict:
    x = solution['x']
    values = {f'x_{i + 1}': float(v) for i, v in enumerate(x)}
    for j, coeff in enumerate(data['c_j']):
        values[f'y_{j + 1}'] = data['d_j'][j] + math.fsum(a * v for a, v in zip(coeff, x))
    return values


def _up(value):
    return math.nextafter(value, math.inf)


def build_model(data: dict) -> Model:
    model = Model('P3')
    polytope = data['polytope']
    matrix = data[polytope['matrix']]
    bounds = data[polytope['upper_bounds']]
    r = polytope['positive_row'] - 1
    positive = matrix[r]
    budget = bounds[r]
    x = [
        model.addVar(name=f'x_{i + 1}', vtype='C', lb=polytope['lower_bound'], ub=_up(budget / a))
        for i, a in enumerate(positive)
    ]
    for s, row in enumerate(matrix):
        lhs = quicksum(a * v for a, v in zip(row, x))
        model.addCons(lhs <= bounds[s], name=f'capacity_{s + 1}')

    y = []
    for j, coeff in enumerate(data['c_j']):
        offset = data['d_j'][j]
        ratio = _up(max(c / a for c, a in zip(coeff, positive)))
        upper = _up(offset + _up(budget * ratio))
        factor = model.addVar(name=f'y_{j + 1}', vtype='C', lb=offset, ub=upper)
        model.addCons(factor == offset + quicksum(c * v for c, v in zip(coeff, x)), name=f'link_{j + 1}')
        y.append(factor)
    set_nonlinear_objective(model, y[0] * y[1], 'minimize')
    return model
