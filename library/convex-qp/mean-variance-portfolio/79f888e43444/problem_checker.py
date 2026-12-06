import math
import random

import numpy as np


OBJECTIVE_SENSE = 'minimize'
ABS_TOL = 1e-6
REL_TOL = 1e-6


def _weights(data, solution):
    if not isinstance(solution, dict) or 'asset_weights' not in solution:
        raise ValueError('The solution must include asset_weights.')
    raw = solution['asset_weights']
    n = data['num_assets']
    if not isinstance(raw, (list, tuple, np.ndarray)) or np.ndim(raw) != 1 or len(raw) != n:
        raise ValueError(f'asset_weights must be a vector with one entry for each of the {n} assets.')
    weights = []
    for i, value in enumerate(raw, start=1):
        if isinstance(value, (bool, np.bool_)) or not isinstance(value, (int, float, np.integer, np.floating)):
            raise ValueError(f'The weight of asset {i} must be a real number.')
        try:
            weight = float(value)
        except OverflowError:
            raise ValueError(f'The weight of asset {i} exceeds the finite floating-point range.') from None
        if not math.isfinite(weight):
            raise ValueError(f'The weight of asset {i} must be finite.')
        weights.append(weight)
    return weights


def check_solution(data, solution):
    try:
        weights = _weights(data, solution)
    except (TypeError, ValueError) as error:
        return [str(error)]
    issues = []
    for i, weight in enumerate(weights, start=1):
        if weight < -(ABS_TOL + REL_TOL * abs(weight)):
            issues.append(f'The weight of asset {i} is {weight:.12g} and violates nonnegativity.')
    try:
        total = math.fsum(weights)
    except OverflowError:
        issues.append('The sum of the asset weights exceeds the finite accumulation range.')
        return issues
    if abs(total - 1.0) > ABS_TOL + REL_TOL * max(abs(total), 1.0):
        issues.append(f'The asset weights sum to {total:.12g} and must sum to 1.')
    return issues


def solution_objective(data, solution):
    weights = _weights(data, solution)
    holdings = [(i, w) for i, w in enumerate(weights) if w != 0.0]
    loadings = data['factor_loadings']
    specific_risk = data['asset_specific_risk']
    returns = data['expected_returns']
    specific_variance = math.fsum(specific_risk[i] * w * w for i, w in holdings)
    exposures = (math.fsum(loadings[i][j] * w for i, w in holdings)
                 for j in range(data['num_factors']))
    factor_variance = math.fsum(exposure * exposure for exposure in exposures)
    expected_return = math.fsum(returns[i] * w for i, w in holdings)
    return math.fsum((specific_variance, factor_variance, -expected_return / data['risk_aversion']))


def random_solutions(data, seed, count):
    if count <= 0:
        return []
    rng = random.Random(seed)
    n = data['num_assets']
    if n == 1:
        return [{'asset_weights': [1.0]}]
    single_assets = rng.sample(range(n), min(n, (count + 2) // 3))
    solutions = []
    for index in range(count):
        weights = [0.0] * n
        if index % 3 == 0 and single_assets:
            weights[single_assets.pop()] = 1.0
        else:
            if index % 3 == 2 and n > 2:
                support = rng.sample(range(n), rng.randint(2, n - 1))
            else:
                support = range(n)
            amounts = [rng.expovariate(1.0) for _ in support]
            total = math.fsum(amounts)
            if total == 0.0:
                weights[support[0]] = 1.0
            else:
                for i, amount in zip(support, amounts):
                    weights[i] = amount / total
        solutions.append({'asset_weights': weights})
    return solutions
