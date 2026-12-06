"""Multi-period trading QUBO with one-based variable names and zero-based list positions.

The supplied specification attributes the economic objective, squared budget penalty,
modified binary encoding and experimental cap H=K to Rosenberg et al. The factor
histories, asset characteristics, concentrated initial allocation and impact calibration
are synthetic. The general encoding rule and analytic penalty strength are inferred
choices specified for this instance family.
"""

import math
import random
from pyscipopt import Model, quicksum
from pyscipopt.recipes.nonlinear import set_nonlinear_objective


parameter_schema = [
    {'name': 'num_assets', 'type': 'integer', 'role': 'size', 'default': 6, 'minimum': 1, 'maximum': 50, 'description': 'Number of investable assets.'},
    {'name': 'num_steps', 'type': 'integer', 'role': 'size', 'default': 5, 'minimum': 1, 'maximum': 40, 'description': 'Number of investment periods.'},
    {'name': 'budget_units', 'type': 'integer', 'role': 'size', 'default': 7, 'minimum': 1, 'maximum': 56, 'description': 'Integer investment units available each period.'}
]

DATA_FIELDS = {
    'num_assets': 'Number of investable assets.',
    'num_steps': 'Number of investment periods following the initial portfolio.',
    'budget_units': 'Total investment units to allocate each period.',
    'holding_cap': 'Maximum investment units held in one asset in one period.',
    'forecast_returns': 'Expected one-period decimal return per investment unit, by asset then period.',
    'forecast_covariances': 'One-period return covariance in squared decimal-return units, by period then first asset then second asset.',
    'risk_aversion': 'Coefficient converting portfolio return variance to objective units before the factor of one half.',
    'transaction_cost_coefficients': 'Direct cost and temporary impact in objective units per squared investment unit traded, by asset then period.',
    'permanent_impact_coefficients': 'Permanent impact in objective units per squared investment unit, by asset then period.',
    'initial_holdings': 'Integer investment units held immediately before period one, by asset.',
    'bit_weights': 'Investment units contributed by each selected bit, in ascending weight order including duplicates.',
    'penalty_strength': 'Budget penalty in objective units per squared investment unit of deviation.',
    'assets': 'Records by asset with one-based sector ID sector, dimensionless market exposure beta, one-period residual decimal-return standard deviation residual_vol, and relative liquidity depth.',
    'market': 'Records by period with market-factor expected decimal return premium and decimal-return standard deviation vol.',
    'sectors': 'Records by sector then period with sector-factor expected decimal return premium and decimal-return standard deviation vol.'
}

SOLUTION_FIELDS = {
    'holding_bits': 'Binary selections by bit then asset then period. Each selected bit contributes its weight in investment units to that holding.'
}


def _bit_name(d, n, t):
    return f'x_{d + 1}_{n + 1}_{t + 1}'


def _bit_weights(cap):
    q = (cap + 1).bit_length() - 1
    weights = [1 << d for d in range(q)]
    remainder = cap - sum(weights)
    weights.extend(1 << d for d in range(remainder.bit_length()) if remainder & (1 << d))
    return sorted(weights)


def _factor_history(rng, steps, vol_low, vol_high):
    history = []
    premium = 0.0
    for _ in range(steps):
        premium = 0.5 * premium + rng.uniform(-0.010, 0.010)
        history.append({'premium': premium, 'vol': rng.uniform(vol_low, vol_high)})
    return history


