import math
import random
from pyscipopt import Model, quicksum
from pyscipopt.recipes.nonlinear import set_nonlinear_objective


parameter_schema = [
    {'name': 'n_assets', 'type': 'integer', 'default': 400, 'minimum': 16, 'maximum': 3200, 'role': 'size', 'description': 'Number of candidate issuers.'},
    {'name': 'max_assets', 'type': 'integer', 'default': 8, 'minimum': 6, 'maximum': 16, 'role': 'difficulty', 'description': 'Maximum number of selected issuers.'},
    {'name': 'risk_class', 'type': 'integer', 'default': 2, 'minimum': 1, 'maximum': 3, 'role': 'data', 'description': 'Issuer variance regime, increasing from 1 to 3.'}
]

DATA_FIELDS = {
    'n_assets': 'Number of distinct candidate assets. Asset i occupies position i-1 on every asset axis.',
    'expected_returns': 'Annual expected return per unit invested, in percentage points, in asset order.',
    'covariance_matrix': 'Covariances of annual asset returns in squared percentage points, with rows and columns both in asset order.',
    'min_buy_in': 'Minimum fraction of total wealth in each selected asset, in asset order.',
    'max_buy_in': 'Maximum fraction of total wealth in each selected asset, in asset order.',
    'minimum_return': 'Minimum expected annual portfolio return in percentage points.',
    'max_assets': 'Maximum number of assets the portfolio may select.',
    'extracted_diagonal': 'Diagonal variance extracted from each asset in squared percentage points, in asset order.',
    'asset_attributes': 'Records in asset order give sector_id (1 through 8), market_sensitivity and sector_sensitivity (unitless), issuer_volatility (annual baseline standard deviation in percentage points), issuer_return (issuer-specific expected annual return in percentage points), and liquidity (unitless score).',
    'risk_class': 'Issuer variance regime indexed from 1 through 3, with baseline variance multipliers of 0.5, 1 and 2 respectively.'
}

SOLUTION_FIELDS = {
    'holdings': 'Fraction of total wealth invested in each asset, in asset order.',
    'selected_assets': 'Binary selection indicators in asset order, with 1 denoting a selected asset.'
}


def generate_data(seed: int, profile: dict) -> dict:
    rng = random.Random(seed)
    n = int(profile['n_assets'])
    cap = int(profile['max_assets'])
    risk_class = int(profile['risk_class'])
    support = rng.sample(range(n), cap)
    selected = [0] * n
    for i in support:
        selected[i] = 1
    holdings = [z / cap for z in selected]

    sectors = [1 + i % 8 for i in range(n)]
    rng.shuffle(sectors)
    attributes = [{
        'sector_id': sector,
        'market_sensitivity': rng.uniform(0.65, 1.35),
        'sector_sensitivity': rng.uniform(0.6, 1.4),
        'issuer_volatility': rng.uniform(12.0, 24.0),
        'issuer_return': rng.uniform(-3.0, 3.0),
        'liquidity': rng.uniform(0.0, 1.0)
    } for sector in sectors]
    market = [r['market_sensitivity'] for r in attributes]
    sector_loading = [r['sector_sensitivity'] for r in attributes]
    returns = [2.0 + 5.0 * market[i] + 1.5 * sector_loading[i] + r['issuer_return']
               for i, r in enumerate(attributes)]
    multiplier = [0.5, 1.0, 2.0][risk_class - 1]
    issuer_variance = [multiplier * r['issuer_volatility'] ** 2 for r in attributes]
    covariance = [[0.0] * n for _ in range(n)]
    for i in range(n):
        covariance[i][i] = 81.0 * market[i] ** 2 + 49.0 * sector_loading[i] ** 2 + issuer_variance[i]
        for j in range(i):
            shared = 81.0 * market[i] * market[j]
            if sectors[i] == sectors[j]:
                shared = shared + 49.0 * sector_loading[i] * sector_loading[j]
            covariance[i][j] = covariance[j][i] = shared

    data = {
        'n_assets': n, 'max_assets': cap, 'risk_class': risk_class,
        'asset_attributes': attributes, 'expected_returns': returns,
        'min_buy_in': [0.05 - 0.03 * r['liquidity'] for r in attributes],
        'max_buy_in': [0.18 + 0.12 * r['liquidity'] for r in attributes],
        'minimum_return': math.fsum(returns[i] for i in support) / cap,
        'covariance_matrix': covariance,
        'extracted_diagonal': [variance / 2.0 for variance in issuer_variance]
    }
    data['feasibility_witness'] = model_from_solution(data, {'holdings': holdings, 'selected_assets': selected})
    return data


def build_model(data: dict) -> Model:
    model = Model('portfolio')
    assets = range(data['n_assets'])
    lower = data['min_buy_in']
    upper = data['max_buy_in']
    q = data['covariance_matrix']
    d = data['extracted_diagonal']
    x = [model.addVar(name=f'x_{i+1}', vtype='C', lb=0.0, ub=upper[i]) for i in assets]
    z = [model.addVar(name=f'z_{i+1}', vtype='B', lb=0, ub=1) for i in assets]
    a = [model.addVar(name=f'a_{i+1}', vtype='C', lb=0.0, ub=lower[i]) for i in assets]
    b = [model.addVar(name=f'b_{i+1}', vtype='C', lb=0.0, ub=upper[i]-lower[i]) for i in assets]

    model.addCons(quicksum(x) == 1.0, name='budget')
    model.addCons(quicksum(data['expected_returns'][i] * x[i] for i in assets) >= data['minimum_return'], name='returnfloor')
    model.addCons(quicksum(z) <= data['max_assets'], name='cardinality')
    for i in assets:
        model.addCons(x[i] == a[i] + b[i], name=f'split_{i+1}')
        model.addCons(a[i] >= lower[i] * z[i], name=f'activation_{i+1}')
        model.addCons(b[i] <= (upper[i] - lower[i]) * z[i], name=f'capacity_{i+1}')
        model.addCons(x[i] <= upper[i] * z[i], name=f'buycap_{i+1}')

    objective = quicksum(
        (q[i][i] - d[i]) * x[i] * x[i]
        + d[i] * (lower[i] * a[i] + 2.0 * lower[i] * b[i] + b[i] * b[i])
        for i in assets
    ) + quicksum(2.0 * q[i][j] * x[i] * x[j] for i in assets for j in range(i))
    set_nonlinear_objective(model, objective, 'minimize')
    return model


def solution_from_model(data: dict, values: dict) -> dict:
    labels = range(1, data['n_assets'] + 1)
    return {
        'holdings': [float(values[f'x_{label}']) for label in labels],
        'selected_assets': [int(round(values[f'z_{label}'])) for label in labels]
    }


def model_from_solution(data: dict, solution: dict) -> dict:
    values = {}
    for i in range(data['n_assets']):
        holding = solution['holdings'][i]
        selected = solution['selected_assets'][i]
        first = data['min_buy_in'][i] * selected
        values[f'x_{i+1}'] = holding
        values[f'z_{i+1}'] = selected
        values[f'a_{i+1}'] = first
        values[f'b_{i+1}'] = holding - first
    return values
