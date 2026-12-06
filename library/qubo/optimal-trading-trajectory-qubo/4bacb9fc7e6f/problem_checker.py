import math
import random

import numpy as np


OBJECTIVE_SENSE = 'minimize'


def _close(a, b):
    return abs(a - b) <= 1e-6 + 1e-6 * max(abs(a), abs(b))


def _nonnegative_integer(value):
    if isinstance(value, (int, np.integer)):
        return value >= 0
    return (isinstance(value, (float, np.floating)) and math.isfinite(value)
            and value >= 0 and value == int(value))


def check_objects(data):
    cap = data.get('holding_cap')
    weights = data.get('bit_weights')
    label = 'Holding encoding (bit_weights)'
    if not _nonnegative_integer(cap):
        return [f'{label} needs a nonnegative integer holding_cap to verify its range.']
    if not isinstance(weights, (list, tuple, np.ndarray)) or np.ndim(weights) == 0:
        return [f'{label} needs a sequence of weights to verify its subset sums.']
    if any(not _nonnegative_integer(w) for w in weights):
        return [f'{label} contains a weight outside the nonnegative integer holding domain.']

    # If [0, reach] is covered, adding w supplies [w, w + reach].
    reach = 0
    for weight in sorted(int(w) for w in weights):
        if weight > reach + 1:
            return [f'{label} cannot represent {reach + 1} units within the required range.'] if reach < cap else [f'{label} permits a holding above the cap of {cap}.']
        reach += weight
    if reach != cap:
        return [f'{label} has maximum subset sum {reach}, but the holding cap is {cap}.']
    return []


def _decode(data, solution, check_domain):
    weights = data['bit_weights']
    assets = data['num_assets']
    steps = data['num_steps']
    shape = (len(weights), assets, steps)
    if not isinstance(solution, dict) or 'holding_bits' not in solution:
        return None, ['The solution is missing holding_bits.']
    try:
        bits = np.asarray(solution['holding_bits'], dtype=object)
    except (TypeError, ValueError):
        return None, [f'holding_bits must be a rectangular array with shape {shape}.']
    if len(weights) == 0 and bits.shape == (0,):
        bits = bits.reshape(shape)
    if bits.shape != shape:
        return None, [f'holding_bits has shape {bits.shape}. Expected {shape} in bit, asset, period order.']

    holdings = np.zeros((assets, steps), dtype=float)
    issues = []
    for (d, n, t), value in np.ndenumerate(bits):
        label = f'holding_bits[{d}][{n}][{t}]'
        if not isinstance(value, (int, float, np.integer, np.floating, np.bool_)):
            issues.append(f'{label} must be a finite numeric bit.')
            holdings[n, t] = math.nan
            continue
        try:
            x = float(value)
        except OverflowError:
            x = math.inf
        if not math.isfinite(x):
            issues.append(f'{label} must be finite.')
            holdings[n, t] = math.nan
            continue
        if check_domain:
            if _close(x, 0):
                x = 0
            elif _close(x, 1):
                x = 1
            else:
                issues.append(f'{label} is {x}. A bit must equal zero or one.')
        holdings[n, t] += weights[d] * x
    return holdings, issues


def check_solution(data, solution):
    holdings, issues = _decode(data, solution, True)
    if holdings is None:
        return issues
    cap = data['holding_cap']
    budget = data['budget_units']
    for t in range(data['num_steps']):
        portfolio = holdings[:, t]
        for n, value in enumerate(portfolio):
            if not math.isfinite(value):
                continue
            label = f'Asset {n + 1} in period {t + 1}'
            if not _close(value, round(value)):
                issues.append(f'{label} has a noninteger holding of {value:g}.')
            if value < 0 and not _close(value, 0):
                issues.append(f'{label} has a negative holding of {value:g}.')
            if value > cap and not _close(value, cap):
                issues.append(f'{label} holds {value:g} units, exceeding the cap of {cap}.')
        if np.isfinite(portfolio).all():
            total = math.fsum(portfolio)
            if not _close(total, budget):
                issues.append(f'Period {t + 1} invests {total:g} units. Its budget is {budget}.')
    return issues


def solution_objective(data, solution):
    holdings, issues = _decode(data, solution, False)
    if issues:
        raise ValueError(' '.join(issues))
    returns = np.asarray(data['forecast_returns'], dtype=float)
    covariance = np.asarray(data['forecast_covariances'], dtype=float)
    cost = np.asarray(data['transaction_cost_coefficients'], dtype=float)
    impact = np.asarray(data['permanent_impact_coefficients'], dtype=float)
    previous = np.asarray(data['initial_holdings'], dtype=float)
    terms = []
    for t in range(data['num_steps']):
        current = holdings[:, t]
        trade = current - previous
        deviation = data['budget_units'] - math.fsum(current)
        terms.extend((
            -(returns[:, t] @ current),
            0.5 * data['risk_aversion'] * (current @ covariance[t] @ current),
            cost[:, t] @ (trade * trade),
            -(impact[:, t] @ (trade * current)),
            data['penalty_strength'] * deviation ** 2,
        ))
        previous = current
    return math.fsum(terms)


def random_solutions(data, seed, count):
    if count <= 0 or check_objects(data):
        return []
    rng = random.Random(seed)
    weights = [int(w) for w in data['bit_weights']]
    assets = data['num_assets']
    steps = data['num_steps']
    budget = data['budget_units']
    items = weights * assets
    capacity = sum(items)
    if not 0 <= budget <= capacity:
        return []

    # Counting omitted units shortens the table for nearly full portfolios.
    complement = capacity - budget < budget
    target = capacity - budget if complement else budget
    ways = [None] * (len(items) + 1)
    ways[-1] = [1] + [0] * target
    for i in reversed(range(len(items))):
        tail = ways[i + 1]
        weight = items[i]
        row = tail.copy()
        for amount in range(weight, target + 1):
            row[amount] += tail[amount - weight]
        ways[i] = row

    portfolios = ways[0][target]
    remaining = portfolios ** steps
    swaps = {}
    solutions = []
    for _ in range(min(count, remaining)):
        # A sparse Fisher-Yates shuffle samples distinct full trajectory ranks.
        index = rng.randrange(remaining)
        rank = swaps.get(index, index)
        remaining -= 1
        swaps[index] = swaps.get(remaining, remaining)
        swaps.pop(remaining, None)
        bits = [[[0] * steps for _ in range(assets)] for _ in weights]
        for t in range(steps):
            rank, period_rank = divmod(rank, portfolios)
            amount = target
            for i, weight in enumerate(items):
                skip_count = ways[i + 1][amount]
                take = period_rank >= skip_count
                if take:
                    period_rank -= skip_count
                    amount -= weight
                n, d = divmod(i, len(weights))
                bits[d][n][t] = int(take != complement)
        solutions.append({'holding_bits': bits})
    return solutions