def generate_data(seed: int, profile: dict) -> dict:
    rng = random.Random(seed)
    count = int(profile['num_assets'])
    steps = int(profile['num_steps'])
    budget = int(profile['budget_units'])
    cap = budget
    weights = _bit_weights(cap)
    initial = [0] * count
    initial[rng.randrange(count)] = budget
    # Selecting all weights decodes to cap, which equals the full budget.
    witness = {_bit_name(d, n, t): int(initial[n] == cap)
               for d in range(len(weights)) for n in range(count) for t in range(steps)}

    sector_count = min(4, count)
    assets = [{'sector': 1 + n % sector_count, 'beta': rng.uniform(0.7, 1.3),
               'residual_vol': rng.uniform(0.008, 0.025), 'depth': rng.uniform(0.5, 2.0)}
              for n in range(count)]
    market = _factor_history(rng, steps, 0.010, 0.025)
    sectors = [_factor_history(rng, steps, 0.008, 0.020) for _ in range(sector_count)]
    returns = [[a['beta'] * market[t]['premium'] + sectors[a['sector'] - 1][t]['premium']
                for t in range(steps)] for a in assets]
    covariances = []
    for t in range(steps):
        market_var = market[t]['vol'] ** 2
        matrix = []
        for n, a in enumerate(assets):
            sector_var = sectors[a['sector'] - 1][t]['vol'] ** 2
            row = [a['beta'] * b['beta'] * market_var
                   + (sector_var if a['sector'] == b['sector'] else 0.0)
                   for b in assets]
            row[n] += a['residual_vol'] ** 2
            matrix.append(row)
        covariances.append(matrix)

    costs = [[0.05 * math.sqrt(covariances[t][n][n]) / assets[n]['depth']
              for t in range(steps)] for n in range(count)]
    permanent = [[0.35 * cost for cost in row] for row in costs]
    gamma = 4.0
    # Each holding and each absolute trade is at most cap. The economic
    # objective spans at most twice this absolute bound over all bit choices.
    bound = sum(
        cap * sum(abs(row[t]) for row in returns)
        + cap ** 2 * (0.5 * gamma * sum(abs(v) for row in covariances[t] for v in row)
                      + sum(costs[n][t] + permanent[n][t] for n in range(count)))
        for t in range(steps)
    )
    return {'num_assets': count, 'num_steps': steps, 'budget_units': budget,
            'holding_cap': cap, 'forecast_returns': returns, 'forecast_covariances': covariances,
            'risk_aversion': gamma, 'transaction_cost_coefficients': costs,
            'permanent_impact_coefficients': permanent, 'initial_holdings': initial,
            'bit_weights': weights, 'penalty_strength': 2.0 * bound + 1.0,
            'assets': assets, 'market': market, 'sectors': sectors, 'feasibility_witness': witness}


def _period_objective(data, t, holdings, previous):
    budget = data['budget_units']
    penalty = data['penalty_strength']
    half_gamma = 0.5 * data['risk_aversion']
    covariance = data['forecast_covariances'][t]
    terms = [penalty * budget ** 2]
    for n, holding in enumerate(holdings):
        trade = holding - previous[n]
        terms.append(-(data['forecast_returns'][n][t] + 2.0 * penalty * budget) * holding
                     + data['transaction_cost_coefficients'][n][t] * trade * trade
                     - data['permanent_impact_coefficients'][n][t] * trade * holding)
        # Each ordered pair contributes to both the squared budget and covariance risk.
        terms.append(quicksum((penalty + half_gamma * covariance[n][m]) * holding * other
                              for m, other in enumerate(holdings)))
    return quicksum(terms)


def build_model(data: dict) -> Model:
    model = Model('TradingTrajectory')
    weights = data['bit_weights']
    periods = range(data['num_steps'])
    holdings = [[quicksum(weight * model.addVar(name=_bit_name(d, n, t), vtype='B', lb=0, ub=1)
                          for d, weight in enumerate(weights))
                 for n in range(data['num_assets'])] for t in periods]
    objective = quicksum(_period_objective(data, t, holdings[t],
                                           holdings[t - 1] if t else data['initial_holdings'])
                         for t in periods)
    set_nonlinear_objective(model, objective, 'minimize')
    return model


def solution_from_model(data, values) -> dict:
    return {'holding_bits': [[[values[_bit_name(d, n, t)] for t in range(data['num_steps'])]
                              for n in range(data['num_assets'])] for d in range(len(data['bit_weights']))]}


def model_from_solution(data, solution) -> dict:
    bits = solution['holding_bits']
    return {_bit_name(d, n, t): bits[d][n][t] for d in range(len(data['bit_weights']))
            for n in range(data['num_assets']) for t in range(data['num_steps'])}
