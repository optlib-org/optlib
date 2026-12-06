from pyscipopt import Model, quicksum
from pyscipopt.recipes.nonlinear import set_nonlinear_objective


parameter_schema = [
    {'name': 'nx', 'type': 'integer', 'default': 60, 'minimum': 3, 'maximum': 160, 'role': 'size', 'description': 'Number of nodes along the x-axis.'},
    {'name': 'ny', 'type': 'integer', 'default': 60, 'minimum': 3, 'maximum': 160, 'role': 'size', 'description': 'Number of nodes along the y-axis.'},
    {'name': 'nz', 'type': 'integer', 'default': 60, 'minimum': 3, 'maximum': 160, 'role': 'size', 'description': 'Number of nodes along the z-axis.'}
]

DATA_FIELDS = {
    'nx': 'Grid length along the x-axis in nodes.',
    'ny': 'Grid length along the y-axis in nodes.',
    'nz': 'Grid length along the z-axis in nodes.',
    'nodes': 'nodes[r] is the one-based grid index [i,j,k] of equality V(i,j,k), ordered with i fastest and k slowest.',
    'columns': 'columns[c] is the SIF label [axis,i,j,k] in generation order. The indices give the two-node start or identify a boundary face by its exterior normal coordinate.',
    'a': 'a[r] lists [c,s] for each incident column c at node r, with zero-based positions and dimensionless signed coefficient s. Omitted coefficients are zero.',
    'constants': 'constants[r] is the prescribed balance at node r in discretization units.',
    'd': 'd[c] is the dimensionless Hessian diagonal for column c, one for a two-node column and zero for a one-node column.',
    'lower_bounds': 'lower_bounds[c] is the minimum value of column c in discretization units, with null denoting an unrestricted lower side.'
}

SOLUTION_FIELDS = {
    'x': 'x[c] is the continuous expanded-system value in discretization units for column c, in columns order.'
}


def _points(ranges):
    for k in ranges[2]:
        for j in ranges[1]:
            for i in ranges[0]:
                yield [i, j, k]


def _row(point, nx, ny):
    i, j, k = point
    return (i - 1) + nx * ((j - 1) + ny * (k - 1))


def generate_data(seed: int, profile: dict) -> dict:
    sizes = [int(profile[key]) for key in ('nx', 'ny', 'nz')]
    nx, ny, nz = sizes
    full = [range(1, n + 1) for n in sizes]
    below = [range(1, n) for n in sizes]
    strides = [1, nx, nx * ny]
    nodes = list(_points(full))
    a = [[] for _ in nodes]
    constants = [1] * len(nodes)
    columns, d, lower_bounds = [], [], []
    witness = {}

    # The first block starts below all maxima. Each following block fixes one high face.
    for normal in (None, 0, 1, 2):
        ranges = below.copy()
        bound = int(normal is not None)
        if normal is not None:
            ranges[normal] = [sizes[normal]]
        axes = [axis for axis in range(3) if axis != normal]
        for point in _points(ranges):
            r = _row(point, nx, ny)
            for axis in axes:
                c = len(columns)
                columns.append(['XYZ'[axis], *point])
                a[r].append([c, 1])
                a[r + strides[axis]].append([c, -1])
                d.append(1)
                lower_bounds.append(bound)
                value = point[0] if normal is None and axis == 0 else bound
                witness[f'x_{c}'] = value

    residual = [constants[r] - sum(s * witness[f'x_{c}'] for c, s in row)
                for r, row in enumerate(a)]
    for normal in range(3):
        ranges = full.copy()
        ranges[normal] = [1]
        axes = [axis for axis in range(3) if axis != normal]
        for point in _points(ranges):
            for face, exterior in ((1, 0), (sizes[normal], sizes[normal] + 1)):
                point[normal] = face
                r = _row(point, nx, ny)
                label = point.copy()
                label[normal] = exterior
                for axis in axes:
                    c = len(columns)
                    columns.append(['XYZ'[axis], *label])
                    a[r].append([c, 1])
                    d.append(0)
                    lower_bounds.append(None)
                    witness[f'x_{c}'] = residual[r]
                    residual[r] = 0

    return {'nx': nx, 'ny': ny, 'nz': nz, 'nodes': nodes, 'columns': columns,
            'a': a, 'constants': constants, 'd': d, 'lower_bounds': lower_bounds,
            'feasibility_witness': witness}


def build_model(data: dict) -> Model:
    model = Model('AUG3DQP')
    x = [model.addVar(name=f'x_{c}', vtype='C', lb=bound, ub=None)
         for c, bound in enumerate(data['lower_bounds'])]
    for r, row in enumerate(data['a']):
        terms = [sign * x[c] for c, sign in row]
        if terms:
            model.addCons(quicksum(terms) == data['constants'][r], name=f'balance_{r}')
    objective = quicksum(0.5 * weight * x[c] * x[c]
                         for c, weight in enumerate(data['d']) if weight)
    set_nonlinear_objective(model, objective, 'minimize')
    return model


def solution_from_model(data, values) -> dict:
    return {'x': [float(values[f'x_{c}']) for c in range(len(data['columns']))]}


def model_from_solution(data, solution) -> dict:
    return {f'x_{c}': solution['x'][c] for c in range(len(data['columns']))}
