import math
import random


parameter_schema = [
    {'name': 'density_coordinate_budget', 'type': 'integer', 'default': 484, 'minimum': 4, 'maximum': 4096, 'role': 'size', 'description': 'The integer square root of this real-coordinate budget gives the complex Hilbert-space dimension.'},
    {'name': 'alternative_states', 'type': 'integer', 'default': 2, 'minimum': 1, 'maximum': 19, 'role': 'size', 'description': 'Number of preparation labels in addition to the first label.'},
    {'name': 'pure_states', 'type': 'boolean', 'default': False, 'minimum': None, 'maximum': None, 'role': 'data', 'description': 'Select one-column pure preparations, including the published example when n=2 and m=3. False selects square mixed-state factors.'}
]

DATA_FIELDS = {
    'n': 'Scalar count of complex basis coordinates in the common Hilbert space before real embedding.',
    'm': 'Scalar count of prepared-state labels and corresponding measurement outcomes.',
    'density_operators': 'density_operators[i][a][b] is the dimensionless [real, imaginary] entry in row a and column b of the density operator for state i.',
    'prior_probabilities': 'prior_probabilities[i] is the dimensionless probability of preparing state i, in density-operator order.',
    'preparation_factors': 'preparation_factors[i][a][k] is the dimensionless [real, imaginary] amplitude at basis coordinate a in column k of the factor for state i, with one column for pure states and n for mixed states.',
    'prior_weights': 'prior_weights[i] is the positive dimensionless preparation weight of state i before normalization.'
}

SOLUTION_FIELDS = {
    'measurement_operators': 'measurement_operators[i][a][b] is the dimensionless [real, imaginary] entry of the measurement for declared state i, decoded as [P_i[a,b], P_i[b,n+a]] using matrix symmetry.'
}


def _density(factor):
    rows = [[complex(re, im) for re, im in row] for row in factor]
    n = len(rows)
    diagonal = [sum(z.real*z.real + z.imag*z.imag for z in row) for row in rows]
    trace = math.fsum(diagonal)
    density = [[None] * n for _ in range(n)]
    for a in range(n):
        density[a][a] = [diagonal[a] / trace, 0.0]
        for b in range(a + 1, n):
            entry = sum(x * y.conjugate() for x, y in zip(rows[a], rows[b])) / trace
            density[a][b] = [entry.real, entry.imag]
            density[b][a] = [entry.real, -entry.imag]
    return density


def generate_data(seed: int, profile: dict) -> dict:
    n = math.isqrt(int(profile['density_coordinate_budget']))
    m = 1 + int(profile['alternative_states'])
    pure = profile['pure_states']
    if pure and n == 2 and m == 3:
        s = 1.0 / math.sqrt(2.0)
        factors = [[[[x, 0.0]] for x in v] for v in [[1.0, 0.0], [s, s], [0.0, 1.0]]]
        weights = [0.1, 0.6, 0.3]
    else:
        rng = random.Random(seed)
        columns = 1 if pure else n
        sigma = math.sqrt(0.5)
        factors = []
        for _ in range(m):
            factor = [[[rng.gauss(0.0, sigma), rng.gauss(0.0, sigma)]
                       for k in range(columns)] for a in range(n)]
            if not any(re or im for row in factor for re, im in row):
                for k in range(columns):
                    factor[k][k] = [1.0, 0.0]
            factors.append(factor)
        weights = [rng.uniform(1.0, 6.0) for _ in range(m)]
    total = math.fsum(weights)
    return {'n': n, 'm': m, 'density_operators': [_density(g) for g in factors],
            'prior_probabilities': [w / total for w in weights],
            'preparation_factors': factors, 'prior_weights': weights}


def _term(block, row, col, coefficient=1.0):
    return [[block, row, col], coefficient]


def _equality(name, terms, rhs=0.0):
    return {'name': name, 'terms': terms, 'lower': rhs, 'upper': rhs}


def build_model(data: dict) -> dict:
    n = data['n']
    blocks = [f'P_{i}' for i in range(data['m'])]
    constraints = []
    objective = []
    for i, block in enumerate(blocks):
        rho = data['density_operators'][i]
        prior = data['prior_probabilities'][i]
        for a in range(n):
            constraints.append(_equality(f'imagdiag_{i}_{a}', [_term(block, a, n+a)]))
            for b in range(a, n):
                constraints.append(_equality(f'real_{i}_{a}_{b}', [
                    _term(block, a, b), _term(block, n+a, n+b, -1.0)]))
                re, im = rho[a][b]
                real_coef = prior * re * (0.5 if a == b else 1.0)
                if real_coef:
                    objective.extend([_term(block, a, b, real_coef),
                                      _term(block, n+a, n+b, real_coef)])
                if a < b:
                    constraints.append(_equality(f'imagskew_{i}_{a}_{b}', [
                        _term(block, a, n+b), _term(block, b, n+a)]))
                    if im:
                        objective.extend([_term(block, a, n+b, -prior * im),
                                          _term(block, b, n+a, prior * im)])
    for a in range(n):
        for b in range(a, n):
            constraints.append(_equality(f'sumreal_{a}_{b}',
                [_term(block, a, b) for block in blocks], float(a == b)))
            if a < b:
                constraints.append(_equality(f'sumimag_{a}_{b}',
                    [_term(block, a, n+b) for block in blocks]))
    return {'sense': 'maximize', 'matrices': [{'name': block, 'size': 2*n} for block in blocks],
            'scalars': [], 'objective': {'constant': 0.0, 'terms': objective},
            'constraints': constraints}
