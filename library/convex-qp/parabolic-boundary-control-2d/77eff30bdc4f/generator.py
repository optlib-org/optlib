from pyscipopt import Model, quicksum
from pyscipopt.recipes.nonlinear import set_nonlinear_objective


parameter_schema = [
    {'name': 'n', 'type': 'integer', 'default': 48, 'minimum': 2, 'maximum': 128, 'role': 'size', 'description': 'Equal spatial intervals along each axis.'},
    {'name': 'm', 'type': 'integer', 'default': 0, 'minimum': 0, 'maximum': 128, 'role': 'size', 'description': 'Time intervals. An omitted value or zero selects the spatial interval count.'},
]

DATA_FIELDS = {
    'n': 'Number of equal spatial intervals along each axis of the unit square.',
    'm': 'Number of equal time intervals between the initial and terminal states.',
    't': 'Terminal time in model time units, measured from time zero.',
    'dx': 'First-axis node spacing in model length units.',
    'dy': 'Second-axis node spacing in model length units.',
    'dt': 'Time between consecutive state levels in model time units.',
    'yt': 'yt[i][j] is the terminal target in state units at (i*dx, j*dy), with both indices from 0 through n.',
    'a': 'Scalar weight of integrated squared control relative to integrated squared terminal state error.',
    'ic': 'ic[i][j] is the initial state in state units at (i*dx, j*dy), with both indices from 0 through n.',
    'control_lower_bound': 'Uniform lower bound on top-edge control in model control units.',
    'ua': 'Uniform upper bound on top-edge control in model control units.',
    'state_lower_bound': 'Uniform lower bound on state at every time and node in model state units.',
    'sa': 'Uniform upper bound on state at every time and node in model state units.',
}

SOLUTION_FIELDS = {
    'state': 'state[k][i][j] is the state in model state units at time k*dt and position (i*dx, j*dy), for k=0..m and i,j=0..n.',
    'boundary_control': 'boundary_control[k-1][i-1] is the control in model control units at time k*dt and position (i*dx, 1), for k=1..m and i=1..n-1.',
}


def generate_data(seed: int, profile: dict) -> dict:
    n = int(profile['n'])
    m = int(profile['m']) if 'm' in profile else n
    if m == 0:
        m = n
    nodes = range(n + 1)
    dx = 1.0 / n
    dy = dx
    t = 1.0
    witness = {f'y_{k}_{i}_{j}': 0.0 for k in range(m + 1) for i in nodes for j in nodes}
    witness.update({f'u_{k}_{i}': 0.0 for k in range(1, m + 1) for i in range(1, n)})
    return {
        'n': n, 'm': m, 't': t, 'dx': dx, 'dy': dy, 'dt': t / m,
        'yt': [[0.5 * (i * dx) * (j * dy) + 0.25 for j in nodes] for i in nodes],
        'a': 0.001, 'ic': [[0.0 for j in nodes] for i in nodes],
        'control_lower_bound': 0.0, 'ua': 2.0, 'state_lower_bound': 0.0, 'sa': 0.8,
        'feasibility_witness': witness,
    }


def _stencil(level, i, j):
    return (level[i-1][j] + level[i+1][j] + level[i][j-1] + level[i][j+1]
            - 4 * level[i][j])


def _robin(boundary, first_inward, second_inward, spacing):
    return boundary + (3 * boundary - 4 * first_inward + second_inward) / (2 * spacing)


def build_model(data: dict) -> Model:
    model = Model('TWOD')
    n, m = data['n'], data['m']
    dx, dy, dt = data['dx'], data['dy'], data['dt']
    nodes, inner = range(n + 1), range(1, n)
    steps = range(1, m + 1)
    y = [[[model.addVar(name=f'y_{k}_{i}_{j}', vtype='C', lb=data['state_lower_bound'], ub=data['sa'])
           for j in nodes] for i in nodes] for k in range(m + 1)]
    u = [[model.addVar(name=f'u_{k}_{i}', vtype='C', lb=data['control_lower_bound'], ub=data['ua'])
          for i in inner] for k in steps]

    for i in nodes:
        for j in nodes:
            model.addCons(y[0][i][j] == data['ic'][i][j], name=f'initial_{i}_{j}')

    heat_factor = dt / (2 * dx * dx)
    for k in range(m):
        current, following = y[k], y[k+1]
        for i in inner:
            for j in inner:
                increment = following[i][j] - current[i][j]
                model.addCons(increment == heat_factor * (_stencil(current, i, j) + _stencil(following, i, j)),
                              name=f'heat_{k}_{i}_{j}')

    for k in steps:
        level = y[k]
        for i in inner:
            row = level[i]
            model.addCons(_robin(row[n], row[n-1], row[n-2], dy) == u[k-1][i-1], name=f'top_{k}_{i}')
            model.addCons(_robin(row[0], row[1], row[2], dy) == 0, name=f'bottom_{k}_{i}')
        for j in inner:
            model.addCons(_robin(level[0][j], level[1][j], level[2][j], dx) == 0, name=f'left_{k}_{j}')
            model.addCons(_robin(level[n][j], level[n-1][j], level[n-2][j], dx) == 0, name=f'right_{k}_{j}')

    weights = [0.5 if i in (0, n) else 1.0 for i in nodes]
    tracking = quicksum(weights[i] * weights[j] * (y[m][i][j] - data['yt'][i][j]) ** 2
                        for i in nodes for j in nodes)
    energy = quicksum((0.5 if k == m else 1.0) * u[k-1][i-1] ** 2 for k in steps for i in inner)
    objective = (dx * dy / 2) * tracking + (data['a'] * dt * dx / 2) * energy
    set_nonlinear_objective(model, objective, 'minimize')
    return model


def solution_from_model(data: dict, values: dict) -> dict:
    n, m = data['n'], data['m']
    nodes = range(n + 1)
    return {
        'state': [[[float(values[f'y_{k}_{i}_{j}']) for j in nodes] for i in nodes] for k in range(m + 1)],
        'boundary_control': [[float(values[f'u_{k}_{i}']) for i in range(1, n)] for k in range(1, m + 1)],
    }


def model_from_solution(data: dict, solution: dict) -> dict:
    n, m = data['n'], data['m']
    nodes = range(n + 1)
    state, control = solution['state'], solution['boundary_control']
    values = {f'y_{k}_{i}_{j}': float(state[k][i][j]) for k in range(m + 1) for i in nodes for j in nodes}
    values.update({f'u_{k}_{i}': float(control[k-1][i-1]) for k in range(1, m + 1) for i in range(1, n)})
    return values
