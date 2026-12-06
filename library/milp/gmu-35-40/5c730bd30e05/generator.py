import math
import random
from pyscipopt import Model, quicksum


parameter_schema = [
    {'name': 'num_management_units', 'type': 'integer', 'default': 64, 'minimum': 8, 'maximum': 512, 'role': 'size', 'description': 'Number of original forest stands.'},
    {'name': 'flow_tolerance', 'type': 'number', 'default': 0.2, 'minimum': 0.05, 'maximum': 0.35, 'role': 'difficulty', 'description': 'Allowed fractional change in harvest volume between consecutive periods.'}
]

DATA_FIELDS = {
    'num_management_units': 'Number of original stands in the forest.',
    'num_periods': 'Number of consecutive harvest periods.',
    'management_units': 'Stand identifiers in map order, numbered from zero.',
    'forest_map': 'Polygon of stand i, given by counterclockwise [east, north] vertices in decametres with implicit closure.',
    'unit_areas': 'Area of stand i in hectares.',
    'adjacency_edges': 'Lexicographically ordered pairs [i, j] of stand identifiers with i < j sharing a positive-length boundary.',
    'forest_types': 'Forest type identifier of stand i, with zero denoting hardwood.',
    'site_classes': 'Productivity class identifier of stand i, with zero denoting the common site class.',
    'initial_age_classes': 'Initial age band of stand i, numbered 1 through 6 for ages 0–20, 21–40, 41–60, 61–80, 81–100 and 101–120 years.',
    'initial_ages': 'Age of stand i in completed years at the start of the horizon.',
    'period_length_years': 'Duration of each harvest period in years.',
    'minimum_rotation_ages': 'Minimum harvest age in years, indexed by forest type identifier.',
    'harvest_eligible': 'Boolean by stand i and period t indicating whether the stand reaches rotation age by the harvest date.',
    'harvest_volumes': 'Whole-stand merchantable harvest volume by stand i and period t, in tens of cubic metres.',
    'net_prices': 'Net timber price of stand i in base-year dollars per cubic metre before discounting.',
    'discounted_net_revenues': 'Whole-stand net harvest proceeds by stand i and period t, in horizon-start dollars.',
    'ending_ages_if_cut': 'End-of-horizon age in years by stand i and harvest period t.',
    'ending_ages_if_uncut': 'End-of-horizon age in years of stand i if retained.',
    'lower_flow_ratio': 'Minimum ratio of current to previous period harvest volume, dimensionless.',
    'upper_flow_ratio': 'Maximum ratio of current to previous period harvest volume, dimensionless.',
    'target_ending_age': 'Minimum area-weighted mean age of the entire forest at horizon end, in years.',
    'max_opening_area': 'Maximum area of a contiguous harvest opening in one period, in hectares.',
    'generalized_management_units': 'All nonempty connected openings within the area limit, each a sorted list of stand identifiers, ordered by cardinality then lexicographically.'
}

SOLUTION_FIELDS = {
    'harvest_selected': 'Binary by opening g and period t, equal to one when every stand in that opening is harvested together in that period.',
    'period_harvest_volume': 'Total harvested volume by period t, in tens of cubic metres.'
}


def _divisions(count, rng):
    return [0] + [50 * j + rng.randint(-10, 10) for j in range(1, count)] + [50 * count]


def _forest(n, rng):
    polygons, square_dam, edges = [], [], []
    strips = round(math.sqrt(n))
    previous = []
    for r in range(strips):
        count = n // strips + int(r < n % strips)
        south = _divisions(count, rng)
        north = _divisions(count, rng)
        y = 40 * r
        current = []
        for j in range(count):
            i = len(polygons)
            left, right = south[j], south[j + 1]
            top_left, top_right = north[j], north[j + 1]
            polygons.append([[left, y], [right, y], [top_right, y + 40], [top_left, y + 40]])
            square_dam.append(20 * (right - left + top_right - top_left))
            if j > 0:
                edges.append([i - 1, i])
            for k in previous:
                top = polygons[k]
                if max(left, top[3][0]) < min(right, top[2][0]):
                    edges.append([k, i])
            current.append(i)
        previous = current
    return polygons, square_dam, sorted(edges)


def _openings(square_dam, edges, limit_ha):
    neighbors = [set() for area in square_dam]
    for i, j in edges:
        neighbors[i].add(j)
        neighbors[j].add(i)
    frontier = [[i] for i in range(len(square_dam))]
    openings = frontier.copy()
    while frontier:
        extensions = []
        for members in frontier:
            area = sum(square_dam[i] for i in members)
            border = set().union(*(neighbors[i] for i in members)).difference(members)
            for j in border:
                if area + square_dam[j] <= 100 * limit_ha:
                    extensions.append(sorted(members + [j]))
        extensions.sort()
        frontier = [v for k, v in enumerate(extensions) if k == 0 or v != extensions[k - 1]]
        openings.extend(frontier)
    return openings


