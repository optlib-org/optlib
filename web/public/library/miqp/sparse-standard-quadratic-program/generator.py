import numpy as np
from pyscipopt import Model, quicksum
from pyscipopt.recipes.nonlinear import set_nonlinear_objective


parameter_schema = [
    {'name': 'n', 'type': 'integer', 'default': 50, 'minimum': 19, 'maximum': 400, 'role': 'size', 'description': 'Number of coordinates.'},
    {'name': 'support_quarters', 'type': 'integer', 'default': 2, 'minimum': 1, 'maximum': 3, 'role': 'data', 'description': 'Planted support size in quarters of n before rounding.'},
    {'name': 'limit_quarters', 'type': 'integer', 'default': 2, 'minimum': 1, 'maximum': 3, 'role': 'difficulty', 'description': 'Selection limit in quarters of the planted support size before rounding.'},
    {'name': 'matrix_class', 'type': 'integer', 'default': 2, 'minimum': 1, 'maximum': 3, 'role': 'data', 'description': 'Matrix class code, with 1 for PSD, 2 for SPN and 3 for COP.'}
]

DATA_FIELDS = {
    'n': 'Number of coordinates, counted in the common order of both decision vectors and both matrix axes.',
    'cardinality': 'Maximum number of selected coordinates, an integer count.',
    'q': 'q[i][j] is the quadratic coefficient in objective units for ordered coordinate pair (i,j) of the symmetric matrix.',
    'construction': 'class names the matrix class and p[i] is the dimensionless planted weight. A and B are the positive and zero coordinates of p in increasing order. Spectral records full, aa and leading refer to all coordinates, A and B[:-5], respectively. Each stores eigenvalues[j] in objective units and dimensionless eigenvectors[i][j] in block row order. Perturbations ab and bb have axes (A,B) and (B,B). Coupling c has axes (B[:-5],B[-5:]). All three entry blocks are in objective units.'
}

SOLUTION_FIELDS = {
    'x': 'x[i] is the nonnegative dimensionless weight assigned to coordinate i.',
    'z': 'z[i] is the binary selection indicator for coordinate i, including selections with zero weight.'
}


def _open_uniform(rng, shape, upper):
    # Midpoints of equal-width bins exclude both endpoints in binary64.
    bins = rng.integers(0, 2**52, size=shape)
    return ((bins + 0.5) * 2.0**-52) * upper


def _spectral_block(rng, order, upper):
    eigenvalues = _open_uniform(rng, order, upper)
    if order:
        basis, triangular = np.linalg.qr(rng.standard_normal((order, order)))
        basis = basis * np.where(np.diag(triangular) < 0, -1.0, 1.0)
    else:
        basis = np.empty((0, 0))
    block = (basis * eigenvalues) @ basis.T
    record = {'eigenvalues': eigenvalues.tolist(), 'eigenvectors': basis.tolist()}
    return block, record


def generate_data(seed: int, profile: dict) -> dict:
    n = int(profile['n'])
    support_quarters = int(profile['support_quarters'])
    limit_quarters = int(profile['limit_quarters'])
    matrix_class = int(profile['matrix_class'])
    s = round(n * support_quarters / 4)
    limit = round(s * limit_quarters / 4)
    rng = np.random.default_rng(seed)
    a = np.sort(rng.choice(n, size=s, replace=False))
    b = np.setdiff1d(np.arange(n), a)
    p = np.zeros(n)
    # Independent unit exponentials normalized by their sum are Dirichlet(1,...,1).
    masses = -np.log(_open_uniform(rng, s, 1.0))
    p[a] = masses / masses.sum()
    record = {'class': ['PSD', 'SPN', 'COP'][matrix_class - 1], 'p': p.tolist()}

    if matrix_class == 3:
        leading, tail = b[:-5], b[-5:]
        cycle = np.arange(5)
        neighbor = (cycle + 1) % 5
        horn = np.ones((5, 5))
        horn[cycle, neighbor] = horn[neighbor, cycle] = -1.0
        separator = 7.0 * np.eye(5)
        separator[cycle, neighbor] = separator[neighbor, cycle] = 4.32
        separator = separator / 78.2
        # The separator is zero outside the trailing Horn block.
        epsilon = -np.sum(horn * separator) / separator.sum()
        aa, record['aa'] = _spectral_block(rng, s, 0.99 * epsilon)
        d, record['leading'] = _spectral_block(rng, len(leading), 3.0)
        c = _open_uniform(rng, (len(leading), 5), 1.0)
        record['c'] = c.tolist()
        r = np.zeros((n, n))
        r[np.ix_(a, a)] = aa
        r[np.ix_(leading, leading)] = d
        r[np.ix_(tail, tail)] = horn
        r[np.ix_(leading, tail)] = c
        r[np.ix_(tail, leading)] = c.T
    else:
        r, record['full'] = _spectral_block(rng, n, 3.0)

    projection = np.eye(n) - p[:, None]
    q = projection.T @ r @ projection
    if matrix_class == 2:
        ab = _open_uniform(rng, (s, len(b)), 3.0)
        rows, cols = np.triu_indices(len(b))
        bb = np.empty((len(b), len(b)))
        bb[rows, cols] = bb[cols, rows] = _open_uniform(rng, len(rows), 3.0)
        record['ab'] = ab.tolist()
        record['bb'] = bb.tolist()
        q[np.ix_(a, b)] += ab
        q[np.ix_(b, a)] += ab.T
        q[np.ix_(b, b)] += bb
    q = (q + q.T) * 0.5

    witness = {}
    for i in range(n):
        selected = int(i == a[0])
        witness[f'x_{i}'] = float(selected)
        witness[f'z_{i}'] = selected
    return {'n': n, 'cardinality': limit, 'q': q.tolist(), 'construction': record, 'feasibility_witness': witness}


def build_model(data: dict) -> Model:
    model = Model('SparseStQP')
    indices = range(data['n'])
    x = [model.addVar(name=f'x_{i}', vtype='C', lb=0.0, ub=1.0) for i in indices]
    z = [model.addVar(name=f'z_{i}', vtype='B', lb=0, ub=1) for i in indices]
    model.addCons(quicksum(x) == 1.0, name='simplex')
    model.addCons(quicksum(z) <= data['cardinality'], name='cardinality')
    for i in indices:
        model.addCons(x[i] <= z[i], name=f'link_{i}')
    q = data['q']
    diagonal = quicksum(q[i][i] * x[i] * x[i] for i in indices)
    cross = quicksum(2.0 * q[i][j] * x[i] * x[j] for i in indices for j in range(i + 1, data['n']))
    set_nonlinear_objective(model, diagonal + cross, 'minimize')
    return model


def solution_from_model(data, values) -> dict:
    indices = range(data['n'])
    return {'x': [float(values[f'x_{i}']) for i in indices], 'z': [round(float(values[f'z_{i}'])) for i in indices]}


def model_from_solution(data, solution) -> dict:
    return {f'{field}_{i}': solution[field][i] for field in ('x', 'z') for i in range(data['n'])}
