from pyscipopt import Model, quicksum
from pyscipopt.recipes.nonlinear import set_nonlinear_objective


parameter_schema = [
    {'name': 'n', 'type': 'integer', 'default': 10000, 'minimum': 10, 'maximum': 80000, 'role': 'size', 'description': 'Number of variables and objective groups. The equality count is three times the integer quotient of n by four.'}
]

DATA_FIELDS = {
    'n': 'Count of continuous decisions and also of objective groups, each numbered from 1 through n.',
    'm': 'Count of modular equality rows, numbered from 1 through m.',
    'objective_indices': 'One-based variable identifiers in each three-term objective form, ordered by group and then term position, including repeated occurrences.',
    'objective_coefficients': 'Three shared dimensionless coefficients in objective term order.',
    'objective_weights': 'Positive dimensionless square weights in objective group order, before the common factor of one half.',
    'constraint_indices': 'One-based variable identifiers in each three-term equality, ordered by row and then term position, including repeated occurrences.',
    'constraint_coefficients': 'Three shared dimensionless coefficients in equality term order.',
    'constraint_rhs': 'Dimensionless right-hand sides in equality row order.',
    'lower_bounds': 'Dimensionless decision lower bounds in variable order.',
    'upper_bounds': 'Dimensionless decision upper bounds in variable order.'
}

SOLUTION_FIELDS = {
    'x': 'Length-n list of dimensionless real decisions in variable order. Position j-1 holds the value of x_j.'
}


def _group_scale(weight):
    # The weight is a positive integer stored as a float. Choose s with s*s <= weight < 4*s*s.
    return 1 << ((int(weight).bit_length() - 1) // 2)


def _terms(vector, indices, coefficients):
    return [c * vector[j - 1] for j, c in zip(indices, coefficients)]


def model_from_solution(data: dict, solution: dict) -> dict:
    x = solution['x']
    values = {f'x_{j}': float(value) for j, value in enumerate(x, start=1)}
    for i, indices in enumerate(data['objective_indices'], start=1):
        scale = _group_scale(data['objective_weights'][i - 1])
        values[f'g_{i}'] = scale * sum(_terms(x, indices, data['objective_coefficients']))
    return values


def generate_data(seed: int, profile: dict) -> dict:
    n = int(profile['n'])
    m = 3 * (n // 4)
    groups = range(1, n + 1)
    rows = range(1, m + 1)
    data = {
        'n': n,
        'm': m,
        'objective_indices': [[i, 1 + (2 * i - 1) % n, 1 + (3 * i - 1) % n] for i in groups],
        'objective_coefficients': [1.0, 1.0, 1.0],
        'objective_weights': [float(i) for i in groups],
        'constraint_indices': [[i, 1 + (4 * i - 1) % n, 1 + (5 * i - 1) % n] for i in rows],
        'constraint_coefficients': [1.0, 2.0, 3.0],
        'constraint_rhs': [6.0] * m,
        'lower_bounds': [0.1] * n,
        'upper_bounds': [10.0] * n
    }
    # Every entry of x is within bounds, and every balance has activity 1 + 2 + 3.
    data['feasibility_witness'] = model_from_solution(data, {'x': [1.0] * n})
    return data


def build_model(data: dict) -> Model:
    model = Model('CVXQP3')
    lower = data['lower_bounds']
    upper = data['upper_bounds']
    x = [
        model.addVar(name=f'x_{j}', vtype='C', lb=lower[j - 1], ub=upper[j - 1])
        for j in range(1, data['n'] + 1)
    ]
    for i, indices in enumerate(data['constraint_indices'], start=1):
        activity = quicksum(_terms(x, indices, data['constraint_coefficients']))
        model.addCons(activity == data['constraint_rhs'][i - 1], name=f'balance_{i}')

    squares = []
    coefficients = data['objective_coefficients']
    for i, indices in enumerate(data['objective_indices'], start=1):
        weight = data['objective_weights'][i - 1]
        scale = _group_scale(weight)
        # All three coefficients are positive, so the box endpoints bound the form.
        group = model.addVar(
            name=f'g_{i}', vtype='C',
            lb=scale * sum(_terms(lower, indices, coefficients)),
            ub=scale * sum(_terms(upper, indices, coefficients))
        )
        form = quicksum(_terms(x, indices, coefficients))
        model.addCons(group == scale * form, name=f'groupdef_{i}')
        squares.append((0.5 * weight / (scale * scale)) * (group ** 2))

    set_nonlinear_objective(model, quicksum(squares), 'minimize')
    return model


def solution_from_model(data: dict, values: dict) -> dict:
    return {'x': [float(values[f'x_{j}']) for j in range(1, data['n'] + 1)]}
