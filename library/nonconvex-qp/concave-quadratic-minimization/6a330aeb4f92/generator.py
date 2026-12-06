import random
from math import fsum
from pyscipopt import Model, quicksum
from pyscipopt.recipes.nonlinear import set_nonlinear_objective


parameter_schema = [
    {'name': 'n', 'type': 'integer', 'default': 50, 'minimum': 2, 'maximum': 400, 'role': 'size', 'description': 'Number of nonlinear coordinates.'},
    {'name': 'k', 'type': 'integer', 'default': 200, 'minimum': 2, 'maximum': 1600, 'role': 'size', 'description': 'Number of linear coordinates.'},
    {'name': 'slack_fraction', 'type': 'number', 'default': 0.04, 'minimum': 0.0, 'maximum': 0.2, 'role': 'difficulty', 'description': 'Witness slack as a fraction of each shared row activity range over the box.'}
]

DATA_FIELDS = {
    'n': 'Count of nonlinear coordinates x, indexed by j from 1 through n.',
    'k': 'Count of linear coordinates y, indexed by h from 1 through k.',
    'm': 'Count of supplied inequalities, indexed by i from 1 through m, excluding nonnegativity.',
    'constraint_rows': 'Row i at position i-1 stores dimensionless coefficient lists a1 in x order and a2 in y order, and dimensionless upper limit b. Unit cap rows in x then y order precede the shared rows.',
    'curvatures': 'Positive curvature magnitudes in x order, in objective units per squared coordinate unit. The coefficient of x_j squared is minus half its curvature magnitude.',
    'centers': 'Quadratic centers in x order, each in the same units as its coordinate.',
    'linear_costs': 'Linear costs in y order, in objective units per unit of the corresponding coordinate.'
}

SOLUTION_FIELDS = {
    'x': 'Length-n list of nonnegative continuous nonlinear coordinate values in increasing j order.',
    'y': 'Length-k list of nonnegative continuous linear coordinate values in increasing h order.'
}


def _shared_block(rng, order, width, row_index):
    size = len(order)
    coefficients = [0.0] * size
    for offset in range(width):
        index = order[(row_index * width + offset) % size]
        coefficients[index] = rng.choice([-1, 1]) * rng.uniform(0.5, 1.5)
    return coefficients


def generate_data(seed: int, profile: dict) -> dict:
    n = int(profile['n'])
    k = int(profile['k'])
    slack_fraction = float(profile['slack_fraction'])
    rng = random.Random(seed)
    midpoint = [rng.uniform(1.0, 2.0) for _ in range(n + k)]
    caps = [2.0 * value for value in midpoint]
    rows = []
    for t, cap in enumerate(caps):
        a1 = [0.0] * n
        a2 = [0.0] * k
        if t < n:
            a1[t] = 1.0
        else:
            a2[t - n] = 1.0
        rows.append({'a1': a1, 'a2': a2, 'b': cap})

    x_order = list(range(n))
    y_order = list(range(k))
    rng.shuffle(x_order)
    rng.shuffle(y_order)
    q = 2 * max(n, (k + 3) // 4)
    for s in range(q):
        a1 = _shared_block(rng, x_order, min(4, n), s)
        a2 = _shared_block(rng, y_order, min(6, k), s)
        coefficients = a1 + a2
        activity = fsum(a * w for a, w in zip(coefficients, midpoint) if a)
        span = fsum(abs(a) * u for a, u in zip(coefficients, caps) if a)
        rows.append({'a1': a1, 'a2': a2, 'b': activity + slack_fraction * span})

    data = {
        'n': n, 'k': k, 'm': len(rows), 'constraint_rows': rows,
        'curvatures': [rng.uniform(1.0, 2.0) for _ in range(n)],
        'centers': [rng.uniform(0.4 * u, 0.6 * u) for u in caps[:n]],
        'linear_costs': [rng.uniform(-0.5, 0.5) for _ in range(k)]
    }
    data['feasibility_witness'] = model_from_solution(data, {'x': midpoint[:n], 'y': midpoint[n:]})
    return data


def build_model(data: dict) -> Model:
    model = Model('PhillipsRosen')
    n, k = data['n'], data['k']
    rows = data['constraint_rows']
    x = [model.addVar(name=f'x_{j+1}', vtype='C', lb=0.0, ub=rows[j]['b']) for j in range(n)]
    y = [model.addVar(name=f'y_{h+1}', vtype='C', lb=0.0, ub=rows[n+h]['b']) for h in range(k)]
    for i, row in enumerate(rows, 1):
        terms = [a * var for a, var in zip(row['a1'], x) if a]
        terms.extend(a * var for a, var in zip(row['a2'], y) if a)
        if terms:
            model.addCons(quicksum(terms) <= row['b'], name=f'polytope_{i}')

    quadratic = quicksum(-0.5 * lam * (var - center) ** 2
                         for var, lam, center in zip(x, data['curvatures'], data['centers']))
    linear = quicksum(cost * var for cost, var in zip(data['linear_costs'], y))
    set_nonlinear_objective(model, quadratic + linear, 'minimize')
    return model


def solution_from_model(data: dict, values: dict) -> dict:
    return {
        'x': [float(values[f'x_{j+1}']) for j in range(data['n'])],
        'y': [float(values[f'y_{h+1}']) for h in range(data['k'])]
    }


def model_from_solution(data: dict, solution: dict) -> dict:
    values = {f'x_{j+1}': float(solution['x'][j]) for j in range(data['n'])}
    values.update({f'y_{h+1}': float(solution['y'][h]) for h in range(data['k'])})
    return values
