import math
import random


parameter_schema = [
    {'name': 'polynomial_term_budget', 'type': 'integer', 'default': 2007, 'minimum': 11, 'maximum': 24318, 'role': 'size', 'description': 'Capacity for all monomials through degree nine and the pure tenth powers.'},
    {'name': 'coefficient_radius', 'type': 'integer', 'default': 1, 'minimum': 1, 'maximum': 3, 'role': 'data', 'description': 'Inclusive radius of the uniform synthetic integer coefficient distribution.'},
    {'name': 'power_sum', 'type': 'boolean', 'default': False, 'minimum': False, 'maximum': True, 'role': 'data', 'description': 'Select the deterministic sum of five squared power-sum residuals.'}
]

DATA_FIELDS = {
    'num_variables': 'Dimensionless count n of real indeterminates, in coordinate order x_1 through x_n.',
    'polynomial_exponents': 'Entry [t][i] is the dimensionless exponent of x_(i+1) in nonzero term t, ordered by increasing total degree and then ascending lexicographic order.',
    'polynomial_coefficients': 'Entry [t] is the dimensionless coefficient of expanded term t in polynomial_exponents. Every omitted monomial has coefficient zero.'
}

SOLUTION_FIELDS = {
    'gram_matrix': 'Q[j][k] is the dimensionless PSD Gram entry for basis monomials j and k, indexed from zero in increasing total degree and then ascending lexicographic order, with total and coordinate degrees capped at half the corresponding polynomial degrees rounded down.',
    'gamma_positive': 'Nonnegative dimensionless scalar added to the certified lower bound.',
    'gamma_negative': 'Nonnegative dimensionless scalar subtracted from the certified lower bound.'
}


def _fixed_degree(n, degree):
    if n == 1:
        yield [degree]
        return
    for first in range(degree + 1):
        for tail in _fixed_degree(n - 1, degree - first):
            yield [first] + tail


def _pure(n, coordinate, degree):
    exponent = [0] * n
    exponent[coordinate] = degree
    return exponent


def _coef_name(exponent):
    return 'coef_' + '_'.join(map(str, exponent))


def _power_sum_terms(n):
    collected = {}
    for k in range(1, 6):
        residual = [[[0] * n, n * 2**k]]
        residual.extend([_pure(n, i, k), -1] for i in range(n))
        for a, ca in residual:
            for b, cb in residual:
                exponent = [x + y for x, y in zip(a, b)]
                term = collected.setdefault(_coef_name(exponent), [exponent, 0])
                term[1] += ca * cb
    return [term for term in collected.values() if term[1] != 0]


def generate_data(seed: int, profile: dict) -> dict:
    budget = int(profile['polynomial_term_budget'])
    radius = int(profile['coefficient_radius'])
    power_sum = profile['power_sum']
    n = 1
    while math.comb(n + 10, 9) + n + 1 <= budget:
        n += 1

    if power_sum:
        terms = _power_sum_terms(n)
    else:
        rng = random.Random(seed)
        terms = []
        for degree in range(10):
            for exponent in _fixed_degree(n, degree):
                coefficient = rng.randint(-radius, radius)
                if coefficient != 0:
                    terms.append([exponent, coefficient])
        terms.extend([_pure(n, i, 10), 1] for i in range(n))
    terms.sort(key=lambda term: (sum(term[0]), term[0]))
    return {
        'num_variables': n,
        'polynomial_exponents': [term[0] for term in terms],
        'polynomial_coefficients': [term[1] for term in terms]
    }


def build_model(data: dict) -> dict:
    n = data['num_variables']
    support = data['polynomial_exponents']
    half_degree = max(map(sum, support), default=0) // 2
    caps = [max((a[i] for a in support), default=0) // 2 for i in range(n)]
    basis = [a for degree in range(half_degree + 1)
             for a in _fixed_degree(n, degree)
             if all(x <= cap for x, cap in zip(a, caps))]

    rows = {}
    for exponent, coefficient in zip(support, data['polynomial_coefficients']):
        name = _coef_name(exponent)
        rhs = float(coefficient)
        rows[name] = {'name': name, 'terms': [], 'lower': rhs, 'upper': rhs}
    for j, a in enumerate(basis):
        for k in range(j, len(basis)):
            name = _coef_name(x + y for x, y in zip(a, basis[k]))
            if name not in rows:
                rows[name] = {'name': name, 'terms': [], 'lower': 0.0, 'upper': 0.0}
            weight = 1.0 if j == k else 2.0
            rows[name]['terms'].append([['Q', j, k], weight])

    gamma = [['gamma_positive', 1.0], ['gamma_negative', -1.0]]
    rows[_coef_name([0] * n)]['terms'].extend([term.copy() for term in gamma])
    return {
        'sense': 'maximize',
        'matrices': [{'name': 'Q', 'size': len(basis)}],
        'scalars': [{'name': name, 'lower': 0.0, 'upper': None} for name, _ in gamma],
        'objective': {'constant': 0.0, 'terms': gamma},
        'constraints': list(rows.values())
    }
