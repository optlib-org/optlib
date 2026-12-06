import itertools
import random


parameter_schema = [
    {'name': 'n', 'type': 'integer', 'default': 9, 'minimum': 4, 'maximum': 136, 'role': 'size', 'description': 'Number of labeled knapsack items. Select 17 for the benchmark dimensions.'},
    {'name': 'capacity_fraction', 'type': 'number', 'default': 0.6, 'minimum': 0.25, 'maximum': 0.85, 'role': 'difficulty', 'description': 'Fraction of total weight used for capacity, rounded half up with a 50-unit floor.'}
]

DATA_FIELDS = {
    'n': 'Number of items, labeled 1 through n.',
    'profits': 'Integer profit units per monomial, in increasing item-pair order (i,j) for 1 <= i <= j <= n. A diagonal gives the singleton profit and an off-diagonal gives the total additional profit for selecting both items.',
    'weights': 'Positive integer weights in knapsack weight units, with the weight of item i at position i-1.',
    'capacity': 'Maximum total selected weight in knapsack weight units.'
}

SOLUTION_FIELDS = {
    'moments': 'Dimensionless nonconstant moment values in scalar declaration order, first by degree 1 through 4 and then lexicographically by sorted item labels. In y_1_1_3 the exponent of item 1 is two and that of item 3 is one. The constant moment is fixed at one.'
}


def _sample_weights(rng, n, total):
    # counts[k][s] counts labeled completions of weight s using k items.
    counts = [[1] + [0] * total]
    for k in range(1, n + 1):
        previous = counts[-1]
        row = [0] * (total + 1)
        window = 0
        for s in range(1, min(total, 50 * k) + 1):
            window += previous[s - 1]
            if s > 50:
                window -= previous[s - 51]
            row[s] = window
        counts.append(row)

    # Each bounded weight vector with this total has exactly one rank.
    rank = rng.randrange(counts[n][total])
    remaining = total
    weights = []
    for k in range(n - 1, -1, -1):
        low = max(1, remaining - 50 * k)
        high = min(50, remaining - k)
        for weight in range(low, high + 1):
            completions = counts[k][remaining - weight]
            if rank < completions:
                weights.append(weight)
                remaining -= weight
                break
            rank -= completions
    return weights


def generate_data(seed: int, profile: dict) -> dict:
    '''Generate synthetic inputs fitted to the supplied benchmark totals. The empty packing is feasible for every draw.'''
    n = int(profile['n'])
    fraction = float(profile['capacity_fraction'])
    rng = random.Random(seed)
    total = (376 * n + 8) // 17
    weights = _sample_weights(rng, n, total)
    pair_count = n * (n + 1) // 2
    active_count = (80 * pair_count + 76) // 153
    profits = [0] * pair_count
    for position in rng.sample(range(pair_count), active_count):
        profits[position] = rng.randint(1, 100)

    # Round the decimal capacity target half up, including exact half ties.
    whole, _, digits = str(fraction).partition('.')
    numerator = int(whole + digits)
    denominator = 10 ** len(digits)
    capacity = max(50, (2 * total * numerator + denominator) // (2 * denominator))
    return {'n': n, 'profits': profits, 'weights': weights, 'capacity': capacity}


def _moment(items):
    return 'y_' + '_'.join(str(i) for i in sorted(items))


def _basis_pairs(basis):
    for a, left in enumerate(basis):
        for b in range(a, len(basis)):
            yield a, b, left + basis[b]


def _row(name, terms, lower, upper):
    return {'name': name, 'terms': terms, 'lower': lower, 'upper': upper}


def build_model(data: dict) -> dict:
    n = data['n']
    items = range(1, n + 1)
    weights = data['weights']
    capacity = float(data['capacity'])
    pairs = list(itertools.combinations_with_replacement(items, 2))
    basis1 = [()] + [(i,) for i in items]
    basis2 = basis1 + pairs
    matrices = [{'name': 'M', 'size': len(basis2)}, {'name': 'K', 'size': len(basis1)}]
    scalars = [
        {'name': _moment(monomial), 'lower': None, 'upper': None}
        for degree in range(1, 5)
        for monomial in itertools.combinations_with_replacement(items, degree)
    ]
    objective = [[_moment(pair), float(profit)] for pair, profit in zip(pairs, data['profits']) if profit]
    constraints = []
    for a, b, base in _basis_pairs(basis2):
        terms = [[['M', a, b], 1.0]]
        rhs = 0.0 if base else 1.0
        if base:
            terms.append([_moment(base), -1.0])
        constraints.append(_row(f'mom_{a}_{b}', terms, rhs, rhs))

    for a, b, base in _basis_pairs(basis1):
        terms = [[['K', a, b], 1.0]]
        rhs = 0.0 if base else capacity
        if base:
            terms.append([_moment(base), -capacity])
        for i, weight in enumerate(weights, 1):
            linear = _moment(base + (i,))
            square = _moment(base + (i, i))
            terms.append([linear, float(weight)])
            constraints.append(_row(f'binpos_{i}_{a}_{b}', [[square, 1.0], [linear, -1.0]], 0.0, None))
            constraints.append(_row(f'binneg_{i}_{a}_{b}', [[square, -1.0], [linear, 1.0]], 0.0, None))
        constraints.append(_row(f'cap_{a}_{b}', terms, rhs, rhs))

    return {'sense': 'maximize', 'matrices': matrices, 'scalars': scalars,
            'objective': {'constant': 0.0, 'terms': objective}, 'constraints': constraints}
