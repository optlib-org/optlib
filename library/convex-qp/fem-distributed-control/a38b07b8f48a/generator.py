import math
import numpy as np
from pyscipopt import Model, quicksum
from pyscipopt.recipes.nonlinear import set_nonlinear_objective


parameter_schema = [{'name': 'cell_budget', 'type': 'integer', 'default': 16384, 'minimum': 4, 'maximum': 262144, 'role': 'size', 'description': 'Maximum number of square cells. Use the finest uniform power-of-two mesh that fits.'}]

DATA_FIELDS = {
    'cells_per_axis': 'Number N of equal mesh intervals along each axis of the unit square.',
    'node_coordinates': 'node_coordinates[i][j][axis] gives the position of node [i,j] in unit-square lengths, with axes ordered x, y.',
    'elements': 'elements[i][j][corner] is a node index pair [a,b] of cell [i,j], in lower-left, upper-left, lower-right, upper-right order.',
    'beta': 'Scalar weight of the squared L2 forcing norm, with unspecified physical units.',
    'target_state': 'target_state[i][j] is the desired nodal state in state units and prescribes the state on the boundary.',
    'control_lower_bounds': 'control_lower_bounds[i][j] is the inclusive lower forcing limit at node [i,j], in forcing units.',
    'control_upper_bounds': 'control_upper_bounds[i][j] is the inclusive upper forcing limit at node [i,j], in forcing units.'
}

SOLUTION_FIELDS = {
    'state': 'state[i][j] is the physical state at node [i,j], in state units, with continuous bilinear interpolation on each cell.',
    'control': 'control[i][j] is the forcing at node [i,j], in forcing units, with continuous bilinear interpolation on each cell.'
}


def _boundary(i, j, n):
    return i == 0 or j == 0 or i == n or j == n


def _stencil(n):
    # Each interior node receives contributions from four bilinear elements.
    scale = 1.0 / (36 * n * n)
    for di in range(-1, 2):
        for dj in range(-1, 2):
            stiffness = (8 if di == 0 and dj == 0 else -1) / 3
            mass = scale * (4 if di == 0 else 1) * (4 if dj == 0 else 1)
            yield di, dj, stiffness, mass


def _sine_rows(a):
    # The odd extension gives the orthonormal type-I discrete sine transform.
    n = a.shape[1] + 1
    odd = np.zeros((a.shape[0], 2 * n))
    odd[:, 1:n] = a
    odd[:, n + 1:] = -a[:, ::-1]
    return -np.fft.rfft(odd, axis=1)[:, 1:n].imag / math.sqrt(2 * n)


def _sine_grid(a):
    return _sine_rows(_sine_rows(a).T).T


def _witness(n, target, lower):
    forcing = np.asarray(lower, dtype=float)
    state = np.array(target, dtype=float, copy=True)
    state[1:-1, 1:-1] = 0.0
    # The boundary entries retain the stored targets throughout the solve.
    # The interior stiffness block is positive definite and diagonal in the sine basis.
    rhs = np.zeros((n - 1, n - 1))
    for di, dj, stiffness, mass in _stencil(n):
        rows = slice(1 + di, n + di)
        cols = slice(1 + dj, n + dj)
        rhs += mass * forcing[rows, cols] - stiffness * state[rows, cols]
    cosines = np.cos((math.pi / n) * np.arange(1, n))
    cx = cosines[:, None]
    cy = cosines[None, :]
    eigenvalues = (8 - 2 * cx - 2 * cy - 4 * cx * cy) / 3
    state[1:-1, 1:-1] = _sine_grid(_sine_grid(rhs) / eigenvalues)
    return {f'{prefix}_{i}_{j}': float(field[i, j])
            for prefix, field in [('u', state), ('f', forcing)]
            for i in range(n + 1) for j in range(n + 1)}


