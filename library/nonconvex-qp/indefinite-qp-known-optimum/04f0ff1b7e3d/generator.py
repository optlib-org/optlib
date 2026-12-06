import math
import random
import numpy as np
from pyscipopt import Model, quicksum
from pyscipopt.recipes.nonlinear import set_nonlinear_objective


parameter_schema = [
    {'name': 'num_blocks', 'type': 'integer', 'default': 12, 'minimum': 1, 'maximum': 96, 'role': 'size', 'description': 'Number of two-coordinate blocks.'},
    {'name': 'composition', 'type': 'integer', 'default': 0, 'minimum': 0, 'maximum': 3, 'role': 'data', 'description': 'Select the default mixed, strictly concave, bilinear or four-type cycle, respectively.'},
    {'name': 'multimin_prefix', 'type': 'integer', 'default': 12, 'minimum': 0, 'maximum': 12, 'role': 'difficulty', 'description': 'Last block index eligible for a three-minimum concave block.'},
    {'name': 'num_extra_rows', 'type': 'integer', 'default': 0, 'minimum': 0, 'maximum': 96, 'role': 'data', 'description': 'Number of redundant inequalities.'}
]

DATA_FIELDS = {
    'num_blocks': 'Count m of independent two-coordinate blocks.',
    'num_variables': 'Count n = 2m of delivered coordinates, also the length of the latent vector ordered as all u followed by all v.',
    'num_extra_rows': 'Count k of additional redundant inequalities.',
    'num_constraints': 'Count 3m + k of delivered inequalities, excluding coordinate bounds.',
    'blocks': 'Records in block order with one-based index, coordinates [u index, v index], three consecutive base_rows, type and dimensionless parameters alpha, beta, theta or a, b.',
    'concave_scale_index': 'Positive integer L in the dimensionless concave weight 4**(index-L) for theta zero.',
    'householder_vector': 'Dimensionless reflection unit vector in coordinate order, or two unit vectors in u-group then v-group order for the bilinear composition.',
    'diagonal_scales': 'Positive dimensionless entries of D in latent coordinate order.',
    'variable_transformation': 'Dimensionless matrix M in z = M(x-t), with latent rows and delivered columns.',
    'coordinate_shift': 'Dimensionless translation t in delivered coordinate order for x = M inverse times z plus t.',
    'extra_row_weights': 'Sparse dimensionless weight matrix in extra-row order, each row listing [one-based base-row index, positive weight] pairs with all other weights zero.',
    'quadratic_coefficients': 'Full symmetric dimensionless Hessian Q in delivered row and column order for the quadratic term x transpose Q x divided by two.',
    'linear_coefficients': 'Dimensionless coefficients c of the translated linear objective in delivered coordinate order.',
    'constraint_coefficients': 'Dimensionless matrix A with delivered inequality rows in base then extra order and delivered coordinate columns.',
    'constraint_upper_bounds': 'Dimensionless right-hand sides b of Ax <= b in delivered inequality order.',
    'minima': 'Selected dimensionless latent global minimizer in all-u then all-v order.',
    'known_global_minimizer': 'Selected dimensionless global minimizer in delivered coordinate order.',
    'known_global_value': 'Dimensionless constant-free delivered objective value at known_global_minimizer.',
    'local_minimum_count': 'Integer count of local minimizing points in the full feasible region, including global minimizers.'
}

SOLUTION_FIELDS = {'x': 'Complete dimensionless vector of continuous decisions in delivered coordinate order.'}


def _latent_pair(block, p, q):
    shear = int(block['type'] == 'indefinite')
    return [block['a'] * (p - shear * q), block['b'] * q]


def _vertices(block):
    if block['type'] == 'concave':
        return [[0, 0], [1 + block['beta'], 1], [1, 1 + block['alpha']]]
    return [_latent_pair(block, p, q) for p, q in [[0, 2], [-2, 0], [2, -2]]]


def _block_terms(block, scale_index):
    # Return the two-column region, right-hand sides, Hessian, linear term, global pair and local count.
    kind = block['type']
    if kind == 'concave':
        alpha, beta, theta = block['alpha'], block['beta'], block['theta']
        weight = 1.0 if theta else 4.0 ** (block['index'] - scale_index)
        rows = np.array([[alpha, beta], [1, -1-beta], [-1-alpha, 1]])
        rhs = [alpha + beta + alpha * beta, 0, 0]
        vertices = _vertices(block)
        pair = vertices[0] if theta else max(vertices, key=lambda v: (v[0]-1)**2 + (v[1]-1)**2)
        return rows, rhs, -weight * np.eye(2), np.full(2, weight * 4**theta), pair, 1 if theta else 3

    a, b = block['a'], block['b']
    frame = np.array([[1/a, int(kind == 'indefinite')/b], [0, 1/b]])
    rows = np.array([[-1, 1], [2, 1], [-1, -2]]) @ frame
    if kind == 'convex':
        hessian = 2 * frame.T @ frame
        pair, count = [0, 0], 1
    else:
        hessian = frame.T @ np.array([[0, -1], [-1, 0]]) @ frame
        pair, count = _latent_pair(block, 0.5, 1), 2
    return rows, [2, 2, 2], hessian, np.zeros(2), pair, count


def _disguise(rng, sizes, scales):
    vectors = []
    transform = np.zeros((len(scales), len(scales)))
    start = 0
    for size in sizes:
        support = (3 * size + 3) // 4
        signs = np.zeros(size)
        for j in rng.sample(range(size), support):
            signs[j] = rng.choice([-1, 1])
        vectors.append((signs / math.sqrt(support)).tolist())
        reflection = np.eye(size) - (2.0 / support) * np.outer(signs, signs)
        stop = start + size
        transform[start:stop, start:stop] = reflection * scales[start:stop]
        start = stop
    return transform, vectors


