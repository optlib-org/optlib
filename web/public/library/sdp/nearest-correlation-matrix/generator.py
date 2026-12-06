import math
import random
import numpy as np


parameter_schema = [{'name': 'num_stocks', 'type': 'integer', 'default': 40, 'minimum': 10, 'maximum': 1399, 'role': 'size', 'description': 'Number of stocks in the return panel and order of the correlation matrix.'}]

DATA_FIELDS = {
    'num_stocks': 'Number of stocks, equal to the common row and column count of A, W and X.',
    'target_matrix': 'A[i][j] is the dimensionless pairwise-complete sample correlation of stocks i and j, in stock order on both axes.',
    'weight_matrix': 'W[i][j] is the dimensionless positive definite weight in stock order on both axes. Generated diagonal entries are observed fractions of the trading history and off-diagonal entries are zero.',
    'stocks': 'stocks[i] gives the zero-based sector index and first_day of stock i. first_day is the zero-based first trading day with an observed return.',
    'market_returns': 'market_returns[d] is the market factor return on trading day d, in decimal daily return units.',
    'sector_returns': 'sector_returns[s][d] is the sector-specific factor return for sector s on trading day d, in decimal daily return units.',
    'stock_shocks': 'stock_shocks[i][k] is the idiosyncratic return of stock i on trading day first_day[i]+k, in decimal daily return units.',
    'observed_returns': 'observed_returns[i][k] is the total observed return of stock i on trading day first_day[i]+k, in decimal daily return units.'
}

SOLUTION_FIELDS = {
    'correlation_matrix': 'X[i][j] is the fitted dimensionless correlation of stocks i and j in input stock order. The distinct upper off-diagonal entries are its free coordinates.'
}


def _fill_correlations(target, observed, indices, days):
    panel = np.array([observed[i][-days:] for i in indices], dtype=float)
    panel -= panel.mean(axis=1, keepdims=True)
    panel /= np.linalg.norm(panel, axis=1, keepdims=True)
    gram = np.clip(panel @ panel.T, -1.0, 1.0)
    for p, i in enumerate(indices):
        target[i][i] = 1.0
        for q in range(p):
            j = indices[q]
            target[i][j] = target[j][i] = float(gram[p, q])


def generate_data(seed: int, profile: dict) -> dict:
    n = int(profile['num_stocks'])
    rng = random.Random(seed)
    short_days = 1 + max(4, round(30 * n / 1399))
    days = 1 + max(8, round(124 * n / 1399))
    sector_count = min(8, n // 2)
    stocks = [{'sector': 0, 'first_day': 0} for _ in range(n)]
    order = list(range(n))
    rng.shuffle(order)
    for position, i in enumerate(order):
        stocks[i]['sector'] = position % sector_count
    for i in rng.sample(range(n), n // 3):
        stocks[i]['first_day'] = days - short_days

    market_sd = 0.02 * math.sqrt(0.22)
    sector_sd = 0.02 * math.sqrt(0.16)
    stock_sd = 0.02 * math.sqrt(0.62)
    market = [rng.gauss(0.0, market_sd) for _ in range(days)]
    sectors = [[rng.gauss(0.0, sector_sd) for _ in range(days)] for _ in range(sector_count)]
    shocks = []
    observed = []
    weight = [[0.0] * n for _ in range(n)]
    for i, stock in enumerate(stocks):
        start = stock['first_day']
        sector = sectors[stock['sector']]
        noise = [rng.gauss(0.0, stock_sd) for _ in range(start, days)]
        returns = [market[d] + sector[d] + noise[d - start] for d in range(start, days)]
        k = days - short_days - start
        if returns[k] == returns[k + 1]:
            noise[k + 1] += 0.0001
            d = start + k + 1
            returns[k + 1] = market[d] + sector[d] + noise[k + 1]
        shocks.append(noise)
        observed.append(returns)
        weight[i][i] = len(returns) / days

    target = [[0.0] * n for _ in range(n)]
    _fill_correlations(target, observed, range(n), short_days)
    # Only pairs of established stocks share the full trading history.
    established = [i for i in range(n) if stocks[i]['first_day'] == 0]
    _fill_correlations(target, observed, established, days)
    return {'num_stocks': n, 'target_matrix': target, 'weight_matrix': weight,
            'stocks': stocks, 'market_returns': market, 'sector_returns': sectors,
            'stock_shocks': shocks, 'observed_returns': observed}


def _equality(name, terms, value):
    return {'name': name, 'terms': terms, 'lower': value, 'upper': value}


def build_model(data: dict) -> dict:
    n = data['num_stocks']
    target = data['target_matrix']
    weight = data['weight_matrix']
    diagonal = all(weight[i][j] == 0.0 for i in range(n) for j in range(i + 1, n))
    if diagonal:
        reciprocals = [1.0 / weight[i][i] for i in range(n)]
    else:
        inverse = np.linalg.inv(np.asarray(weight, dtype=float))
        inverse = 0.5 * inverse + 0.5 * inverse.T

    rows = []
    budget = [['t', -1.0]]
    for i in range(n):
        rows.append(_equality(f'unit_{i}', [[['X', i, i], 1.0]], 1.0))
        for j in range(i, n):
            if diagonal:
                coefficient = reciprocals[i] if i == j else 0.0
            else:
                coefficient = float(inverse[i, j])
            terms = [[['S', i, j], 1.0]]
            if coefficient != 0.0:
                terms.append(['t', -coefficient])
            rows.append(_equality(f'cap_{i}_{j}', terms, 0.0))
            if weight[i][j] != 0.0:
                factor = 1.0 if i == j else 2.0
                budget.append([['S', n + i, n + j], factor * weight[i][j]])
        for j in range(n):
            terms = [[['S', i, n + j], 1.0], [['X', min(i, j), max(i, j)], 1.0]]
            rows.append(_equality(f'res_{i}_{j}', terms, float(target[i][j])))
    rows.append({'name': 'budget', 'terms': budget, 'lower': None, 'upper': 0.0})
    return {'sense': 'minimize',
            'matrices': [{'name': 'X', 'size': n}, {'name': 'S', 'size': 2 * n}],
            'scalars': [{'name': 't', 'lower': 0.0, 'upper': None}],
            'objective': {'constant': 0.0, 'terms': [['t', 1.0]]},
            'constraints': rows}
