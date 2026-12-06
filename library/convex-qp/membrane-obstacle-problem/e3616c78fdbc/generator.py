import math
from pyscipopt import Model, quicksum
from pyscipopt.recipes.nonlinear import set_nonlinear_objective


parameter_schema = [
    {'name': 'px', 'type': 'integer', 'default': 75, 'minimum': 4, 'maximum': 600, 'role': 'size', 'description': 'Number of grid columns including both endpoints.'},
    {'name': 'py', 'type': 'integer', 'default': 75, 'minimum': 4, 'maximum': 600, 'role': 'size', 'description': 'Number of grid rows including both endpoints.'},
]

DATA_FIELDS = {
    'px': 'Number of node columns along the horizontal axis, including both endpoints.',
    'py': 'Number of node rows along the vertical axis, including both endpoints.',
    'hx': 'Horizontal spacing between adjacent columns in unit-square coordinates, equal to 1/(px-1).',
    'hy': 'Vertical spacing between adjacent rows in unit-square coordinates, equal to 1/(py-1).',
    'discretized_point': 'Entry [i-1][j-1] is the coordinate pair [(i-1)*hy, (j-1)*hx] in unit-square coordinates for one-based row i and column j.',
    'force_constant': 'Uniform load coefficient C of 1.0, with physical units unspecified.',
    'obstacle_frequency_1': 'Sine multiplier 3.2 for the row coordinate, in radians per unit coordinate distance.',
    'obstacle_frequency_2': 'Sine multiplier 3.3 for the column coordinate, in radians per unit coordinate distance.',
    'obstacle_height': 'Entry [i-2][j-2] is the lower obstacle in deflection units at one-based interior row i and column j.',
    'upper_height': 'Uniform upper obstacle of 2000.0 deflection units at interior nodes.',
    'boundary_height': 'Prescribed deflection of 0.0 deflection units on all four perimeter edges.',
}

SOLUTION_FIELDS = {
    'deflection': 'Entry [i-1][j-1] is the membrane height in deflection units at one-based row i and column j, including the perimeter.',
}


def _name(i, j):
    return f'v_{i + 1}_{j + 1}'


def _perimeter(i, j, py, px):
    return i == 0 or j == 0 or i == py - 1 or j == px - 1


def generate_data(seed: int, profile: dict) -> dict:
    px, py = int(profile['px']), int(profile['py'])
    hx, hy = 1.0 / (px - 1), 1.0 / (py - 1)
    frequency_1, frequency_2 = 3.2, 3.3
    boundary_height = 0.0
    points = [[[i * hy, j * hx] for j in range(px)] for i in range(py)]
    obstacle = [
        [math.sin(frequency_1 * y) * math.sin(frequency_2 * x) for y, x in row[1:-1]]
        for row in points[1:-1]
    ]
    witness = {
        _name(i, j): boundary_height if _perimeter(i, j, py, px) else 1.0
        for i in range(py) for j in range(px)
    }
    return {
        'px': px, 'py': py, 'hx': hx, 'hy': hy,
        'discretized_point': points, 'force_constant': 1.0,
        'obstacle_frequency_1': frequency_1, 'obstacle_frequency_2': frequency_2,
        'obstacle_height': obstacle, 'upper_height': 2000.0,
        'boundary_height': boundary_height, 'feasibility_witness': witness,
    }


def _bounds(data, i, j):
    if _perimeter(i, j, data['py'], data['px']):
        return data['boundary_height'], data['boundary_height']
    return data['obstacle_height'][i - 1][j - 1], data['upper_height']


def _energy_edges(data):
    """Yield each contributing edge with its endpoints and total squared-difference weight."""
    px, py = data['px'], data['py']
    row_weight = data['hy'] / (4.0 * data['hx'])
    column_weight = data['hx'] / (4.0 * data['hy'])
    for i in range(py - 1):
        count = 1 if i == 0 or i == py - 2 else 2
        for j in range(1, px - 1):
            yield f'dy_{i + 1}_{j + 1}', i, j, i + 1, j, count * row_weight
    for i in range(1, py - 1):
        for j in range(px - 1):
            count = 1 if j == 0 or j == px - 2 else 2
            yield f'dx_{i + 1}_{j + 1}', i, j, i, j + 1, count * column_weight


def build_model(data: dict) -> Model:
    model = Model('OBSTCLAE')
    px, py = data['px'], data['py']
    v = []
    for i in range(py):
        row = []
        for j in range(px):
            lower, upper = _bounds(data, i, j)
            row.append(model.addVar(name=_name(i, j), vtype='C', lb=lower, ub=upper))
        v.append(row)

    weighted_differences = []
    for name, i, j, ni, nj, weight in _energy_edges(data):
        lower, upper = _bounds(data, i, j)
        next_lower, next_upper = _bounds(data, ni, nj)
        delta = model.addVar(name=name, vtype='C', lb=next_lower - upper, ub=next_upper - lower)
        model.addCons(delta == v[ni][nj] - v[i][j], name='link_' + name)
        weighted_differences.append((weight, delta))

    elastic_energy = quicksum(weight * delta ** 2 for weight, delta in weighted_differences)
    load = data['force_constant'] * data['hx'] * data['hy']
    work = load * quicksum(v[i][j] for i in range(1, py - 1) for j in range(1, px - 1))
    set_nonlinear_objective(model, elastic_energy - work, 'minimize')
    return model


def solution_from_model(data: dict, values: dict) -> dict:
    return {'deflection': [
        [float(values[_name(i, j)]) for j in range(data['px'])]
        for i in range(data['py'])
    ]}


def model_from_solution(data: dict, solution: dict) -> dict:
    heights = solution['deflection']
    values = {
        _name(i, j): float(heights[i][j])
        for i in range(data['py']) for j in range(data['px'])
    }
    for name, i, j, ni, nj, _ in _energy_edges(data):
        values[name] = float(heights[ni][nj] - heights[i][j])
    return values
