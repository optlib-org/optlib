import itertools
import random


parameter_schema = [
    {'name': 'edge_count', 'type': 'integer', 'default': 23, 'minimum': 3, 'maximum': 456,
     'role': 'size', 'description': 'Number of unordered edges in the generated graph.'}
]

DATA_FIELDS = {
    'vertex_count': 'Dimensionless number n of vertices, including isolates, labeled 1 through n.',
    'edges': 'edges[k] is the kth unitless unordered pair [i,j] in lexicographic order, with i < j. Each pair sets both adjacency entries to 1. All remaining entries are 0.',
    'relaxation_order': 'Dimensionless moment relaxation order, fixed at 2, with moments through degree 4.'
}

SOLUTION_FIELDS = {
    'moments': 'moments[k] is the unitless moment of the kth monomial through degree 4, ordered by degree then lexicographically by its sorted vertex labels with repetition. Its value is the first row-major upper-triangular entry of X whose row and column monomials multiply to that monomial. X uses the same ordering through degree 2.'
}


def generate_data(seed: int, profile: dict) -> dict:
    m = int(profile['edge_count'])
    n = 1
    while 57 * n * (n - 1) < 272 * m:
        n += 1
    # Evaluation at the uniform simplex point gives feasible moments of every degree.
    witness = {'simplex_point': [1.0 / n] * n}
    pairs = [[i, j] for i in range(1, n + 1) for j in range(i + 1, n + 1)]
    edges = sorted(random.Random(seed).sample(pairs, m))
    return {'vertex_count': n, 'edges': edges, 'relaxation_order': 2,
            'feasibility_witness': witness}


def _basis(vertices, order):
    return [list(labels) for degree in range(order + 1)
            for labels in itertools.combinations_with_replacement(vertices, degree)]


def _key(labels):
    return '_'.join(map(str, sorted(labels)))


def _row(name, terms, lower, upper):
    return {'name': name, 'terms': terms, 'lower': lower, 'upper': upper}


def build_model(data: dict) -> dict:
    vertices = range(1, data['vertex_count'] + 1)
    order = data['relaxation_order']
    basis = _basis(vertices, order)
    local_basis = _basis(vertices, order - 1)
    matrices = [{'name': 'X', 'size': len(basis)}]
    rows = []
    moments = {}

    for b, left in enumerate(basis):
        for c in range(b, len(basis)):
            key = _key(left + basis[c])
            entry = ['X', b, c]
            if key in moments:
                terms = [[entry, 1.0], [moments[key], -1.0]]
                rows.append(_row(f'moment_{b}_{c}', terms, 0.0, 0.0))
            else:
                moments[key] = entry
    rows.append(_row('normalize', [[moments[_key([])], 1.0]], 1.0, 1.0))

    for i in vertices:
        name = f'H_{i}'
        matrices.append({'name': name, 'size': len(local_basis)})
        for b, left in enumerate(local_basis):
            for c in range(b, len(local_basis)):
                ref = moments[_key([i] + left + local_basis[c])]
                terms = [[[name, b, c], 1.0], [ref, -1.0]]
                rows.append(_row(f'local_{i}_{b}_{c}', terms, 0.0, 0.0))

    for k, delta in enumerate(basis):
        residual = [[moments[_key(delta + [i])], 1.0] for i in vertices]
        residual.append([moments[_key(delta)], -1.0])
        rows.append(_row(f'mass_pos_{k}', residual, 0.0, None))
        opposite = [[ref, -coef] for ref, coef in residual]
        rows.append(_row(f'mass_neg_{k}', opposite, 0.0, None))

    objective = [[moments[_key([i, i])], 1.0] for i in vertices]
    objective.extend([moments[_key(edge)], 2.0] for edge in data['edges'])
    return {'sense': 'minimize', 'matrices': matrices, 'scalars': [],
            'objective': {'constant': 0.0, 'terms': objective}, 'constraints': rows}
