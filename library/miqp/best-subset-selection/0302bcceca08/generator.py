import math
import numpy as np
from pyscipopt import Model, quicksum
from pyscipopt.recipes.nonlinear import set_nonlinear_objective


parameter_schema = [
    {'name': 'p', 'type': 'integer', 'default': 100, 'minimum': 10, 'maximum': 800, 'role': 'size', 'description': 'Number of candidate features.'},
    {'name': 'extra_observations', 'type': 'integer', 'default': 400, 'minimum': 8, 'maximum': 3200, 'role': 'size', 'description': 'Number of observations in excess of the feature count.'},
    {'name': 'k', 'type': 'integer', 'default': 10, 'minimum': 0, 'maximum': 10, 'role': 'difficulty', 'description': 'Maximum number of selected features.'},
    {'name': 'rho', 'type': 'number', 'default': 0.9, 'minimum': 0, 'maximum': 0.95, 'role': 'data', 'description': 'Population correlation of adjacent raw features.'},
    {'name': 'ten_active', 'type': 'boolean', 'default': True, 'minimum': False, 'maximum': True, 'role': 'data', 'description': 'Use ten active generating coefficients when true and five when false.'},
    {'name': 'snr', 'type': 'number', 'default': 2.18, 'minimum': 1, 'maximum': 10, 'role': 'data', 'description': 'Ratio of signal variance to error variance.'}
]

DATA_FIELDS = {
    'n': 'Number of observations, counted by row of x, xi and y.',
    'p': 'Number of candidate features, counted by column of x and xi.',
    'xi': 'xi[i][j] is the dimensionless raw Gaussian measurement of feature j for observation i.',
    'x': 'x[i][j] is the dimensionless standardized measurement of feature j for observation i. Each column has zero mean and unit Euclidean norm.',
    'y': 'y[i] is the observed response for observation i, in response units.',
    'k': 'Maximum number of features that may be selected, in features.',
    'big_m': 'Common absolute coefficient bound derived from x and y, in response units per standardized feature unit.',
    'rho': 'Dimensionless population correlation between adjacent raw features.',
    'k0': 'Number of features with nonzero generating coefficients, in features.',
    'true_beta': 'true_beta[j] is the generating coefficient for feature j, in response units per standardized feature unit.',
    'snr': 'Dimensionless ratio of the variance of the signal across observed rows to the Gaussian error variance.'
}

SOLUTION_FIELDS = {
    'beta': 'beta[j] is the fitted coefficient of feature j, in response units per standardized feature unit.',
    'z': 'z[j] is the binary selection indicator for feature j. A one consumes one feature of budget even when beta[j] is zero.'
}


def generate_data(seed: int, profile: dict) -> dict:
    p = int(profile['p'])
    n = p + int(profile['extra_observations'])
    k = int(profile['k'])
    rho = float(profile['rho'])
    snr = float(profile['snr'])
    k0 = 10 if profile['ten_active'] else 5
    witness = {f'{family}_{j}': 0 for family in ('beta', 'z', 'h') for j in range(p)}

    rng = np.random.default_rng(seed)
    raw = rng.standard_normal((n, p))
    innovation_sd = math.sqrt(1.0 - rho * rho)
    for j in range(1, p):
        raw[:, j] = rho * raw[:, j - 1] + innovation_sd * raw[:, j]
    centered = raw - raw.mean(axis=0)
    x = centered / np.linalg.norm(centered, axis=0)

    true_beta = [0.0] * p
    intervals = k0 - 1
    for t in range(k0):
        j = (2 * t * (p - 1) + intervals) // (2 * intervals)
        true_beta[j] = 1.0
    signal = x @ true_beta
    error_sd = math.sqrt(float(np.var(signal)) / snr)
    y = signal + rng.normal(0.0, error_sd, n)
    smallest = float(np.linalg.svd(x, compute_uv=False)[-1])
    big_m = math.nextafter(float(np.linalg.norm(y)) / smallest, math.inf)

    return {
        'n': n, 'p': p, 'xi': raw.tolist(), 'x': x.tolist(), 'y': y.tolist(),
        'k': k, 'big_m': big_m, 'rho': rho, 'k0': k0, 'true_beta': true_beta,
        'snr': snr, 'feasibility_witness': witness
    }


def build_model(data: dict) -> Model:
    model = Model('BestSubset')
    features = range(data['p'])
    k = data['k']
    bound = data['big_m']
    x = np.asarray(data['x'], dtype=float)
    y = np.asarray(data['y'], dtype=float)
    gram = x.T @ x
    cross = x.T @ y

    beta = [model.addVar(name=f'beta_{j}', vtype='C', lb=-bound, ub=bound) for j in features]
    z = [model.addVar(name=f'z_{j}', vtype='B', lb=0, ub=1) for j in features]
    model.addCons(quicksum(z) <= k, name='budget')
    h = []
    for j in features:
        largest = sorted(abs(value) for value in gram[j])[::-1][:k]
        limit = bound * math.fsum(largest)
        h.append(model.addVar(name=f'h_{j}', vtype='C', lb=-limit, ub=limit))
        model.addCons(beta[j] >= -bound * z[j], name=f'lowerlink_{j}')
        model.addCons(beta[j] <= bound * z[j], name=f'upperlink_{j}')
        projection = quicksum(float(gram[j, ell]) * beta[ell] for ell in features)
        model.addCons(h[j] == projection, name=f'projection_{j}')

    loss = quicksum(0.5 * beta[j] * h[j] - float(cross[j]) * beta[j] for j in features) + 0.5 * float(y @ y)
    set_nonlinear_objective(model, loss, 'minimize')
    return model


def solution_from_model(data: dict, values: dict) -> dict:
    features = range(data['p'])
    return {
        'beta': [float(values[f'beta_{j}']) for j in features],
        'z': [int(round(values[f'z_{j}'])) for j in features]
    }


def model_from_solution(data: dict, solution: dict) -> dict:
    x = np.asarray(data['x'], dtype=float)
    beta = solution['beta']
    h = x.T @ (x @ beta)
    values = {}
    for j in range(data['p']):
        values[f'beta_{j}'] = float(beta[j])
        values[f'z_{j}'] = solution['z'][j]
        values[f'h_{j}'] = float(h[j])
    return values
