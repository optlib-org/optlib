import random


parameter_schema = [
    {'name': 'num_vertices', 'type': 'integer', 'default': 1000,
     'minimum': 100, 'maximum': 16000, 'role': 'size',
     'description': 'Number of labeled graph vertices, including isolated vertices.'}
]

DATA_FIELDS = {
    'num_vertices': 'Number of vertices, including isolated vertices, with labels from 1 through num_vertices.',
    'num_edges': 'Number of undirected edges, counting each endpoint pair once.',
    'edges': 'edges[k] is the pair of vertex labels [i, j] for edge k, with i < j and pairs in lexicographic order.',
    'edge_weights': 'edge_weights[k] is the weight of edges[k] in cut-weight units, common to both orientations.',
    'adjacency_matrix': 'adjacency_matrix[i-1] lists [j, weight] for neighbors of vertex label i in increasing label order, with weights in cut-weight units and omitted entries equal to zero.'
}

SOLUTION_FIELDS = {
    'gram_matrix': 'X[i-1,j-1] is the dimensionless inner product of the unit vectors for vertex labels i and j in the real symmetric PSD Gram matrix.'
}


def generate_data(seed: int, profile: dict) -> dict:
    """Sample a uniform fixed-size edge set with unit weights and 0.05% target matrix density."""
    n = int(profile['num_vertices'])
    rng = random.Random(seed)
    pair_count = n * (n - 1) // 2
    # Each edge fills two of the n squared matrix positions. Round half ties upward.
    m = (n * n + 2000) // 4000

    # Floyd's algorithm selects a uniform subset in exactly m iterations.
    ranks = set()
    for last in range(pair_count - m, pair_count):
        draw = rng.randrange(last + 1)
        ranks.add(last if draw in ranks else draw)

    edges = []
    i = 1
    row_start = 0
    for rank in sorted(ranks):
        while rank >= row_start + (n - i):
            row_start += n - i
            i += 1
        j = i + 1 + (rank - row_start)
        edges.append([i, j])

    weights = [1.0] * m
    adjacency = [[] for _ in range(n)]
    for (i, j), weight in zip(edges, weights):
        adjacency[i - 1].append([j, weight])
        adjacency[j - 1].append([i, weight])

    return {'num_vertices': n, 'num_edges': len(edges), 'edges': edges,
            'edge_weights': weights, 'adjacency_matrix': adjacency}


def build_model(data: dict) -> dict:
    """Build the quarter-Laplacian SDP. The identity matrix is feasible for every graph."""
    n = data['num_vertices']
    degrees = [0.0] * n
    terms = []
    for (i, j), weight in zip(data['edges'], data['edge_weights']):
        a, b = i - 1, j - 1
        degrees[a] += weight
        degrees[b] += weight
        if weight != 0.0:
            terms.append([['X', a, b], -0.5 * weight])

    constraints = []
    for a, degree in enumerate(degrees):
        if degree != 0.0:
            terms.append([['X', a, a], 0.25 * degree])
        constraints.append({'name': f'diag_{a + 1}', 'terms': [[['X', a, a], 1.0]],
                            'lower': 1.0, 'upper': 1.0})

    return {'sense': 'maximize', 'matrices': [{'name': 'X', 'size': n}],
            'scalars': [], 'objective': {'constant': 0.0, 'terms': terms},
            'constraints': constraints}