def generate_data(seed: int, profile: dict) -> dict:
    budget = int(profile['cell_budget'])
    n = 2
    while (2 * n) ** 2 <= budget:
        n *= 2
    nodes = range(n + 1)
    coordinates = [[[i / n, j / n] for j in nodes] for i in nodes]
    elements = [[[[i, j], [i, j + 1], [i + 1, j], [i + 1, j + 1]]
                 for j in range(n)] for i in range(n)]
    target = [[math.exp(-64 * ((x - 0.5) ** 2 + (y - 0.5) ** 2))
               for x, y in row] for row in coordinates]
    lower = [[0.0 for j in nodes] for i in nodes]
    upper = [[0.0 for j in nodes] for i in nodes]
    for i in range(1, n):
        for j in range(1, n):
            x, y = coordinates[i][j]
            lower[i][j] = 0.1 * (2 - x) * math.exp(-x * x - y * y)
            upper[i][j] = 0.6 if j <= n // 2 else 0.9
    return {'cells_per_axis': n, 'node_coordinates': coordinates, 'elements': elements,
            'beta': 0.005, 'target_state': target, 'control_lower_bounds': lower,
            'control_upper_bounds': upper, 'feasibility_witness': _witness(n, target, lower)}


def _axis_mass(a):
    # The unscaled one-dimensional mass matrix has off-diagonal entries 1.
    result = 4.0 * a
    result[0] = 2.0 * a[0]
    result[-1] = 2.0 * a[-1]
    result[1:] += a[:-1]
    result[:-1] += a[1:]
    return result


def _objective_terms(data, u, f):
    n = data['cells_per_axis']
    beta = data['beta']
    scale = 1.0 / (36 * n * n)
    target = np.asarray(data['target_state'], dtype=float)
    load = scale * _axis_mass(_axis_mass(target).T).T
    yield 0.5 * float(np.sum(target * load))
    for i in range(n + 1):
        dx = 2 if i == 0 or i == n else 4
        for j in range(n + 1):
            dy = 2 if j == 0 or j == n else 4
            yield -float(load[i, j]) * u[i][j]
            # Visit each unordered mass-matrix pair once, including boundary pairs.
            pairs = ((i, j, 0.5 * dx * dy), (i, j + 1, dx), (i + 1, j, dy),
                     (i + 1, j - 1, 1), (i + 1, j + 1, 1))
            for a, b, weight in pairs:
                if a <= n and 0 <= b <= n:
                    c = scale * weight
                    yield c * u[i][j] * u[a][b]
                    yield (2 * beta * c) * f[i][j] * f[a][b]


def build_model(data: dict) -> Model:
    model = Model('RDW2D52F')
    n = data['cells_per_axis']
    target = data['target_state']
    lower = data['control_lower_bounds']
    upper = data['control_upper_bounds']
    u = []
    f = []
    for i in range(n + 1):
        state_row = []
        control_row = []
        for j in range(n + 1):
            fixed = target[i][j] if _boundary(i, j, n) else None
            state_row.append(model.addVar(name=f'u_{i}_{j}', vtype='C', lb=fixed, ub=fixed))
            control_row.append(model.addVar(name=f'f_{i}_{j}', vtype='C', lb=lower[i][j], ub=upper[i][j]))
        u.append(state_row)
        f.append(control_row)
    stencil = list(_stencil(n))
    for i in range(1, n):
        for j in range(1, n):
            residual = quicksum(k * u[i + di][j + dj] - m * f[i + di][j + dj]
                                for di, dj, k, m in stencil)
            model.addCons(residual == 0, name=f'poisson_{i}_{j}')
    objective = quicksum(_objective_terms(data, u, f))
    set_nonlinear_objective(model, objective, 'minimize')
    return model


def solution_from_model(data, values) -> dict:
    nodes = range(data['cells_per_axis'] + 1)
    return {'state': [[float(values[f'u_{i}_{j}']) for j in nodes] for i in nodes],
            'control': [[float(values[f'f_{i}_{j}']) for j in nodes] for i in nodes]}


def model_from_solution(data, solution) -> dict:
    nodes = range(data['cells_per_axis'] + 1)
    return {f'{prefix}_{i}_{j}': float(solution[field][i][j])
            for prefix, field in [('u', 'state'), ('f', 'control')]
            for i in nodes for j in nodes}
