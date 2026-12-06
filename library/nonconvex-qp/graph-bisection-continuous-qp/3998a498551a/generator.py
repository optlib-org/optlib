import math
import random
from itertools import combinations
from pyscipopt import Model, quicksum
from pyscipopt.recipes.nonlinear import set_nonlinear_objective


parameter_schema = [
    {'name': 'vertex_blocks', 'type': 'integer', 'role': 'size', 'minimum': 3, 'maximum': 80, 'default': 10, 'description': 'Number of four-vertex blocks, equal to the column count for grids and meshes.'},
    {'name': 'graph_family', 'type': 'string', 'role': 'data', 'default': 'fixed_density', 'enum': ['fixed_density', 'independent', 'geometric', 'planar', 'toroidal', 'mixed', 'mesh_symmetric', 'mesh_incidence'], 'description': 'Synthetic graph construction.'},
    {'name': 'density', 'type': 'number', 'role': 'data', 'minimum': 0.1, 'maximum': 1.0, 'default': 0.7, 'description': 'Fraction of unordered pairs selected for fixed_density, or inclusion probability for independent.'},
    {'name': 'radius', 'type': 'number', 'role': 'data', 'minimum': 0.05, 'maximum': 1.0, 'default': 0.25, 'description': 'Connection distance in unit-square side lengths for geometric graphs. For fixed_density, it orders candidate pairs by proximity on a reference grid before uniform sampling.'}
]

DATA_FIELDS = {
    'num_vertices': 'Number n of vertices, in vertices, with labels 1 through n.',
    'part_size': 'Prescribed membership total m of the first part, in vertices.',
    'edge_weights': 'Entry [i-1][j-1] is the undirected weight between vertices i and j in edge-weight units, zero on the diagonal and for absent edges.',
    'diagonal_weights': 'Entry [i-1] is the diagonal perturbation d_i at vertex i in edge-weight units.',
    'vertex_positions': 'Entry [i-1] is the [horizontal, vertical] position of geometric vertex i in unit-square side lengths. Other families have an empty list.'
}

SOLUTION_FIELDS = {
    'vertex_membership': 'Entry [i-1] is the dimensionless continuous membership of vertex i in the first part, from 0 through 1, with 1 denoting full membership.'
}


def _set_edge(weights, i, j, weight):
    weights[i][j] = weight
    weights[j][i] = weight


def _fixed_density_pairs(rows, cols, radius):
    # The synthetic sampling order places nearby row-major labels first. Every
    # unordered pair occurs once, so uniform sampling gives the fixed-density law.
    near = []
    far = []
    for i, j in combinations(range(rows * cols), 2):
        ri, ci = divmod(i, cols)
        rj, cj = divmod(j, cols)
        dx = (ci - cj) / (cols - 1)
        dy = (ri - rj) / (rows - 1)
        if dx * dx + dy * dy <= radius * radius:
            near.append((i, j))
        else:
            far.append((i, j))
    return near + far


def _rectangular_graph(weights, rows, cols, family, rng):
    mesh = family in ('mesh_symmetric', 'mesh_incidence')
    periodic = family == 'toroidal'
    grid_max = 100 if family == 'mixed' else 10
    for r in range(rows):
        for c in range(cols):
            i = r * cols + c
            if c + 1 < cols or periodic:
                right = r * cols + (c + 1) % cols
                _set_edge(weights, i, right, 1 if mesh else rng.randint(1, grid_max))
            if r + 1 < rows or periodic:
                below = ((r + 1) % rows) * cols + c
                _set_edge(weights, i, below, 1 if mesh else rng.randint(1, grid_max))
            if mesh and r + 1 < rows and c + 1 < cols:
                # Both mesh matrix constructions give the same unit edge pattern.
                if rng.randrange(2):
                    _set_edge(weights, i, i + cols + 1, 1)
                else:
                    _set_edge(weights, i + 1, i + cols, 1)
    if family == 'mixed':
        for i, j in combinations(range(rows * cols), 2):
            if weights[i][j] == 0:
                _set_edge(weights, i, j, rng.randint(1, 10))


def generate_data(seed: int, profile: dict) -> dict:
    rng = random.Random(seed)
    rows = 4
    cols = int(profile['vertex_blocks'])
    family = profile['graph_family']
    density = float(profile['density'])
    radius = float(profile['radius'])
    n = rows * cols
    m = n // 2
    witness = {f'x_{i}': int(i <= m) for i in range(1, n + 1)}
    weights = [[0] * n for _ in range(n)]
    positions = []
    if family in ('fixed_density', 'independent'):
        if family == 'fixed_density':
            pairs = _fixed_density_pairs(rows, cols, radius)
            selected = rng.sample(pairs, math.floor(density * len(pairs) + 0.5))
        else:
            selected = [pair for pair in combinations(range(n), 2) if rng.random() < density]
        for i, j in selected:
            _set_edge(weights, i, j, rng.randint(1, 10))
    elif family == 'geometric':
        positions = [[rng.random(), rng.random()] for _ in range(n)]
        for i, j in combinations(range(n), 2):
            if math.dist(positions[i], positions[j]) <= radius:
                _set_edge(weights, i, j, 1)
    elif family in ('planar', 'toroidal', 'mixed', 'mesh_symmetric', 'mesh_incidence'):
        _rectangular_graph(weights, rows, cols, family, rng)
    else:
        raise ValueError('Unknown graph family')
    diagonal = [max(row) for row in weights]
    if not any(diagonal):
        diagonal = [1] * n
    return {'num_vertices': n, 'part_size': m, 'edge_weights': weights,
            'diagonal_weights': diagonal, 'vertex_positions': positions,
            'feasibility_witness': witness}


def _edges(data):
    weights = data['edge_weights']
    for i, j in combinations(range(data['num_vertices']), 2):
        if weights[i][j] > 0:
            yield i, j, weights[i][j]


def build_model(data: dict) -> Model:
    n = data['num_vertices']
    model = Model('GraphPartition')
    x = [model.addVar(name=f'x_{i + 1}', vtype='C', lb=0.0, ub=1.0) for i in range(n)]
    model.addCons(quicksum(x) == data['part_size'], name='balance')

    # For endpoint memberships u and v, (u-v)^2 + u(1-u) + v(1-v) = u+v-2uv.
    endpoint_weights = list(data['diagonal_weights'])
    edge_terms = []
    for i, j, weight in _edges(data):
        suffix = f'{i + 1}_{j + 1}'
        delta = model.addVar(name=f'delta_{suffix}', vtype='C', lb=-1.0, ub=1.0)
        model.addCons(delta == x[i] - x[j], name=f'difference_{suffix}')
        edge_terms.append(weight * delta * delta)
        endpoint_weights[i] += weight
        endpoint_weights[j] += weight
    vertex_terms = [endpoint_weights[i] * (x[i] - x[i] * x[i]) for i in range(n)]
    set_nonlinear_objective(model, quicksum(vertex_terms + edge_terms), 'minimize')
    return model


def solution_from_model(data: dict, values: dict) -> dict:
    return {'vertex_membership': [float(values[f'x_{i}']) for i in range(1, data['num_vertices'] + 1)]}


def model_from_solution(data: dict, solution: dict) -> dict:
    x = [float(value) for value in solution['vertex_membership']]
    values = {f'x_{i + 1}': x[i] for i in range(data['num_vertices'])}
    for i, j, weight in _edges(data):
        values[f'delta_{i + 1}_{j + 1}'] = x[i] - x[j]
    return values