def _inverse(transform, scales):
    # M = HD with orthogonal H, so D**(-2) times M transpose is the inverse.
    return np.asarray(transform).T / np.square(scales)[:, None]


def _extrema(blocks, inverse):
    lower = np.zeros(len(inverse))
    upper = np.zeros(len(inverse))
    for block in blocks:
        cols = [j - 1 for j in block['coordinates']]
        projections = inverse[:, cols] @ np.asarray(_vertices(block)).T
        lower += projections.min(axis=1)
        upper += projections.max(axis=1)
    return lower, upper


def generate_data(seed: int, profile: dict) -> dict:
    rng = random.Random(seed)
    m = int(profile['num_blocks'])
    composition = int(profile['composition'])
    prefix = int(profile['multimin_prefix'])
    k = int(profile['num_extra_rows'])
    n = 2 * m
    scale_index = 6
    cycle = [['concave', 'concave', 'bilinear'], ['concave'], ['bilinear'], ['indefinite', 'convex', 'concave', 'bilinear']][composition]
    blocks = []
    for i in range(m):
        kind = cycle[i % len(cycle)]
        block = {'index': i + 1, 'coordinates': [i + 1, m + i + 1], 'base_rows': [3*i + 1, 3*i + 2, 3*i + 3], 'type': kind}
        if kind == 'concave':
            block['alpha'], block['beta'] = rng.sample([1.5, 2], 2)
            block['theta'] = int(i + 1 > prefix)
        else:
            block['a'] = rng.randint(1, 2)
            block['b'] = rng.randint(1, 2)
        blocks.append(block)

    scales = [rng.choice([10, 50]) for j in range(n)]
    sizes = [m, m] if composition == 2 else [n]
    transform, vectors = _disguise(rng, sizes, scales)
    inverse = _inverse(transform, scales)
    lower, _ = _extrema(blocks, inverse)
    shift = 1.0 - lower
    rows = np.empty((3*m + k, n))
    rhs = np.empty(3*m + k)
    curvature_map = np.empty_like(transform)
    latent_linear = np.empty(n)
    minima = np.empty(n)
    local_count = 1
    for block in blocks:
        cols = [j - 1 for j in block['coordinates']]
        sides = [i - 1 for i in block['base_rows']]
        region, bounds, hessian, linear, pair, count = _block_terms(block, scale_index)
        rows[sides] = region @ transform[cols]
        rhs[sides] = bounds
        curvature_map[cols] = hessian @ transform[cols]
        latent_linear[cols] = linear
        minima[cols] = pair
        local_count *= count

    weights = []
    for i in range(k):
        indices = sorted(rng.sample(range(1, 3*m + 1), 2))
        entries = [[index, rng.randint(1, 2)] for index in indices]
        weights.append(entries)
        rows[3*m + i] = sum(w * rows[index - 1] for index, w in entries)
        rhs[3*m + i] = sum(w * rhs[index - 1] for index, w in entries)

    quadratic = transform.T @ curvature_map
    quadratic = (quadratic + quadratic.T) * 0.5
    linear = transform.T @ latent_linear - quadratic @ shift
    delivered = inverse @ minima + shift
    data = {
        'num_blocks': m, 'num_variables': n, 'num_extra_rows': k, 'num_constraints': 3*m + k,
        'blocks': blocks, 'concave_scale_index': scale_index,
        'householder_vector': vectors if composition == 2 else vectors[0],
        'diagonal_scales': scales, 'variable_transformation': transform.tolist(),
        'coordinate_shift': shift.tolist(), 'extra_row_weights': weights,
        'quadratic_coefficients': quadratic.tolist(), 'linear_coefficients': linear.tolist(),
        'constraint_coefficients': rows.tolist(), 'constraint_upper_bounds': (rhs + rows @ shift).tolist(),
        'minima': minima.tolist(), 'known_global_minimizer': delivered.tolist(),
        'known_global_value': float(0.5 * delivered @ quadratic @ delivered + linear @ delivered),
        'local_minimum_count': local_count
    }
    data['feasibility_witness'] = model_from_solution(data, {'x': data['known_global_minimizer']})
    return data


def build_model(data: dict) -> Model:
    model = Model('cvj')
    n = data['num_variables']
    inverse = _inverse(data['variable_transformation'], data['diagonal_scales'])
    _, upper = _extrema(data['blocks'], inverse)
    upper = upper + data['coordinate_shift']
    x = [model.addVar(name=f'x_{j+1}', vtype='C', lb=0.0, ub=float(upper[j])) for j in range(n)]
    for i, row in enumerate(data['constraint_coefficients']):
        terms = [a * x[j] for j, a in enumerate(row) if a != 0]
        if terms:
            model.addCons(quicksum(terms) <= data['constraint_upper_bounds'][i], name=f'region_{i+1}')
    q = data['quadratic_coefficients']
    diagonal = quicksum(0.5 * q[j][j] * x[j] * x[j] for j in range(n) if q[j][j] != 0)
    cross = quicksum(q[j][h] * x[j] * x[h] for j in range(n) for h in range(j+1, n) if q[j][h] != 0)
    linear = quicksum(c * x[j] for j, c in enumerate(data['linear_coefficients']) if c != 0)
    set_nonlinear_objective(model, diagonal + cross + linear, 'minimize')
    return model


def solution_from_model(data, values) -> dict:
    return {'x': [float(values[f'x_{j+1}']) for j in range(data['num_variables'])]}


def model_from_solution(data, solution) -> dict:
    return {f'x_{j+1}': float(solution['x'][j]) for j in range(data['num_variables'])}
