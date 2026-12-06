'''Two-load free material optimization in the task's minimization convention.

The supplied formulation fixes the element blocks, area normalization, supports,
loads and weight slack. The mesh is synthetic. The discretization assumptions
are bilinear quadrilaterals, four Gauss points and a unit material budget.
The optional feasibility_witness groups scalar values and full symmetric
matrix values by their names in build_model.
'''
import math
import random


parameter_schema = [
    {'name': 'target_elements', 'type': 'integer', 'default': 624, 'minimum': 6, 'maximum': 5000, 'role': 'size', 'description': 'Target number of physical quadrilaterals. The realized count is between the target minus three and the target, inclusive.'}
]

DATA_FIELDS = {
    'num_nodes': 'Number of distinct mesh nodes, including supported and loaded nodes.',
    'num_elements': 'Number of conforming four-node quadrilateral material elements.',
    'num_free_dofs': 'Number of free scalar displacement coordinates per load case, equal to twice the number of unsupported nodes.',
    'node_coordinates': 'Physical position in length units by node and then axis (x, y) on the 10 by 5 rectangle.',
    'element_nodes': 'Zero-based node indices by element and local corner in counterclockwise boundary order.',
    'fixed_nodes': 'Corner node indices counterclockwise from bottom left, with both translations fixed in both cases.',
    'load_vectors': 'Nodal forces in force units by load case and free coordinate. Cases apply a downward unit force at the bottom midpoint and an upward unit force at the top midpoint, respectively. Coordinates follow ascending unsupported node index, x then y.',
    'alpha': 'Positive global material trace budget in elasticity-modulus times area units.',
    'element_areas': 'Physical quadrilateral areas in squared length units by element.',
    'quadrature_points': 'Physical positions in length units by element, Gauss point and axis (x, y). Reference point signs run counterclockwise from (-,-).',
    'quadrature_weights': 'Positive physical integration weights in squared length units by element and Gauss point in quadrature_points order.',
    'strain_operators': 'Unscaled strain coefficients in inverse length units by element, Gauss point, Mandel component (epsilon_xx, epsilon_yy, sqrt(2) epsilon_xy) and local displacement (corner order, x then y).'
}

SOLUTION_FIELDS = {
    'scaled_displacements': 'Load-weighted displacements in length units indexed by load case l and free coordinate d, named v_l_d with zero-based indices. Supported coordinates have zero displacement.',
    'nu': 'Shared nonnegative multiplier of the global material trace budget.',
    'load_weights': 'Dimensionless worst-case load weights named lambda_0 and lambda_1 for the bottom and top load cases, respectively.'
}


