import math
import random


parameter_schema = [
    {'name': 'additional_side', 'type': 'integer', 'default': 5, 'minimum': 0, 'maximum': 40, 'role': 'size', 'description': 'Rows and columns added to a square side of 20.'},
    {'name': 'measurement_fraction', 'type': 'number', 'default': 0.72, 'minimum': 0.0, 'maximum': 1.0, 'role': 'difficulty', 'description': 'Fraction of the squared side used as the measurement count, rounded to nearest with ties upward.'},
    {'name': 'rank_fraction', 'type': 'number', 'default': 0.45, 'minimum': 0.0, 'maximum': 1.0, 'role': 'data', 'description': 'Fraction of the largest admissible rank, rounded to nearest with ties upward.'},
    {'name': 'measurement_mode', 'type': 'string', 'default': 'gaussian', 'minimum': None, 'maximum': None, 'role': 'data', 'description': 'Use gaussian for independent Gaussian sensing or entry for uniformly sampled positions.'}
]

DATA_FIELDS = {
    'num_rows': 'Number m of rows of the unknown matrix, in rows.',
    'num_cols': 'Number n of columns of the unknown matrix, in columns.',
    'measurement_count': 'Number p of scalar observations.',
    'measurement_coefficients': 'Dimensionless operator rows in measurement order. Gaussian row k stores A[k][c] for c = i + m*j with zero-based row i and column j. Entry row k stores [c] with unit coefficient and zeros elsewhere.',
    'observations': 'b[k] is the noiseless observation for measurement k, in synthetic measurement units.',
    'measurement_mode': 'Categorical sensing ensemble, gaussian or entry.',
    'available_entries': 'One-based [row, column] of each sampled entry in measurement order, or an empty list for Gaussian sensing.',
    'reference_rank': 'Planted rank r, counted in nonzero singular values.',
    'reference_matrix': 'Y0[i][j] is the synthetic ground truth at row i and column j, in matrix-entry units.',
    'left_factor': 'L[i][a] is the loading of row i on component a, in square-root matrix-entry units.',
    'right_factor': 'R[j][a] is the loading of column j on component a, in square-root matrix-entry units.'
}

SOLUTION_FIELDS = {
    'recovered_matrix': 'X[i][j] = Z[i][m+j] for row i and column j, in matrix-entry units.',
    'row_trace_matrix': 'W1[i][h] = Z[i][h] for row indices i and h, in matrix-entry units.',
    'column_trace_matrix': 'W2[j][l] = Z[m+j][m+l] for column indices j and l, in matrix-entry units.'
}


def generate_data(seed: int, profile: dict) -> dict:
    rng = random.Random(seed)
    n = 20 + int(profile['additional_side'])
    width = n * n
    p = math.floor(width * float(profile['measurement_fraction']) + 0.5)
    h = max(s for s in range(n + 1) if s * (2 * n - s) <= p)
    rank = math.floor(h * float(profile['rank_fraction']) + 0.5)
    mode = profile['measurement_mode']

    left = [[rng.gauss(0.0, 1.0) for _ in range(rank)] for _ in range(n)]
    right = [[rng.gauss(0.0, 1.0) for _ in range(rank)] for _ in range(n)]
    reference = [[math.fsum(x * y for x, y in zip(lrow, rrow)) for rrow in right] for lrow in left]
    vector = [reference[i][j] for j in range(n) for i in range(n)]

    coefficients = []
    available = []
    observations = []
    if mode == 'gaussian':
        if p > 0:
            sigma = 1.0 / math.sqrt(p)
            for _ in range(p):
                row = [rng.gauss(0.0, sigma) for _ in range(width)]
                coefficients.append(row)
                observations.append(math.fsum(a * x for a, x in zip(row, vector)))
    elif mode == 'entry':
        for c in rng.sample(range(width), p):
            coefficients.append([c])
            available.append([1 + c % n, 1 + c // n])
            observations.append(vector[c])
    else:
        raise ValueError('measurement_mode must be gaussian or entry')

    return {
        'num_rows': n, 'num_cols': n, 'measurement_count': p,
        'measurement_coefficients': coefficients, 'observations': observations,
        'measurement_mode': mode, 'available_entries': available,
        'reference_rank': rank, 'reference_matrix': reference,
        'left_factor': left, 'right_factor': right
    }


def build_model(data: dict) -> dict:
    m = data['num_rows']
    n = data['num_cols']
    order = m + n
    refs = [['Z', i, m + j] for j in range(n) for i in range(m)]
    constraints = []
    for k in range(data['measurement_count']):
        row = data['measurement_coefficients'][k]
        if data['measurement_mode'] == 'entry':
            terms = [[refs[row[0]], 1.0]]
        else:
            terms = [[ref, a] for ref, a in zip(refs, row)]
        b = data['observations'][k]
        constraints.append({'name': f'meas_{k}', 'terms': terms, 'lower': b, 'upper': b})

    return {
        'sense': 'minimize',
        'matrices': [{'name': 'Z', 'size': order}],
        'scalars': [],
        'objective': {'constant': 0.0, 'terms': [[['Z', i, i], 0.5] for i in range(order)]},
        'constraints': constraints
    }
