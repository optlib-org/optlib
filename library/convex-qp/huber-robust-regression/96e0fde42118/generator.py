import math
import numpy as np
from pyscipopt import Model, quicksum
from pyscipopt.recipes.nonlinear import set_nonlinear_objective


parameter_schema = [
    {'name': 'num_features', 'type': 'integer', 'default': 48, 'minimum': 1, 'maximum': 3000, 'role': 'size', 'description': 'Number of fitted features, with 100 observations per feature.'}
]

DATA_FIELDS = {
    'num_features': 'Number n of features and fitted coefficients, indexed from 1 to n.',
    'm': 'Number of observations, indexed from 1 to m.',
    'a': 'Row a[i-1] contains sorted [j, value] pairs for observation i and one-based feature j, in units of feature j. Omitted entries are zero.',
    'b': 'Observed response b[i-1] for observation i, in response units.',
    'threshold_m': 'Huber transition threshold M for the absolute residual, in response units.',
    'v': 'Synthetic generating coefficient v[j-1] for feature j, in response units per unit of feature j.',
    'observation_noise': 'Additive noise observation_noise[i-1] in the response of observation i, in response units.'
}

SOLUTION_FIELDS = {
    'coefficients': 'Fitted coefficients in feature order, in response units per unit of the corresponding feature.',
    'quadratic_residual': 'Signed quadratically penalized residual components in observation order, in response units.',
    'positive_excess': 'Nonnegative residual components added to the quadratic components in observation order, in response units.',
    'negative_excess': 'Nonnegative residual components subtracted from the quadratic components in observation order, in response units.'
}


def generate_data(seed: int, profile: dict) -> dict:
    rng = np.random.default_rng(seed)
    n = int(profile['num_features'])
    m = 100 * n
    remaining = 15 * n * n
    feature_ids = list(range(1, n + 1))
    a = []
    for i in range(m):
        positions = (m - i) * n
        # Count the selected positions in this row conditional on the remaining support.
        count = int(rng.hypergeometric(remaining, positions - remaining, n))
        remaining -= count
        columns = rng.choice(n, size=count, replace=False)
        columns.sort()
        weights = rng.standard_normal(count).tolist()
        row = [[feature_ids[j], w if w != 0.0 else math.ulp(0.0)]
               for j, w in zip(columns.tolist(), weights)]
        a.append(row)

    v = rng.normal(0.0, 1.0 / math.sqrt(n), size=n).tolist()
    noise = [float(rng.normal(0.0, 0.5) if rng.random() < 0.95 else rng.uniform(0.0, 10.0))
             for _ in range(m)]
    b = [sum(weight * v[j - 1] for j, weight in row) + noise[i]
         for i, row in enumerate(a)]
    witness = {f'x_{j}': 0.0 for j in feature_ids}
    for i, response in enumerate(b, start=1):
        witness[f'u_{i}'] = -response
        witness[f'r_{i}'] = 0.0
        witness[f's_{i}'] = 0.0
    return {'num_features': n, 'm': m, 'a': a, 'b': b, 'threshold_m': 1.0,
            'v': v, 'observation_noise': noise, 'feasibility_witness': witness}


def build_model(data: dict) -> Model:
    model = Model('Huber')
    n, m = data['num_features'], data['m']
    x = [model.addVar(name=f'x_{j}', vtype='C', lb=None, ub=None) for j in range(1, n + 1)]
    u = [model.addVar(name=f'u_{i}', vtype='C', lb=None, ub=None) for i in range(1, m + 1)]
    r = [model.addVar(name=f'r_{i}', vtype='C', lb=0.0, ub=None) for i in range(1, m + 1)]
    s = [model.addVar(name=f's_{i}', vtype='C', lb=0.0, ub=None) for i in range(1, m + 1)]
    for i, row in enumerate(data['a']):
        terms = [-u[i], -r[i], s[i]]
        terms.extend(weight * x[j - 1] for j, weight in row)
        model.addCons(quicksum(terms) == data['b'][i], name=f'balance_{i + 1}')
    slope = 2.0 * data['threshold_m']
    objective = quicksum(u[i] * u[i] + slope * (r[i] + s[i]) for i in range(m))
    set_nonlinear_objective(model, objective, 'minimize')
    return model


def _solution_vectors(data):
    m = data['m']
    return [('coefficients', 'x', data['num_features']), ('quadratic_residual', 'u', m),
            ('positive_excess', 'r', m), ('negative_excess', 's', m)]


def solution_from_model(data, values) -> dict:
    return {field: [float(values[f'{prefix}_{i}']) for i in range(1, count + 1)]
            for field, prefix, count in _solution_vectors(data)}


def model_from_solution(data, solution) -> dict:
    return {f'{prefix}_{i}': float(solution[field][i - 1])
            for field, prefix, count in _solution_vectors(data)
            for i in range(1, count + 1)}
