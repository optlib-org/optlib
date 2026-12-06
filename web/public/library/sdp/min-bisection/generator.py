import bisect
import itertools
import random


parameter_schema = [
    {'name': 'vertices_per_side', 'type': 'integer', 'default': 400,
     'minimum': 8, 'maximum': 3500, 'role': 'size',
     'description': 'Number of vertices on each side of an integral bisection.'}
]

DATA_FIELDS = {
    'num_vertices': 'Total vertex count n, including isolated vertices, with labels 1 through n.',
    'num_edges': 'Number of undirected edges, counting each unordered endpoint pair once.',
    'edge_weights': 'Lexicographically ordered triples [i, j, w] with 1 <= i < j <= n. Each w gives A[i,j] and A[j,i] in cut-weight units. Omitted entries are zero.'
}

SOLUTION_FIELDS = {
    'vertex_gram_matrix': 'X[i-1][j-1] is the dimensionless inner product for vertex labels i and j in the real symmetric PSD Gram matrix of order n and unrestricted rank.'
}


def generate_data(seed: int, profile: dict) -> dict:
    half = int(profile['vertices_per_side'])
    left = range(1, half + 1)
    right = range(half + 1, 2 * half + 1)
    n = len(left) + len(right)
    m = (17148 * n + 3500) // 7000
    pair_count = n * (n - 1) // 2
    rng = random.Random(seed)

    # Floyd's algorithm adds exactly one distinct pair rank per draw.
    ranks = set()
    for last in range(pair_count - m, pair_count):
        draw = rng.randrange(last + 1)
        ranks.add(last if draw in ranks else draw)

    # starts[a] is the first rank with smaller endpoint label a + 1.
    starts = [a * (2 * n - a - 1) // 2 for a in range(n - 1)]
    edges = []
    for rank in sorted(ranks):
        a = bisect.bisect_right(starts, rank) - 1
        edges.append([a + 1, a + 2 + (rank - starts[a]), 1.0])
    return {'num_vertices': n, 'num_edges': m, 'edge_weights': edges}


def build_model(data: dict) -> dict:
    n = data['num_vertices']
    degree = [0.0] * n
    objective = []
    for i, j, weight in data['edge_weights']:
        a, b = i - 1, j - 1
        degree[a] += weight
        degree[b] += weight
        objective.append([['X', a, b], -0.5 * weight])

    constraints = []
    for a, weighted_degree in enumerate(degree):
        if weighted_degree != 0.0:
            objective.append([['X', a, a], 0.25 * weighted_degree])
        constraints.append({'name': f'diag_{a + 1}', 'terms': [[['X', a, a], 1.0]],
                            'lower': 1.0, 'upper': 1.0})

    balance = [[['X', a, b], 1.0 if a == b else 2.0]
               for a, b in itertools.combinations_with_replacement(range(n), 2)]
    constraints.append({'name': 'balance', 'terms': balance, 'lower': 0.0, 'upper': 0.0})
    return {'sense': 'minimize', 'matrices': [{'name': 'X', 'size': n}], 'scalars': [],
            'objective': {'constant': 0.0, 'terms': objective}, 'constraints': constraints}
