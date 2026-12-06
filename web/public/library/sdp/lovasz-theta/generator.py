import itertools
import random


parameter_schema = [
    {'name': 'num_vertices', 'type': 'integer', 'default': 300, 'minimum': 32, 'maximum': 2400, 'role': 'size', 'description': 'Number of vertices and order of the PSD matrix.'},
    {'name': 'target_mean_degree', 'type': 'integer', 'default': 22, 'minimum': 2, 'maximum': 30, 'role': 'difficulty', 'description': 'Target mean degree d, giving floor(n*d/2) undirected edges on n vertices.'}
]

DATA_FIELDS = {
    'vertices': 'vertices[i] is the unitless integer vertex identifier i in matrix row and column order, including isolated vertices.',
    'edges': 'edges[k] is the kth undirected edge in lexicographic order, given by two unitless vertex identifiers [i, j] with i < j. The list length is the edge count.'
}

SOLUTION_FIELDS = {
    'x': 'x[i][j] is entry X[i][j] of the dimensionless real symmetric positive semidefinite Gram matrix, the inner product of the labeling vectors for vertices[i] and vertices[j].'
}


def generate_data(seed: int, profile: dict) -> dict:
    """Sample a uniform fixed-edge-count graph. The matrix I/n is feasible for every sample."""
    n = int(profile['num_vertices'])
    degree = int(profile['target_mean_degree'])
    rng = random.Random(seed)
    vertices = list(range(n))
    edges = []
    edges_needed = n * degree // 2
    pairs_left = n * (n - 1) // 2
    for i, j in itertools.combinations(vertices, 2):
        if edges_needed == 0:
            break
        if rng.randrange(pairs_left) < edges_needed:
            edges.append([i, j])
            edges_needed -= 1
        pairs_left -= 1
    return {'vertices': vertices, 'edges': edges}


def build_model(data: dict) -> dict:
    n = len(data['vertices'])
    constraints = [{
        'name': 'trace',
        'terms': [[['X', i, i], 1.0] for i in range(n)],
        'lower': 1.0,
        'upper': 1.0
    }]
    for i, j in data['edges']:
        constraints.append({
            'name': f'edge_{i}_{j}',
            'terms': [[['X', i, j], 1.0]],
            'lower': 0.0,
            'upper': 0.0
        })
    objective_terms = [
        [['X', i, j], 1.0 if i == j else 2.0]
        for i in range(n) for j in range(i, n)
    ]
    return {
        'sense': 'maximize',
        'matrices': [{'name': 'X', 'size': n}],
        'scalars': [],
        'objective': {'constant': 0.0, 'terms': objective_terms},
        'constraints': constraints
    }