def _stand_ages(n, rng):
    quotas = [n * share for share in [6, 10, 19, 33, 24, 8]]
    counts = [q // 100 for q in quotas]
    order = sorted(range(6), key=lambda k: (-(quotas[k] % 100), k))
    for k in order[:n - sum(counts)]:
        counts[k] += 1
    bands = [k + 1 for k in range(6) for _ in range(counts[k])]
    rng.shuffle(bands)
    ages = [rng.randint(0 if b == 1 else 20 * (b - 1) + 1, 20 * b) for b in bands]
    return bands, ages


def generate_data(seed: int, profile: dict) -> dict:
    n = int(profile['num_management_units'])
    tolerance = float(profile['flow_tolerance'])
    map_rng = random.Random(2 * (seed // 3))
    stand_rng = random.Random(2 * seed + 1)
    polygons, square_dam, edges = _forest(n, map_rng)
    limit = 40
    openings = _openings(square_dam, edges, limit)
    units = list(range(n))
    areas = [a / 100 for a in square_dam]
    bands, ages = _stand_ages(n, stand_rng)
    prices = [stand_rng.uniform(22, 30) for i in units]
    types = [0] * n
    rotations = [60]
    periods, years = 5, 10
    dates = [years * (t + 1) for t in range(periods)]
    horizon = dates[-1]
    eligible, volumes, revenues = [], [], []
    for i in units:
        cut_ages = [ages[i] + d for d in dates]
        eligible.append([age >= rotations[types[i]] for age in cut_ages])
        volumes.append([areas[i] * 24 * (1 - math.exp(-age / 55)) ** 2 for age in cut_ages])
        revenues.append([10 * volumes[i][t] * prices[i] / 1.025 ** d for t, d in enumerate(dates)])
    data = {
        'num_management_units': n, 'num_periods': periods, 'management_units': units,
        'forest_map': polygons, 'unit_areas': areas, 'adjacency_edges': edges,
        'forest_types': types, 'site_classes': [0] * n,
        'initial_age_classes': bands, 'initial_ages': ages, 'period_length_years': years,
        'minimum_rotation_ages': rotations, 'harvest_eligible': eligible,
        'harvest_volumes': volumes, 'net_prices': prices, 'discounted_net_revenues': revenues,
        'ending_ages_if_cut': [[horizon - d for d in dates] for i in units],
        'ending_ages_if_uncut': [age + horizon for age in ages],
        'lower_flow_ratio': 1 - tolerance, 'upper_flow_ratio': 1 + tolerance,
        'target_ending_age': sum(square_dam[i] * ages[i] for i in units) / sum(square_dam),
        'max_opening_area': limit, 'generalized_management_units': openings
    }
    data['feasibility_witness'] = model_from_solution(data, {
        'harvest_selected': [[0] * periods for members in openings],
        'period_harvest_volume': [0] * periods
    })
    return data


def build_model(data: dict) -> Model:
    model = Model('timber')
    units = data['management_units']
    periods = range(data['num_periods'])
    openings = data['generalized_management_units']
    eligible = data['harvest_eligible']
    volume = data['harvest_volumes']
    revenue = data['discounted_net_revenues']
    area = data['unit_areas']
    uncut = data['ending_ages_if_uncut']
    cut = data['ending_ages_if_cut']
    containing = [[] for i in units]
    x = []
    for g, members in enumerate(openings):
        for i in members:
            containing[i].append(g)
        row = []
        for t in periods:
            allowed = int(all(eligible[i][t] for i in members))
            row.append(model.addVar(name=f'x_{g}_{t}', vtype='B', lb=0, ub=allowed))
        x.append(row)
    h = [model.addVar(name=f'h_{t}', vtype='C', lb=0, ub=sum(volume[i][t] for i in units)) for t in periods]
    y = [[quicksum(x[g][t] for g in containing[i]) for t in periods] for i in units]
    for i in units:
        model.addCons(quicksum(y[i]) <= 1, name=f'once_{i}')
    for e, (i, j) in enumerate(data['adjacency_edges']):
        touching = sorted(set(containing[i]).union(containing[j]))
        for t in periods:
            terms = [x[g][t] for g in touching]
            if terms:
                model.addCons(quicksum(terms) <= 1, name=f'separation_{e}_{t}')
    for t in periods:
        model.addCons(h[t] == quicksum(volume[i][t] * y[i][t] for i in units), name=f'volume_{t}')
        if t > 0:
            model.addCons(h[t] >= data['lower_flow_ratio'] * h[t - 1], name=f'flowlower_{t}')
            model.addCons(h[t] <= data['upper_flow_ratio'] * h[t - 1], name=f'flowupper_{t}')
    retained_age_area = sum(area[i] * uncut[i] for i in units)
    age_loss = quicksum(area[i] * (uncut[i] - cut[i][t]) * y[i][t] for i in units for t in periods)
    model.addCons(age_loss <= retained_age_area - data['target_ending_age'] * sum(area), name='ending')
    model.setObjective(quicksum(revenue[i][t] * y[i][t] for i in units for t in periods), 'maximize')
    return model


def solution_from_model(data: dict, values: dict) -> dict:
    periods = range(data['num_periods'])
    groups = range(len(data['generalized_management_units']))
    return {
        'harvest_selected': [[int(values[f'x_{g}_{t}'] > 0.5) for t in periods] for g in groups],
        'period_harvest_volume': [float(values[f'h_{t}']) for t in periods]
    }


def model_from_solution(data: dict, solution: dict) -> dict:
    periods = range(data['num_periods'])
    groups = range(len(data['generalized_management_units']))
    selected = solution['harvest_selected']
    values = {f'x_{g}_{t}': selected[g][t] for g in groups for t in periods}
    values.update({f'h_{t}': solution['period_harvest_volume'][t] for t in periods})
    return values
