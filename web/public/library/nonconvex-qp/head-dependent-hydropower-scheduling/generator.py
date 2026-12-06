import math
import random

from pyscipopt import Model, quicksum
from pyscipopt.recipes.nonlinear import set_nonlinear_objective


parameter_schema = [
    {'name': 'num_periods', 'type': 'integer', 'default': 96, 'minimum': 4, 'maximum': 768, 'role': 'size', 'description': 'Number of consecutive one-hour scheduling periods.'},
    {'name': 'num_tributaries', 'type': 'integer', 'default': 3, 'minimum': 1, 'maximum': 24, 'role': 'size', 'description': 'Number of tributaries feeding the reservoir.'},
]

DATA_FIELDS = {
    'num_periods': 'Number of consecutive one-hour scheduling periods.',
    'initial_storage': 'Reservoir volume in m^3 immediately before hour 1.',
    'inflows': 'Total exogenous inflow volume in m^3 during each hour, in chronological order.',
    'market_values': 'Revenue per m^3 of turbine release per metre of head, including energy conversion, in chronological order.',
    'head_intercept': 'Hydraulic head in metres at zero storage.',
    'head_slope': 'Increase in hydraulic head in metres per m^3 of stored water.',
    'min_releases': 'Minimum turbine release volume in m^3 during each hour, in chronological order.',
    'max_releases': 'Maximum turbine release volume in m^3 during each hour, in chronological order.',
    'min_heads': 'Minimum permitted end-of-hour head in metres, in chronological order.',
    'max_heads': 'Maximum permitted end-of-hour head in metres, in chronological order.',
    'reference_flows': 'Reference discharge in m^3/s for each tributary, in tributary order.',
    'tributary_flows': 'Hourly mean discharge in m^3/s, indexed first by tributary in reference_flows order and then by hour in chronological order.',
    'electricity_prices': 'Electricity market price in currency units per MWh for each hour, in chronological order.',
}

SOLUTION_FIELDS = {
    'water_release': 'Turbine release volume in m^3 during each hour, in chronological order.',
    'hydraulic_head': 'Hydraulic head in metres at the end of each hour, in chronological order.',
    'reservoir_storage': 'Stored water volume in m^3 at the end of each hour, in chronological order.',
}

_VARIABLE_FAMILIES = {'water_release': 'x', 'hydraulic_head': 'y', 'reservoir_storage': 's'}


def generate_data(seed: int, profile: dict) -> dict:
    rng = random.Random(seed)
    periods = int(profile['num_periods'])
    tributaries = int(profile['num_tributaries'])
    reference_flows = [rng.uniform(2.0, 8.0) for _ in range(tributaries)]
    hourly_volume = 3600.0 * sum(reference_flows)
    area = 16.0 * hourly_volume / 8.0
    intercept = 12.0
    slope = 1.0 / area
    lower, upper = 2.0 * area, 10.0 * area
    initial = rng.uniform(lower + 0.25 * (upper - lower), lower + 0.75 * (upper - lower))

    seasonal_means = [1.0 + 0.15 * math.sin(2.0 * math.pi * u / 8760.0) for u in range(periods)]
    tributary_flows = []
    for reference in reference_flows:
        series = []
        previous_ratio = 1.0
        for mean in seasonal_means:
            center = 0.75 * previous_ratio + 0.25 * mean
            discharge = rng.uniform(reference * (center - 0.04), reference * (center + 0.04))
            series.append(discharge)
            previous_ratio = discharge / reference
        tributary_flows.append(series)
    inflows = [3600.0 * sum(series[u] for series in tributary_flows) for u in range(periods)]

    prices = []
    for u in range(periods):
        hour = u % 24
        level = 34.0
        if 7 <= hour <= 9:
            level += 30.0
        elif 17 <= hour <= 20:
            level += 65.0
        elif 11 <= hour <= 15:
            level -= 22.0
        if (u // 24) % 7 >= 5:
            level *= 0.85
        prices.append(rng.uniform(level - 4.0, level + 4.0))

    data = {
        'num_periods': periods,
        'initial_storage': initial,
        'inflows': inflows,
        'market_values': [p * 1000.0 * 9.81 * 0.90 / 3.6e9 for p in prices],
        'head_intercept': intercept,
        'head_slope': slope,
        'min_releases': [0.1 * hourly_volume] * periods,
        'max_releases': [2.0 * hourly_volume] * periods,
        'min_heads': [intercept + slope * lower] * periods,
        'max_heads': [intercept + slope * upper] * periods,
        'reference_flows': reference_flows,
        'tributary_flows': tributary_flows,
        'electricity_prices': prices,
    }
    data['feasibility_witness'] = model_from_solution(data, {
        'water_release': inflows,
        'hydraulic_head': [intercept + slope * initial] * periods,
        'reservoir_storage': [initial] * periods,
    })
    return data


def build_model(data: dict) -> Model:
    model = Model('Hydropower')
    opening = data['initial_storage']
    intercept = data['head_intercept']
    slope = data['head_slope']
    revenue = []
    for u in range(data['num_periods']):
        t = u + 1
        low = data['min_heads'][u]
        high = data['max_heads'][u]
        x = model.addVar(name=f'x_{t}', vtype='C', lb=data['min_releases'][u], ub=data['max_releases'][u])
        y = model.addVar(name=f'y_{t}', vtype='C', lb=low, ub=high)
        s = model.addVar(name=f's_{t}', vtype='C', lb=(low - intercept) / slope, ub=(high - intercept) / slope)
        model.addCons(s - opening == data['inflows'][u] - x, name=f'balance_{t}')
        model.addCons(y == intercept + slope * s, name=f'head_{t}')
        revenue.append(data['market_values'][u] * x * y)
        opening = s
    set_nonlinear_objective(model, quicksum(revenue), 'maximize')
    return model


def solution_from_model(data: dict, values: dict) -> dict:
    return {
        field: [float(values[f'{family}_{t}']) for t in range(1, data['num_periods'] + 1)]
        for field, family in _VARIABLE_FAMILIES.items()
    }


def model_from_solution(data: dict, solution: dict) -> dict:
    return {
        f'{family}_{u + 1}': float(solution[field][u])
        for field, family in _VARIABLE_FAMILIES.items()
        for u in range(data['num_periods'])
    }
