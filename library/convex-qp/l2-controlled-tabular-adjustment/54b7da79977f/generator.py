import math
import random
from pyscipopt import Model, quicksum
from pyscipopt.recipes.nonlinear import set_nonlinear_objective


parameter_schema = [
    {'name': 'regions', 'type': 'integer', 'default': 10880, 'minimum': 2, 'maximum': 10880, 'role': 'size', 'description': 'Number of regional categories in the table.'},
    {'name': 'protected_fraction', 'type': 'number', 'default': 0.12, 'minimum': 0.02, 'maximum': 0.5, 'role': 'difficulty', 'description': 'Count multiplier. Select ceil(protected_fraction * floor(R/2) * floor(C/2)) distinct cells uniformly from all internal cells.'}
]

DATA_FIELDS = {
    'table_shape': 'Category counts [R, C, K] in region, industry, reporting-period order. One-based cell IDs advance fastest by period, then industry, then region.',
    'num_cells': 'Number of modeled cells, in cells, including any adjustable marginal cells.',
    'num_relations': 'Number of supplied marginal equations, in equations, including dependent equations.',
    'cell_values': 'Original table magnitudes in table units, with cell i at position i-1.',
    'additivity_matrix': 'Dimensionless marginal coefficients in relation order, with each row a list of [one-based cell ID, signed coefficient] pairs.',
    'marginal_totals': 'Original fixed totals in table units, in matrix row order, first region-period, then industry-period, then region-industry, each in lexicographic order.',
    'release_lower_bounds': 'Lower limits on released magnitudes in table units, with cell i at position i-1 and null for an absent limit.',
    'release_upper_bounds': 'Upper limits on released magnitudes in table units, with cell i at position i-1 and null for an absent limit.',
    'sensitive_cells': 'Distinct one-based IDs of protected internal cells, in protection-data order.',
    'protection_directions': 'Dimensionless prescribed signs in sensitive_cells order, +1 for an increase and -1 for a decrease.',
    'protection_levels': 'Required displacement magnitudes in table units in sensitive_cells order.',
    'distance_weights': 'Diagonal weights in objective units per squared table unit, with cell i at position i-1 in the weighted sum of squares.'
}

SOLUTION_FIELDS = {
    'cell_perturbations': 'Signed perturbations in table units, with cell i at position i-1. Its released value equals its original value plus this perturbation.'
}


def _plant_shifts(values, sensitive, industries):
    # Each pair has opposite perturbations in its two periods. Count shifts in tenths of a table unit.
    limits = [min(values[j], values[j + 1]) for j in range(0, len(values), 2)]
    capacity = [limits.copy(), limits.copy()]
    for cell in sensitive:
        pair, period = divmod(cell - 1, 2)
        capacity[1 - period][pair] = 0
    initial_balance = [up - down for up, down in zip(*capacity)]

    for cell in sensitive:
        pair, period = divmod(cell - 1, 2)
        column = pair % industries
        forward, reverse = capacity[period], capacity[1 - period]
        for other in range(column, len(limits), industries):
            if forward[pair] == 0:
                break
            if other == pair or reverse[other] == 0:
                continue
            for c in range(industries):
                if forward[pair] == 0 or reverse[other] == 0:
                    break
                if c == column:
                    continue
                adjacent = pair - column + c
                opposite = other - column + c
                # Equal moves on the four corners cancel in both rows and both columns.
                amount = min(forward[pair], forward[opposite], reverse[other], reverse[adjacent])
                forward[pair] -= amount
                forward[opposite] -= amount
                reverse[other] -= amount
                reverse[adjacent] -= amount

    # The first-period shift equals consumed upward capacity minus consumed downward capacity.
    return [initial - (up - down) for initial, up, down in zip(initial_balance, *capacity)]


def generate_data(seed: int, profile: dict) -> dict:
    rng = random.Random(seed)
    regions = int(profile['regions'])
    fraction = float(profile['protected_fraction'])
    industries, periods = 17, 2
    n = regions * industries * periods
    count = math.ceil(fraction * ((regions // 2) * (industries // 2)))
    sensitive = rng.sample(range(1, n + 1), count)
    values = [0 if rng.random() < 0.2 else rng.randint(1, 1000) for _ in range(n)]
    shifts = _plant_shifts(values, sensitive, industries)
    changes = [change for shift in shifts for change in [shift, -shift]]
    for cell in sensitive:
        # The planted upward displacement must equal one tenth of this cell's final magnitude.
        values[cell - 1] = changes[cell - 1]

    def cell_id(region, industry, period):
        return (region * industries + industry) * periods + period + 1

    rows = [[[cell_id(r, c, k), 1] for c in range(industries)]
            for r in range(regions) for k in range(periods)]
    rows.extend([[cell_id(r, c, k), 1] for r in range(regions)]
                for c in range(industries) for k in range(periods))
    rows.extend([[cell_id(r, c, k), 1] for k in range(periods)]
                for r in range(regions) for c in range(industries))
    totals = [sum(coef * values[i - 1] for i, coef in row) for row in rows]

    return {
        'table_shape': [regions, industries, periods],
        'num_cells': n,
        'num_relations': len(rows),
        'cell_values': values,
        'additivity_matrix': rows,
        'marginal_totals': totals,
        'release_lower_bounds': [9 * a / 10 for a in values],
        'release_upper_bounds': [11 * a / 10 for a in values],
        'sensitive_cells': sensitive,
        'protection_directions': [1] * count,
        'protection_levels': [values[i - 1] / 10 for i in sensitive],
        'distance_weights': [1] * n,
        'feasibility_witness': {f'z_{i}': change / 10 for i, change in enumerate(changes, 1)}
    }


def _offset(endpoint, original, sign):
    if endpoint is None:
        return None
    # Subtract generated decimal endpoints in integer tenths before division.
    if isinstance(original, int) and endpoint == (10 + sign) * original / 10:
        return sign * original / 10
    return endpoint - original


def build_model(data: dict) -> Model:
    model = Model('CTA')
    magnitudes = data['cell_values']
    lower = [_offset(limit, a, -1) for limit, a in zip(data['release_lower_bounds'], magnitudes)]
    upper = [_offset(limit, a, 1) for limit, a in zip(data['release_upper_bounds'], magnitudes)]
    for i, direction, level in zip(data['sensitive_cells'], data['protection_directions'], data['protection_levels']):
        j = i - 1
        if direction == 1:
            lower[j] = level if lower[j] is None else max(lower[j], level)
        else:
            upper[j] = -level if upper[j] is None else min(upper[j], -level)

    z = [model.addVar(name=f'z_{i}', vtype='C', lb=lower[i - 1], ub=upper[i - 1])
         for i in range(1, data['num_cells'] + 1)]
    for r, row in enumerate(data['additivity_matrix'], 1):
        terms = [coef * z[i - 1] for i, coef in row]
        if terms:
            model.addCons(quicksum(terms) == 0, name=f'additivity_{r}')
    objective = quicksum(w * var * var for w, var in zip(data['distance_weights'], z))
    set_nonlinear_objective(model, objective, 'minimize')
    return model


def solution_from_model(data, values) -> dict:
    return {'cell_perturbations': [float(values[f'z_{i}']) for i in range(1, data['num_cells'] + 1)]}


def model_from_solution(data, solution) -> dict:
    changes = solution['cell_perturbations']
    return {f'z_{i}': changes[i - 1] for i in range(1, data['num_cells'] + 1)}
