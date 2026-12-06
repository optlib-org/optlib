import math
import random
from pyscipopt import Model, quicksum
from pyscipopt.recipes.nonlinear import set_nonlinear_objective


parameter_schema = [
    {'name': 'num_factors', 'type': 'integer', 'default': 224, 'minimum': 1, 'maximum': 256, 'role': 'size', 'description': 'Number of common risk factors, with 100 assets per factor.'}
]

DATA_FIELDS = {
    'num_assets': 'Number of investable assets. List position 0 corresponds to asset 1.',
    'num_factors': 'Number of standardized common risk factors. List position 0 corresponds to factor 1.',
    'expected_returns': 'Expected fractional return over the investment period for each asset in asset order.',
    'factor_loadings': 'Rows index assets and columns index factors. Each entry is fractional return exposure per standardized unit of the factor.',
    'asset_specific_risk': 'Asset-specific variance over the investment period in squared fractional-return units, in asset order.',
    'risk_aversion': 'Positive risk-aversion coefficient in inverse fractional-return units.'
}

SOLUTION_FIELDS = {
    'asset_weights': 'Nonnegative fractions of initial capital invested in each asset, in asset order, summing to one.'
}


def generate_data(seed: int, profile: dict) -> dict:
    rng = random.Random(seed)
    k = int(profile['num_factors'])
    n = 100 * k
    witness = {f'x_{i + 1}': float(i == 0) for i in range(n)}
    remaining = n * k
    needed = remaining // 2
    loadings = []
    # Sample a uniform support of exactly half the asset-factor positions.
    for i in range(n):
        row = [0.0] * k
        for j in range(k):
            if rng.randrange(remaining) < needed:
                draw = rng.gauss(0.0, 1.0)
                row[j] = draw if draw != 0.0 else 2.0 ** -53
                needed -= 1
            remaining -= 1
        loadings.append(row)
    witness.update({f'y_{j + 1}': value for j, value in enumerate(loadings[0])})
    upper_variance = math.sqrt(k)
    variances = [rng.uniform(0.0, upper_variance) for i in range(n)]
    returns = [rng.gauss(0.0, 1.0) for i in range(n)]
    return {
        'num_assets': n,
        'num_factors': k,
        'expected_returns': returns,
        'factor_loadings': loadings,
        'asset_specific_risk': variances,
        'risk_aversion': 1.0,
        'feasibility_witness': witness
    }


def build_model(data: dict) -> Model:
    model = Model('portfolio')
    n = data['num_assets']
    k = data['num_factors']
    loadings = data['factor_loadings']
    variances = data['asset_specific_risk']
    returns = data['expected_returns']
    gamma = data['risk_aversion']
    x = [model.addVar(name=f'x_{i + 1}', vtype='C', lb=0.0, ub=1.0) for i in range(n)]
    model.addCons(quicksum(x) == 1.0, name='budget')
    y = []
    for j in range(k):
        column = [row[j] for row in loadings]
        exposure = model.addVar(name=f'y_{j + 1}', vtype='C', lb=min(column), ub=max(column))
        y.append(exposure)
        terms = [value * x[i] for i, value in enumerate(column) if value != 0.0]
        rhs = quicksum(terms) if terms else 0.0
        model.addCons(exposure == rhs, name=f'exposure_{j + 1}')
    specific_variance = quicksum(variances[i] * x[i] * x[i] for i in range(n))
    factor_variance = quicksum(exposure * exposure for exposure in y)
    scaled_return = quicksum((returns[i] / gamma) * x[i] for i in range(n))
    set_nonlinear_objective(model, specific_variance + factor_variance - scaled_return, 'minimize')
    return model


def solution_from_model(data: dict, values: dict) -> dict:
    n = data['num_assets']
    weights = [float(values[f'x_{i + 1}']) for i in range(n)]
    tolerance = 1e-6
    if any(not math.isfinite(w) or w < -tolerance or w > 1.0 + tolerance for w in weights):
        raise ValueError('Asset weight exceeds the numerical tolerance for its bounds.')
    total = math.fsum(weights)
    if min(weights) >= 0.0 and total == 1.0:
        return {'asset_weights': weights}
    # Small errors at individual bounds can accumulate across the portfolio.
    if abs(total - 1.0) > n * tolerance:
        raise ValueError('Portfolio budget residual exceeds the aggregate numerical tolerance.')

    # The Euclidean simplex projection has weights max(w - threshold, 0).
    ordered = sorted(weights, reverse=True)
    prefix = ordered[0]
    threshold = prefix - 1.0
    for count, weight in enumerate(ordered[1:], start=2):
        if weight <= threshold:
            break
        prefix += weight
        threshold = (prefix - 1.0) / count
    projected = [max(0.0, w - threshold) for w in weights]
    # Absorb the final floating-point residual in the largest holding.
    largest = weights.index(ordered[0])
    projected[largest] = 1.0 - math.fsum(w for i, w in enumerate(projected) if i != largest)
    return {'asset_weights': projected}


def model_from_solution(data: dict, solution: dict) -> dict:
    weights = solution['asset_weights']
    loadings = data['factor_loadings']
    n = data['num_assets']
    values = {f'x_{i + 1}': weights[i] for i in range(n)}
    for j in range(data['num_factors']):
        values[f'y_{j + 1}'] = math.fsum(weights[i] * loadings[i][j] for i in range(n))
    return values
