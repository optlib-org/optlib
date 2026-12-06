from pyscipopt import Model, quicksum
from pyscipopt.recipes.nonlinear import set_nonlinear_objective


parameter_schema = [
    {'name': 'num_knots', 'type': 'integer', 'default': 80000, 'minimum': 3,
     'maximum': 80000, 'role': 'size', 'description': 'Number of knots in the mesh.'}
]

DATA_FIELDS = {
    'num_knots': 'Dimensionless integer count K of ordered knots.',
    'growth_factor': 'Dimensionless ratio r of each coordinate interval width to the preceding width.',
    'a': 'The K+1 interval endpoints in knot-coordinate units, with A[j] at offset j-1 for j from 1 through K+1.',
    'difl': 'Minimum spacing in knot-coordinate units from knot i to knot i+1, at offset i-1 for i from 1 through K-1.',
    'difu': 'Maximum spacing in knot-coordinate units from knot i to knot i+1, at offset i-1 for i from 1 through K-1.'
}

SOLUTION_FIELDS = {
    'knot_positions': 'Coordinates of knots 1 through K in knot-coordinate units, with knot i at offset i-1.',
    'knot_spacings': 'Spacings in knot-coordinate units, with the gap from knot i to knot i+1 at offset i-1.'
}


def generate_data(seed: int, profile: dict) -> dict:
    k = int(profile['num_knots'])
    r = 1.01 if k < 1000 else 1.0001
    a = [2.0]
    beta = r
    for _ in range(k):
        a.append(1.0 + beta)
        beta = beta * r

    difl = []
    difu = []
    witness = {f'x_{i+1}': a[i] for i in range(k)}
    for i in range(k - 1):
        span = a[i + 2] - a[i]
        difl.append(0.4 * span)
        difu.append(0.6 * span)
        witness[f's_{i+1}'] = a[i + 1] - a[i]

    return {'num_knots': k, 'growth_factor': r, 'a': a, 'difl': difl,
            'difu': difu, 'feasibility_witness': witness}


def build_model(data: dict) -> Model:
    model = Model('GOULDQP2')
    k = data['num_knots']
    a = data['a']
    x = [model.addVar(name=f'x_{i+1}', vtype='C', lb=a[i], ub=a[i + 1])
         for i in range(k)]
    s = [model.addVar(name=f's_{i+1}', vtype='C', lb=data['difl'][i], ub=data['difu'][i])
         for i in range(k - 1)]
    for i in range(k - 1):
        model.addCons(s[i] - x[i + 1] + x[i] == 0, name=f'link_{i+1}')
    objective = 0.5 * quicksum((s[i + 1] - s[i]) ** 2 for i in range(k - 2))
    set_nonlinear_objective(model, objective, 'minimize')
    return model


def solution_from_model(data: dict, values: dict) -> dict:
    k = data['num_knots']
    return {
        'knot_positions': [float(values[f'x_{i}']) for i in range(1, k + 1)],
        'knot_spacings': [float(values[f's_{i}']) for i in range(1, k)]
    }


def model_from_solution(data: dict, solution: dict) -> dict:
    k = data['num_knots']
    positions = solution['knot_positions']
    spacings = solution['knot_spacings']
    values = {f'x_{i+1}': float(positions[i]) for i in range(k)}
    values.update({f's_{i+1}': float(spacings[i]) for i in range(k - 1)})
    return values
