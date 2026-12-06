import math
import numpy as np
from pyscipopt import Model, quicksum
from pyscipopt.recipes.nonlinear import set_nonlinear_objective


parameter_schema = [
    {'name': 'n_observations', 'type': 'integer', 'default': 442, 'minimum': 8, 'maximum': 3536, 'role': 'size'},
    {'name': 'n_predictors', 'type': 'integer', 'default': 96, 'minimum': 2, 'maximum': 768, 'role': 'size'},
    {'name': 'rho', 'type': 'number', 'default': 0.8, 'minimum': 0, 'maximum': 0.95, 'role': 'data'},
    {'name': 'sigma', 'type': 'number', 'default': 1, 'minimum': 0, 'maximum': 3, 'role': 'data'},
    {'name': 'bound_fraction', 'type': 'number', 'default': 0.4, 'minimum': 0, 'maximum': 1, 'role': 'difficulty'}
]

DATA_FIELDS = {
    'n_observations': 'Number of observations, counted in rows.',
    'n_predictors': 'Number of ordered predictors, counted in columns.',
    'design_matrix': 'X[i][j] is the standardized dimensionless measurement of predictor j for observation i. Each column has mean zero and Euclidean length one.',
    'response': 'response[i] is the centered outcome for observation i, in response units.',
    'l1_bound': 'Nonnegative budget for the sum of absolute fitted slopes, in response units per standardized predictor unit.',
    'innovations': 'innovations[i][j] is the independent dimensionless standard Gaussian innovation for observation i and predictor j.',
    'true_coefficients': 'true_coefficients[j] is the generating slope for predictor j, in response units per standardized predictor unit.',
    'noise_draws': 'noise_draws[i] is the independent dimensionless standard Gaussian outcome noise for observation i before scaling and centering.'
}

SOLUTION_FIELDS = {
    'beta_plus': 'beta_plus[j] is the nonnegative additive part of the fitted slope for predictor j, in response units per standardized predictor unit.',
    'beta_minus': 'beta_minus[j] is the nonnegative subtractive part of the fitted slope for predictor j, in response units per standardized predictor unit.',
    'beta': 'beta[j] is beta_plus[j] minus beta_minus[j], the fitted change in response per standardized unit of predictor j with other predictors held fixed.'
}


def generate_data(seed: int, profile: dict) -> dict:
    n = int(profile['n_observations'])
    p = int(profile['n_predictors'])
    rho = float(profile['rho'])
    sigma = float(profile['sigma'])
    fraction = float(profile['bound_fraction'])
    witness = {f'{part}_{j}': 0.0 for part in ('u', 'v') for j in range(1, p + 1)}
    rng = np.random.default_rng(seed)

    innovations = rng.standard_normal((n, p))
    X = innovations.copy()
    scale = math.sqrt(1.0 - rho * rho)
    for j in range(1, p):
        X[:, j] = rho * X[:, j - 1] + scale * innovations[:, j]

    constant = np.ptp(X, axis=0) == 0.0
    X -= X.mean(axis=0)
    X[:, constant] = 0.0
    X[0, constant] = 1.0
    X[1, constant] = -1.0
    X /= np.linalg.norm(X, axis=0)

    s = (p + 9) // 10
    support = rng.choice(p, size=s, replace=False)
    slopes = np.zeros(p)
    slopes[support] = math.sqrt(n / s) * rng.choice([-1.0, 1.0], size=s)
    noise = rng.standard_normal(n)
    y = X @ slopes + sigma * noise
    y -= y.mean()

    rcond = max(n, p) * np.finfo(float).eps
    least_squares = np.linalg.lstsq(X, y, rcond=rcond)[0]
    return {
        'n_observations': n,
        'n_predictors': p,
        'design_matrix': X.tolist(),
        'response': y.tolist(),
        'l1_bound': fraction * float(np.abs(least_squares).sum()),
        'innovations': innovations.tolist(),
        'true_coefficients': slopes.tolist(),
        'noise_draws': noise.tolist(),
        'feasibility_witness': witness
    }


def build_model(data: dict) -> Model:
    p = data['n_predictors']
    t = data['l1_bound']
    X = np.asarray(data['design_matrix'], dtype=float)
    y = np.asarray(data['response'], dtype=float)
    gram = X.T @ X
    corr = X.T @ y

    model = Model('lasso')
    u = [model.addVar(name=f'u_{j+1}', vtype='C', lb=0.0, ub=t) for j in range(p)]
    v = [model.addVar(name=f'v_{j+1}', vtype='C', lb=0.0, ub=t) for j in range(p)]
    model.addCons(quicksum(u[j] + v[j] for j in range(p)) <= t, name='budget')

    d = [u[j] - v[j] for j in range(p)]
    linear = quicksum(float(-2.0 * corr[j]) * d[j] for j in range(p))
    diagonal = quicksum(float(gram[j, j]) * d[j] * d[j] for j in range(p))
    cross = quicksum(float(2.0 * gram[j, k]) * d[j] * d[k]
                     for j in range(p) for k in range(j))
    objective = float(y @ y) + linear + diagonal + cross
    set_nonlinear_objective(model, objective, 'minimize')
    return model


def solution_from_model(data: dict, values: dict) -> dict:
    indices = range(1, data['n_predictors'] + 1)
    plus = [float(values[f'u_{j}']) for j in indices]
    minus = [float(values[f'v_{j}']) for j in indices]
    return {'beta_plus': plus, 'beta_minus': minus,
            'beta': [a - b for a, b in zip(plus, minus)]}


def model_from_solution(data: dict, solution: dict) -> dict:
    values = {}
    for j in range(data['n_predictors']):
        values[f'u_{j+1}'] = float(solution['beta_plus'][j])
        values[f'v_{j+1}'] = float(solution['beta_minus'][j])
    return values
