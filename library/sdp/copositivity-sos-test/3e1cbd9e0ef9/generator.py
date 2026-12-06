import itertools
import math


parameter_schema = [
    {'name': 'additional_indeterminates', 'type': 'integer', 'default': 2, 'minimum': 0, 'maximum': 16, 'role': 'size', 'description': 'Number of indeterminates added to the base order of eight.'},
    {'name': 'checkerboard', 'type': 'boolean', 'default': False, 'minimum': False, 'maximum': True, 'role': 'data', 'description': 'Select alternating Hilbert entry signs when true and ordinary Hilbert entries when false.'}
]

DATA_FIELDS = {
    'n': 'Count of indeterminates, also the number of rows and columns of M.',
    'matrix_entries': 'matrix_entries[i-1][j-1] is the dimensionless entry of M at row i and column j, with both indices from 1 through n.'
}

SOLUTION_FIELDS = {
    'gram_matrix': 'Q[p][q] is a dimensionless entry of the symmetric PSD cubic Gram matrix. Both axes use zero-based positions in the lexicographic list of triples 1 <= a <= b <= c <= n representing x_a x_b x_c.'
}


def generate_data(seed: int, profile: dict) -> dict:
    n = 8 + int(profile['additional_indeterminates'])
    checkerboard = profile['checkerboard']
    matrix = [[0.0] * n for _ in range(n)]
    for i in range(n):
        for j in range(i, n):
            sign = -1.0 if checkerboard and (i + j) % 2 else 1.0
            value = sign / (i + j + 1)
            matrix[i][j] = value
            matrix[j][i] = value
    return {'n': n, 'matrix_entries': matrix}


def build_model(data: dict) -> dict:
    n = data['n']
    matrix = data['matrix_entries']
    coordinates = range(1, n + 1)
    basis = list(itertools.combinations_with_replacement(coordinates, 3))

    # Each ordered (k,i,j) contributes M_ij to the product of three squares.
    contributions = {}
    for k in coordinates:
        for i in coordinates:
            for j in coordinates:
                monomial = tuple(sorted((k, k, i, i, j, j)))
                contributions.setdefault(monomial, []).append(matrix[i - 1][j - 1])

    rows = {}
    for monomial in itertools.combinations_with_replacement(coordinates, 6):
        target = math.fsum(contributions.get(monomial, ()))
        rows[monomial] = {
            'name': 'coef_' + '_'.join(map(str, monomial)),
            'terms': [], 'lower': target, 'upper': target
        }

    for p, left in enumerate(basis):
        for q in range(p, len(basis)):
            monomial = tuple(sorted(left + basis[q]))
            weight = 1.0 if p == q else 2.0
            rows[monomial]['terms'].append([['Q', p, q], weight])

    return {
        'sense': 'minimize',
        'matrices': [{'name': 'Q', 'size': len(basis)}],
        'scalars': [],
        'objective': {'constant': 0.0, 'terms': []},
        'constraints': list(rows.values())
    }
