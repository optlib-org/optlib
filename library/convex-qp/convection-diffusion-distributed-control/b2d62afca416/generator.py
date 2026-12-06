import math
from pyscipopt import Model, quicksum
from pyscipopt.recipes.nonlinear import set_nonlinear_objective


parameter_schema = [
    {'name': 'nodes_per_axis', 'type': 'integer', 'default': 32, 'minimum': 4, 'maximum': 256, 'role': 'size', 'description': 'Grid nodes per axis, including both endpoints.'},
    {'name': 'epsilon', 'type': 'number', 'default': 0.01, 'minimum': 0.001, 'maximum': 0.1, 'role': 'difficulty', 'description': 'Constant diffusion coefficient.'},
    {'name': 'theta_degrees', 'type': 'number', 'default': 45, 'minimum': 0, 'maximum': 360, 'role': 'data', 'description': 'Convection angle in degrees counterclockwise from the positive first axis.'}
]

DATA_FIELDS = {
    'nodes_per_axis': 'Number N of grid nodes along each axis of the unit square, including both endpoints.',
    'epsilon': 'Positive constant diffusion coefficient over the unit square, in unspecified benchmark units.',
    'convection_direction': 'Constant convection vector [c1, c2] in first-axis, second-axis order, in unspecified benchmark units.',
    'right_hand_side': 'Entry [i-1][j-1] is the prescribed forcing before control at (i/(N-1), j/(N-1)), in unspecified benchmark units, for 1 <= i,j <= N-2.',
    'desired_state': 'Entry [i-1][j-1] is the tracking target in state units at (i/(N-1), j/(N-1)), for 1 <= i,j <= N-2.'
}

SOLUTION_FIELDS = {
    'state': 'Full N by N state grid in state units. Entry [i][j] is y at (i/(N-1), j/(N-1)), with zero values along all four edges.',
    'control': 'Interior (N-2) by (N-2) control grid in forcing units. Entry [i-1][j-1] is u at (i/(N-1), j/(N-1)).'
}


def _layer(z, eps, base, denominator):
    exponential = math.exp((z - 1.0) / eps)
    slope_term = exponential / (eps * denominator)
    return [z - (exponential - base) / denominator, 1.0 - slope_term, -slope_term / eps]


def _product_operator(a, b, eps, c):
    # Each argument contains the value, first derivative and second derivative.
    return (-eps * (a[2] * b[0] + a[0] * b[2])
            + c[0] * a[1] * b[0] + c[1] * a[0] * b[1])


def generate_data(seed: int, profile: dict) -> dict:
    n = int(profile['nodes_per_axis'])
    eps = float(profile['epsilon'])
    angle = math.radians(float(profile['theta_degrees']))
    c = [math.cos(angle), math.sin(angle)]
    base = math.exp(-1.0 / eps)
    denominator = -math.expm1(-1.0 / eps)
    interior = range(1, n - 1)
    layer = [_layer(i / (n - 1), eps, base, denominator) for i in interior]
    forcing = []
    target = []
    witness = {}
    for i in interior:
        a = layer[i - 1]
        reflected_a = layer[n - 2 - i]
        f_row = []
        d_row = []
        for j in interior:
            b = layer[j - 1]
            reflected_b = layer[n - 2 - j]
            f_row.append(_product_operator(a, b, eps, c) - reflected_a[0] * reflected_b[0])
            # Reflection reverses the gradient, canceling the adjoint convection sign.
            d_row.append(_product_operator(reflected_a, reflected_b, eps, c) + a[0] * b[0])
            witness[f'y_{i}_{j}'] = 0.0
            witness[f'u_{i}_{j}'] = -f_row[j - 1]
        forcing.append(f_row)
        target.append(d_row)
    return {'nodes_per_axis': n, 'epsilon': eps, 'convection_direction': c,
            'right_hand_side': forcing, 'desired_state': target, 'feasibility_witness': witness}


def build_model(data: dict) -> Model:
    n = data['nodes_per_axis']
    interior = range(1, n - 1)
    h = 1.0 / (n - 1)
    diffusion = data['epsilon'] / (h * h)
    c = data['convection_direction']
    lower = [diffusion + max(v, 0.0) / h for v in c]
    upper = [diffusion - min(v, 0.0) / h for v in c]
    model = Model('convdist1')
    y = [[0.0] * n for _ in range(n)]
    for i in interior:
        for j in interior:
            y[i][j] = model.addVar(name=f'y_{i}_{j}', vtype='C', lb=None, ub=None)
    u = [[model.addVar(name=f'u_{i}_{j}', vtype='C', lb=None, ub=None)
          for j in interior] for i in interior]
    for i in interior:
        for j in interior:
            center = y[i][j]
            operator = (lower[0] * (center - y[i-1][j]) + upper[0] * (center - y[i+1][j])
                        + lower[1] * (center - y[i][j-1]) + upper[1] * (center - y[i][j+1]))
            model.addCons(operator == data['right_hand_side'][i-1][j-1] + u[i-1][j-1],
                          name=f'balance_{i}_{j}')
    target = data['desired_state']
    objective = (h * h / 2.0) * quicksum(
        (y[i][j] - target[i-1][j-1]) ** 2 + u[i-1][j-1] ** 2
        for i in interior for j in interior)
    set_nonlinear_objective(model, objective, 'minimize')
    return model


def solution_from_model(data: dict, values: dict) -> dict:
    n = data['nodes_per_axis']
    interior = range(1, n - 1)
    state = [[0.0] * n for _ in range(n)]
    for i in interior:
        for j in interior:
            state[i][j] = float(values[f'y_{i}_{j}'])
    control = [[float(values[f'u_{i}_{j}']) for j in interior] for i in interior]
    return {'state': state, 'control': control}


def model_from_solution(data: dict, solution: dict) -> dict:
    n = data['nodes_per_axis']
    state = solution['state']
    control = solution['control']
    if any(state[0][k] != 0 or state[n-1][k] != 0 or state[k][0] != 0 or state[k][n-1] != 0
           for k in range(n)):
        raise ValueError('The state must be zero on every boundary node.')
    values = {}
    for i in range(1, n - 1):
        for j in range(1, n - 1):
            values[f'y_{i}_{j}'] = float(state[i][j])
            values[f'u_{i}_{j}'] = float(control[i-1][j-1])
    return values
