import random
from pyscipopt import Model, quicksum
from pyscipopt.recipes.nonlinear import set_nonlinear_objective


parameter_schema = [
    {'name': 'n_x', 'type': 'integer', 'default': 24, 'minimum': 1, 'maximum': 256, 'role': 'size', 'description': 'Number of x coordinates.'},
    {'name': 'n_y', 'type': 'integer', 'default': 24, 'minimum': 1, 'maximum': 256, 'role': 'size', 'description': 'Number of y coordinates.'},
    {'name': 'm_x', 'type': 'integer', 'default': 12, 'minimum': 1, 'maximum': 128, 'role': 'size', 'description': 'Number of x inequality rows.'},
    {'name': 'm_y', 'type': 'integer', 'default': 13, 'minimum': 1, 'maximum': 128, 'role': 'size', 'description': 'Number of y inequality rows.'}
]

DATA_FIELDS = {
    'n_x': 'Dimensionless count of x coordinates, ordered by i from 1 through n_x.',
    'n_y': 'Dimensionless count of y coordinates, ordered by j from 1 through n_y.',
    'm_x': 'Dimensionless count of x inequalities, ordered by r from 1 through m_x.',
    'm_y': 'Dimensionless count of y inequalities, ordered by s from 1 through m_y.',
    'x_rows': 'Row r occupies position r-1. Its coefficients[i-1] is A1[r,i] and its rhs is b1[r], the upper limit on the weighted sum of x. Both are dimensionless.',
    'y_rows': 'Row s occupies position s-1. Its coefficients[j-1] is A2[s,j] and its rhs is b2[s], the upper limit on the weighted sum of y. Both are dimensionless.',
    'x_linear_costs': 'Entry i-1 is c[i], in objective units per unit of x[i].',
    'y_linear_costs': 'Entry j-1 is d[j], in objective units per unit of y[j].',
    'bilinear_costs': 'Entry [i-1][j-1] is C[i,j], in objective units per unit of the product x[i]y[j].'
}

SOLUTION_FIELDS = {
    'x': 'List of n_x nonnegative real coordinates of the chosen first-polytope point in increasing i order.',
    'y': 'List of n_y nonnegative real coordinates of the chosen second-polytope point in increasing j order.'
}


def _names(block, count):
    return [f'{block}_{i}' for i in range(1, count + 1)]


def _rows(rng, count, names, witness):
    rows = []
    for _ in range(count):
        coefficients = [rng.randint(1, 16) for name in names]
        load = sum(a * witness[name] for a, name in zip(coefficients, names))
        rows.append({'coefficients': coefficients, 'rhs': load + rng.randint(12, 20)})
    return rows


def _costs(rng, count):
    return [(2 * rng.randrange(65536) + 1 - 65536) / 65536 for _ in range(count)]


def generate_data(seed: int, profile: dict) -> dict:
    rng = random.Random(seed)
    nx, ny = int(profile['n_x']), int(profile['n_y'])
    mx, my = int(profile['m_x']), int(profile['m_y'])
    x_names, y_names = _names('x', nx), _names('y', ny)
    witness = {name: 0 for name in x_names + y_names}
    return {
        'n_x': nx, 'n_y': ny, 'm_x': mx, 'm_y': my,
        'x_rows': _rows(rng, mx, x_names, witness),
        'y_rows': _rows(rng, my, y_names, witness),
        'x_linear_costs': _costs(rng, nx),
        'y_linear_costs': _costs(rng, ny),
        'bilinear_costs': [_costs(rng, ny) for _ in range(nx)],
        'feasibility_witness': witness
    }


def _add_block(model, names, rows, family):
    variables = []
    for i, name in enumerate(names):
        upper = min(row['rhs'] / row['coefficients'][i] for row in rows)
        variables.append(model.addVar(name=name, vtype='C', lb=0, ub=upper))
    for r, row in enumerate(rows, start=1):
        terms = [a * v for a, v in zip(row['coefficients'], variables)]
        if terms:
            model.addCons(quicksum(terms) <= row['rhs'], name=f'{family}_{r}')
    return variables


def build_model(data: dict) -> Model:
    model = Model('disjoint_bilinear')
    x = _add_block(model, _names('x', data['n_x']), data['x_rows'], 'first_capacity')
    y = _add_block(model, _names('y', data['n_y']), data['y_rows'], 'second_capacity')
    linear_x = quicksum(c * xi for c, xi in zip(data['x_linear_costs'], x))
    linear_y = quicksum(d * yj for d, yj in zip(data['y_linear_costs'], y))
    bilinear = quicksum(cost * xi * yj
                        for xi, row in zip(x, data['bilinear_costs'])
                        for cost, yj in zip(row, y))
    set_nonlinear_objective(model, linear_x + bilinear + linear_y, 'minimize')
    return model


def solution_from_model(data: dict, values: dict) -> dict:
    return {block: [float(values[name]) for name in _names(block, data['n_' + block])]
            for block in ('x', 'y')}


def model_from_solution(data: dict, solution: dict) -> dict:
    return {name: float(solution[block][i])
            for block in ('x', 'y')
            for i, name in enumerate(_names(block, data['n_' + block]))}