def _mesh(target, rng):
    k = math.isqrt(5 * target // 12)
    columns = 2 * k
    stride = columns + 1
    jitter = 0.1 * (5.0 / k)
    points = []
    for row in range(k + 1):
        for col in range(columns + 1):
            x = 5.0 * col / k
            y = 5.0 * row / k
            if 0 < row < k and 0 < col < columns:
                x += rng.uniform(-jitter, jitter)
                y += rng.uniform(-jitter, jitter)
            points.append([x, y])

    base_count = columns * k
    candidates = list(range(base_count))
    rng.shuffle(candidates)
    selected = set(candidates[:(target - base_count) // 4])
    cells = []
    for cell in range(base_count):
        row, col = divmod(cell, columns)
        first = row * stride + col
        outer = [first, first + 1, first + stride + 1, first + stride]
        if cell not in selected:
            cells.append(outer)
            continue
        center = [sum(points[n][axis] for n in outer) / 4.0 for axis in range(2)]
        inner = []
        for node in outer:
            inner.append(len(points))
            points.append([(points[node][axis] + center[axis]) / 2.0 for axis in range(2)])
        cells.append(inner)
        for a in range(4):
            b = (a + 1) % 4
            cells.append([outer[a], outer[b], inner[b], inner[a]])

    top = k * stride
    return points, cells, [0, columns, top + columns, top], [k, top + k]


def _free_starts(count, fixed):
    starts = [-1] * count
    next_dof = 0
    for node in range(count):
        if node not in fixed:
            starts[node] = next_dof
            next_dof += 2
    return starts


def _element_geometry(vertices):
    x = [p[0] for p in vertices]
    y = [p[1] for p in vertices]
    area = 0.5 * ((x[2] - x[0]) * (y[3] - y[1]) - (y[2] - y[0]) * (x[3] - x[1]))
    signs = [[-1, -1], [1, -1], [1, 1], [-1, 1]]
    gauss = 1.0 / math.sqrt(3.0)
    shear = 1.0 / math.sqrt(2.0)
    points, weights, operators = [], [], []
    for sx, sy in signs:
        xi, eta = sx * gauss, sy * gauss
        shape = [0.25 * (1 + s * xi) * (1 + t * eta) for s, t in signs]
        dxi = [0.25 * s * (1 + t * eta) for s, t in signs]
        deta = [0.25 * t * (1 + s * xi) for s, t in signs]
        points.append([sum(shape[a] * vertices[a][axis] for a in range(4)) for axis in range(2)])
        x_xi = sum(dxi[a] * x[a] for a in range(4))
        x_eta = sum(deta[a] * x[a] for a in range(4))
        y_xi = sum(dxi[a] * y[a] for a in range(4))
        y_eta = sum(deta[a] * y[a] for a in range(4))
        det = x_xi * y_eta - x_eta * y_xi
        weights.append(det)
        strain = [[0.0] * 8 for _ in range(3)]
        for a in range(4):
            gx = (y_eta * dxi[a] - y_xi * deta[a]) / det
            gy = (x_xi * deta[a] - x_eta * dxi[a]) / det
            strain[0][2 * a] = gx
            strain[1][2 * a + 1] = gy
            strain[2][2 * a] = shear * gy
            strain[2][2 * a + 1] = shear * gx
        operators.append(strain)
    return area, points, weights, operators


def _displacement_names(dimension):
    return [[f'v_{case}_{d}' for d in range(dimension)] for case in range(2)]


def _feasibility_witness(dimension, count):
    scalars = {name: 0.0 for case in _displacement_names(dimension) for name in case}
    scalars.update({'nu': 1.0, 'lambda_0': 0.25, 'lambda_1': 0.25})
    diagonal = [scalars['nu']] * 3 + [scalars['lambda_0']] * 4 + [scalars['lambda_1']] * 4
    matrices = {}
    for e in range(count):
        matrices[f'S_{e}'] = [[value if i == j else 0.0 for j in range(11)]
                               for i, value in enumerate(diagonal)]
    matrices['U'] = [[scalars['nu']]]
    matrices['T'] = [[1.0 - scalars['lambda_0'] - scalars['lambda_1']]]
    return {'scalars': scalars, 'matrices': matrices}


def generate_data(seed: int, profile: dict) -> dict:
    target = int(profile['target_elements'])
    nodes, cells, fixed, loaded = _mesh(target, random.Random(seed))
    starts = _free_starts(len(nodes), fixed)
    dimension = 2 * (len(nodes) - len(fixed))
    forces = [[0.0] * dimension for _ in range(2)]
    forces[0][starts[loaded[0]] + 1] = -1.0
    forces[1][starts[loaded[1]] + 1] = 1.0
    areas, points, weights, operators = [], [], [], []
    for cell in cells:
        area, gauss_points, gauss_weights, strain = _element_geometry([nodes[n] for n in cell])
        areas.append(area)
        points.append(gauss_points)
        weights.append(gauss_weights)
        operators.append(strain)
    return {
        'num_nodes': len(nodes), 'num_elements': len(cells), 'num_free_dofs': dimension,
        'node_coordinates': nodes, 'element_nodes': cells, 'fixed_nodes': fixed,
        'load_vectors': forces, 'alpha': 1.0, 'element_areas': areas,
        'quadrature_points': points, 'quadrature_weights': weights, 'strain_operators': operators,
        'feasibility_witness': _feasibility_witness(dimension, len(cells))
    }


def _equality(name, terms, value):
    return {'name': name, 'terms': terms, 'lower': value, 'upper': value}


def build_model(data: dict) -> dict:
    starts = _free_starts(data['num_nodes'], data['fixed_nodes'])
    v = _displacement_names(data['num_free_dofs'])
    names = v[0] + v[1] + ['nu', 'lambda_0', 'lambda_1']
    scalars = [{'name': name, 'lower': None, 'upper': None} for name in names]
    objective = [['nu', float(data['alpha'])]]
    for case, force in enumerate(data['load_vectors']):
        objective.extend([v[case][d], -2.0 * f] for d, f in enumerate(force) if f != 0.0)

    matrices, rows = [], []
    diagonal = ['nu'] * 3 + ['lambda_0'] * 4 + ['lambda_1'] * 4
    for e, cell in enumerate(data['element_nodes']):
        name = f'S_{e}'
        matrices.append({'name': name, 'size': 11})
        free = [[2 * a + axis, starts[n] + axis] for a, n in enumerate(cell)
                if starts[n] >= 0 for axis in range(2)]
        scale = [math.sqrt(q / data['element_areas'][e]) for q in data['quadrature_weights'][e]]
        for i in range(11):
            for j in range(i, 11):
                terms = [[[name, i, j], 1.0]]
                if i == j:
                    terms.append([diagonal[i], -1.0])
                elif i < 3 and j >= 3:
                    case, g = divmod(j - 3, 4)
                    strain = data['strain_operators'][e][g][i]
                    terms.extend([v[case][d], -scale[g] * strain[a]]
                                 for a, d in free if strain[a] != 0.0)
                rows.append(_equality(f'elem_{e}_{i}_{j}', terms, 0.0))
    matrices.extend([{'name': 'U', 'size': 1}, {'name': 'T', 'size': 1}])
    rows.append(_equality('budget_dual', [[['U', 0, 0], 1.0], ['nu', -1.0]], 0.0))
    rows.append(_equality('weight_slack', [[['T', 0, 0], 1.0], ['lambda_0', 1.0], ['lambda_1', 1.0]], 1.0))
    return {'sense': 'minimize', 'matrices': matrices, 'scalars': scalars,
            'objective': {'constant': 0.0, 'terms': objective}, 'constraints': rows}
