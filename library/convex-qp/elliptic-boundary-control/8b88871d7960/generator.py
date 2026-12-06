from pyscipopt import Model, quicksum
from pyscipopt.recipes.nonlinear import set_nonlinear_objective


parameter_schema = [
    {'name': 'n', 'type': 'integer', 'default': 247, 'minimum': 15, 'maximum': 1999, 'role': 'size', 'description': 'Number of interior grid nodes along each axis.'}
]

DATA_FIELDS = {
    'n': 'Number of interior grid nodes along each axis, in nodes.',
    'h': 'Grid spacing along either axis, in unit-square coordinates.',
    'grid_nodes': 'Two inclusive integer index intervals, horizontal then vertical. Their Cartesian product contains every node (i,j) at coordinates (i*h,j*h).',
    'central_nodes': 'Two inclusive integer index intervals, horizontal then vertical. Their Cartesian product contains every grid node in the closed central square [1/4,3/4] by [1/4,3/4].',
    'z': 'z[i-1][j-1] is the target in state units at interior node (i,j), with horizontal index first.',
    'g': 'Uniform interior source in state units per squared coordinate unit.',
    't': 'Reference state on both Robin edges, in state units.',
    'a': 'Scalar weight on the boundary integral of squared control relative to the area integral of squared tracking error, in unit-square coordinate units.',
    'lower_bounds': 'lower_bounds[i][j] is the minimum state in state units at node (i,j), horizontal index first, including controls and corners.',
    'upper_bounds': 'upper_bounds[i][j] is the maximum state in state units at node (i,j), horizontal index first, including controls and corners.'
}

SOLUTION_FIELDS = {
    'state': 'state[i][j] is the state in model state units at node (i,j), horizontal index first, including all four fixed corners.',
    'control': 'control[i-1] is the top-edge control in state units at horizontal index i, equal to state[i][n+1] for i from 1 through n.'
}


def generate_data(seed: int, profile: dict) -> dict:
    n = int(profile['n'])
    m = n + 1
    width = m + 1
    first = (m + 3) // 4
    last = (3 * m) // 4
    lower = [[0.0] * width for _ in range(width)]
    upper = [[10.0] * width for _ in range(width)]
    for i in range(first, last + 1):
        upper[i][first:last + 1] = [3.15] * (last - first + 1)
    for i in (0, m):
        upper[i][0] = 0.0
        lower[i][m] = 10.0
    return {
        'n': n, 'h': 1.0 / m,
        'grid_nodes': [[0, m], [0, m]],
        'central_nodes': [[first, last], [first, last]],
        'z': [[1.0] * n for _ in range(n)],
        'g': 0.0, 't': 5.0, 'a': 0.0,
        'lower_bounds': lower, 'upper_bounds': upper
    }


def _noncorner_nodes(m):
    for i in range(m + 1):
        vertical = range(1, m) if i in (0, m) else range(m + 1)
        for j in vertical:
            yield i, j


def build_model(data: dict) -> Model:
    model = Model('bdry2')
    m = data['n'] + 1
    interior = range(1, m)
    h = data['h']
    lower = data['lower_bounds']
    upper = data['upper_bounds']
    x = [row.copy() for row in lower]
    for i, j in _noncorner_nodes(m):
        x[i][j] = model.addVar(name=f'x_{i}_{j}', vtype='C', lb=lower[i][j], ub=upper[i][j])

    source = data['g'] * h * h
    for i in interior:
        for j in interior:
            neighbors = x[i-1][j] + x[i+1][j] + x[i][j-1] + x[i][j+1]
            model.addCons(4 * x[i][j] - neighbors == source, name=f'laplace_{i}_{j}')
    robin_rhs = -h * data['t']
    for k in interior:
        model.addCons(x[k][0] == x[k][1], name=f'bottom_{k}')
        model.addCons((1 - h) * x[0][k] - x[1][k] == robin_rhs, name=f'left_{k}')
        model.addCons((1 - h) * x[m][k] - x[m-1][k] == robin_rhs, name=f'right_{k}')

    (imin, imax), (jmin, jmax) = data['central_nodes']
    z = data['z']
    tracking = quicksum(
        (x[i][j] - z[i-1][j-1]) ** 2
        for i in range(imin, imax + 1) for j in range(jmin, jmax + 1)
    )
    objective = (0.5 * h * h) * tracking
    if data['a'] != 0:
        objective = objective + (0.5 * h * data['a']) * quicksum(x[i][m] ** 2 for i in interior)
    set_nonlinear_objective(model, objective, 'minimize')
    return model


def solution_from_model(data: dict, values: dict) -> dict:
    m = data['n'] + 1
    state = [row.copy() for row in data['lower_bounds']]
    for i, j in _noncorner_nodes(m):
        state[i][j] = float(values[f'x_{i}_{j}'])
    return {'state': state, 'control': [state[i][m] for i in range(1, m)]}


def model_from_solution(data: dict, solution: dict) -> dict:
    m = data['n'] + 1
    state = solution['state']
    return {f'x_{i}_{j}': state[i][j] for i, j in _noncorner_nodes(m)}
