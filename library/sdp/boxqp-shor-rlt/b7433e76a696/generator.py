"""Shor SDP relaxation with full pairwise McCormick inequalities for BoxQP.

The supplied problem definition specifies the symmetric Q, unit box, PSD lift,
and McCormick bounds. The task requests maximization with explicit slacks.
The LS suffix interpretation is inferred and does not affect the equations.
The coefficients are synthetic. Support is sampled uniformly at fixed size
among upper-triangular positions, including the diagonal, with ties rounded up.
Selected values are independent uniform nonzero integers from -50 to 50.
Each linear coefficient is independently uniform on all integers from -50 to 50.
Seed 1 identifies a synthetic draw under this recipe.
"""

import random


parameter_schema = [
    {'name': 'n', 'type': 'integer', 'default': 28, 'minimum': 4, 'maximum': 480, 'role': 'size', 'description': 'Number of continuous unit-box coordinates.'},
    {'name': 'density_percent', 'type': 'integer', 'default': 20, 'minimum': 1, 'maximum': 100, 'role': 'data', 'description': 'Target percentage of nonzero upper-triangular coefficients of Q, including the diagonal.'}
]

DATA_FIELDS = {
    'n': 'Count of dimensionless box coordinates indexed from 1 through n. Index 0 is reserved for normalization.',
    'quadratic_coefficients': 'Entry [i-1][j-1] is Q_ij in objective units for coordinates i and j. Both triangles of the symmetric matrix are stored.',
    'linear_coefficients': 'Entry [i-1] is c_i in objective units for box coordinate i.'
}

SOLUTION_FIELDS = {
    'moment_matrix': 'Y is the dimensionless PSD moment matrix of order n+1. Y[0,0] is the normalization, Y[0,i] is x_i, and Y[i,j] is X_ij for i,j >= 1.',
    'nonnegativity_slacks': 'Scalar a_i_j is the dimensionless nonnegative value X_ij for 1 <= i <= j <= n.',
    'upper_bound_slacks': 'Scalar b_i_j is the dimensionless nonnegative difference x_i - X_ij for each ordered pair 1 <= i,j <= n.',
    'lower_bound_slacks': 'Scalar d_i_j is the dimensionless nonnegative value 1 - x_i - x_j + X_ij for 1 <= i <= j <= n.'
}


def generate_data(seed: int, profile: dict) -> dict:
    '''Fix the origin as a feasible point. Its lift has only Y[0,0] = 1 nonzero.'''
    n = int(profile['n'])
    density = int(profile['density_percent'])
    rng = random.Random(seed)
    positions = [[i, j] for i in range(n) for j in range(i, n)]
    count = (density * len(positions) + 50) // 100
    q = [[0] * n for _ in range(n)]
    for i, j in rng.sample(positions, count):
        value = rng.randint(-50, 49)
        if value >= 0:
            value += 1
        q[i][j] = q[j][i] = value
    c = [rng.randint(-50, 50) for _ in range(n)]
    return {'n': n, 'quadratic_coefficients': q, 'linear_coefficients': c}


def build_model(data: dict) -> dict:
    n = data['n']
    q = data['quadratic_coefficients']
    c = data['linear_coefficients']
    objective = []
    scalars = []
    rows = [{'name': 'norm_0', 'terms': [[['Y', 0, 0], 1.0]], 'lower': 1.0, 'upper': 1.0}]

    def add_slack_row(family, prefix, i, j, terms, rhs):
        suffix = f'_{i}_{j}'
        slack = prefix + suffix
        scalars.append({'name': slack, 'lower': 0.0, 'upper': None})
        terms.append([slack, -1.0])
        rows.append({'name': family + suffix, 'terms': terms, 'lower': rhs, 'upper': rhs})

    for i in range(1, n + 1):
        xi = ['Y', 0, i]
        if c[i - 1]:
            objective.append([xi, float(c[i - 1])])
        for j in range(i, n + 1):
            xj = ['Y', 0, j]
            product = ['Y', i, j]
            coefficient = float(q[i - 1][j - 1])
            if i == j:
                coefficient *= 0.5
            if coefficient:
                objective.append([product, coefficient])

            add_slack_row('nonneg', 'a', i, j, [[product, 1.0]], 0.0)
            add_slack_row('upper', 'b', i, j, [[xi, 1.0], [product, -1.0]], 0.0)
            if i == j:
                lower_terms = [[product, 1.0], [xi, -2.0]]
            else:
                add_slack_row('upper', 'b', j, i, [[xj, 1.0], [product, -1.0]], 0.0)
                lower_terms = [[product, 1.0], [xi, -1.0], [xj, -1.0]]
            add_slack_row('lower', 'd', i, j, lower_terms, -1.0)

    return {
        'sense': 'maximize',
        'matrices': [{'name': 'Y', 'size': n + 1}],
        'scalars': scalars,
        'objective': {'constant': 0.0, 'terms': objective},
        'constraints': rows
    }
