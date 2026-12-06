import itertools
import random


parameter_schema = [
    {'name': 'variable_quartets', 'type': 'integer', 'default': 250,
     'minimum': 1, 'maximum': 2000, 'role': 'size',
     'description': 'Number of groups of four polynomial variables. The reference dimension uses 1250 groups.'}
]

DATA_FIELDS = {
    'n_dim': 'Number of dimensionless real polynomial variables, a positive multiple of four.',
    'variables': 'variables[t-1] is the original one-based SparsePOP ID of dimensionless indeterminate x_t.',
    'i': 'i[j-1] is the one-based starting variable ID of chain contribution j, in increasing chain order.',
    'coef': 'coef[j-1][r] is the dimensionless coefficient of local row r of contribution j. For consecutive variables a,b,c,d its rows are a², ab, b², c², cd, d², b⁴, b³c, b²c², bc³, c⁴, a⁴, a³d, a²d², ad³, d⁴.',
    'obj_poly': 'Collected dimensionless unperturbed coefficients keyed by comma-separated original variable IDs in numeric ascending order, repeated by exponent. Missing keys have coefficient zero.',
    'p': 'p[t-1] is the dimensionless linear perturbation coefficient of x_t in original variable order.',
    'relaxation_order': 'Dimensionless maximum total degree of a clique basis monomial, fixed at two.',
    'cliques': 'cliques[k-1] lists the three original variable IDs of maximal clique k in chordal extension order.',
    'supports': 'supports[k-1][r][h] is the dimensionless exponent of cliques[k-1][h] in basis monomial r of clique k, with r and h zero-based.'
}

SOLUTION_FIELDS = {
    'gram_matrices': 'Q_k is the dimensionless symmetric PSD Gram matrix for one-based clique k. Its zero-based rows and columns follow supports[k-1].'
}

LOCAL_OFFSETS = [
    [0, 0], [0, 1], [1, 1], [2, 2], [2, 3], [3, 3],
    [1, 1, 1, 1], [1, 1, 1, 2], [1, 1, 2, 2], [1, 2, 2, 2], [2, 2, 2, 2],
    [0, 0, 0, 0], [0, 0, 0, 3], [0, 0, 3, 3], [0, 3, 3, 3], [3, 3, 3, 3]
]
LOCAL_COEF = [1, 20, 100, 5, -10, 5, 1, -2, 4, -8, 16, 10, -100, 1000, -10000, 100000]


def _monomial_key(ids):
    return ','.join(str(v) for v in sorted(ids))


def _maximal_cliques(variables, obj_poly):
    order = []
    for start in range(0, len(variables), 4):
        a, b, c, d = variables[start:start + 4]
        order.extend([a, b, d, c])
    position = [0] * len(order)
    for k, variable in enumerate(order):
        position[variable - 1] = k

    # Store each correlative edge at its earlier endpoint in the extension order.
    later = [[] for _ in order]
    for key in obj_poly:
        vertices = sorted({position[int(v) - 1] for v in key.split(',')})
        for left, right in itertools.combinations(vertices, 2):
            if right not in later[left]:
                later[left].append(right)

    # Fill all edges at distances one and two. The final pair lies in the last triple.
    for k, neighbors in enumerate(later):
        for j in range(k + 1, min(k + 3, len(order))):
            if j not in neighbors:
                neighbors.append(j)
    return [[order[k]] + [order[j] for j in sorted(later[k])]
            for k in range(len(order) - 2)]


def generate_data(seed: int, profile: dict) -> dict:
    n = 4 * int(profile['variable_quartets'])
    variables = list(range(1, n + 1))
    rng = random.Random(seed)
    p = [rng.randint(-999999, 999999) * 1e-11 for _ in variables]
    starts = list(range(1, n - 2, 2))
    coef = [LOCAL_COEF.copy() for _ in starts]
    obj_poly = {}
    for start, row in zip(starts, coef):
        for offsets, value in zip(LOCAL_OFFSETS, row):
            key = _monomial_key(start + offset for offset in offsets)
            obj_poly[key] = obj_poly.get(key, 0) + value

    cliques = _maximal_cliques(variables, obj_poly)
    relaxation_order = 2
    basis = [[indices.count(h) for h in range(3)]
             for degree in range(relaxation_order + 1)
             for indices in itertools.combinations_with_replacement(range(3), degree)]
    return {
        'n_dim': n, 'variables': variables, 'i': starts, 'coef': coef,
        'obj_poly': obj_poly, 'p': p, 'relaxation_order': relaxation_order,
        'cliques': cliques, 'supports': [[row.copy() for row in basis] for _ in cliques]
    }


def build_model(data: dict) -> dict:
    target = data['obj_poly'].copy()
    for variable, value in zip(data['variables'], data['p']):
        key = str(variable)
        target[key] = target.get(key, 0.0) + value

    terms = {key: [] for key in target}
    matrices = []
    objective = []
    for k, clique in enumerate(data['cliques']):
        name = f'Q_{k + 1}'
        basis = []
        for exponents in data['supports'][k]:
            basis.append([v for v, power in zip(clique, exponents) for _ in range(power)])
        matrices.append({'name': name, 'size': len(basis)})
        objective.append([[name, 0, 0], -1.0])
        for r, left in enumerate(basis):
            for s in range(r, len(basis)):
                product = left + basis[s]
                if product:
                    key = _monomial_key(product)
                    weight = 1.0 if r == s else 2.0
                    terms.setdefault(key, []).append([[name, r, s], weight])

    constraints = []
    for key, entries in terms.items():
        value = float(target.get(key, 0.0))
        constraints.append({'name': 'coef_' + key.replace(',', '_'),
                            'terms': entries, 'lower': value, 'upper': value})
    return {'sense': 'maximize', 'matrices': matrices, 'scalars': [],
            'objective': {'constant': 0.0, 'terms': objective}, 'constraints': constraints}
