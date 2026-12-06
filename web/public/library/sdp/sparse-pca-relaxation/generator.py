import random


parameter_schema = [
    {'name': 'n', 'type': 'integer', 'default': 64, 'minimum': 2, 'maximum': 512, 'role': 'size', 'description': 'Number of observed variables. Order ten gives the Section 6.3 experiment.'},
    {'name': 'budget_level', 'type': 'integer', 'default': 5, 'minimum': 1, 'maximum': 10, 'role': 'difficulty', 'description': 'Ordered sparsity budget setting. At order ten it equals k.'}
]

DATA_FIELDS = {
    'n': 'Number of observed variables, a count in their shared zero-based order.',
    'covariance_matrix': 'covariance_matrix[i][j] is the covariance of observed variables i and j, in the product of their measurement units.',
    'k': 'Dimensionless integer budget on loading cardinality in the vector problem and on the sum of absolute matrix entries in the relaxation.',
    'U': 'U[r][i] is the background coefficient for factor r and observed variable i, in the measurement units of variable i per unit-variance factor. Both indices start at zero.',
    'v': 'v[i] is the fixed dimensionless spike loading of observed variable i in the shared variable order.'
}

SOLUTION_FIELDS = {
    'component_matrix': 'X[i][j] is the dimensionless relaxed product of loadings for observed variables i and j. The full symmetric matrix uses the covariance matrix order.'
}


def generate_data(seed: int, profile: dict) -> dict:
    n = int(profile['n'])
    level = int(profile['budget_level'])
    if n == 10:
        k = level
    else:
        low, high = (2, n // 4) if n >= 8 else (1, n)
        k = low + (level - 1) * (high - low) // 9

    v = [int(i < 10 and i % 2 == 0) for i in range(n)]
    rng = random.Random(seed)
    U = [[rng.random() for i in range(n)] for r in range(n)]
    columns = [[row[i] for row in U] for i in range(n)]
    covariance = [[0.0] * n for i in range(n)]
    for i, column in enumerate(columns):
        for j in range(i, n):
            gram = sum(a * b for a, b in zip(column, columns[j]))
            value = gram + 15.0 * v[i] * v[j]
            covariance[i][j] = covariance[j][i] = value
    return {'n': n, 'covariance_matrix': covariance, 'k': k, 'U': U, 'v': v}


def _row(name, terms, lower, upper):
    return {'name': name, 'terms': terms, 'lower': lower, 'upper': upper}


def build_model(data: dict) -> dict:
    n = data['n']
    covariance = data['covariance_matrix']
    trace = [[['X', i, i], 1.0] for i in range(n)]
    constraints = [_row('trace', trace, 1.0, 1.0)]
    objective = []
    scalars = []
    budget = []
    for i in range(n):
        objective.append([['X', i, i], float(covariance[i][i])])
        for j in range(i + 1, n):
            entry = ['X', i, j]
            t = f't_{i}_{j}'
            objective.append([entry, 2.0 * covariance[i][j]])
            scalars.append({'name': t, 'lower': 0.0, 'upper': None})
            constraints.append(_row(f'abs_pos_{i}_{j}', [[t, 1.0], [entry, -1.0]], 0.0, None))
            constraints.append(_row(f'abs_neg_{i}_{j}', [[t, 1.0], [entry, 1.0]], 0.0, None))
            budget.append([t, 2.0])
    constraints.append(_row('budget', budget, None, float(data['k'] - 1)))
    return {
        'sense': 'maximize',
        'matrices': [{'name': 'X', 'size': n}],
        'scalars': scalars,
        'objective': {'constant': 0.0, 'terms': objective},
        'constraints': constraints
    }
