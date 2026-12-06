"""Multi-period open-pit scheduling using the cumulative formulation in the supplied problem definition.

The definition specifies rock and ore limits, slope precedences, a 15-year life,
and period-invariant capacities sufficient for full extraction. The pit cells,
densities, grades and cash flows are synthetic. The five-cell slope stencil,
grade cutoff, period-end discounting and bench-first capacity sizing follow
assumptions in the supplied specification.
"""

import math
import random
import pyscipopt


parameter_schema = [
    {'name': 'num_blocks', 'type': 'integer', 'default': 115, 'minimum': 20, 'maximum': 920, 'role': 'size', 'description': 'Number of active cells in the three-bench pit.'},
    {'name': 'capacity_margin', 'type': 'number', 'default': 0.02, 'minimum': 0, 'maximum': 0.3, 'role': 'difficulty', 'description': 'Fractional headroom above each peak scheduled tonnage.'}
]

DATA_FIELDS = {
    'num_blocks': 'Number of mine blocks, with IDs from 1 through N.',
    'num_periods': 'Number of extraction periods, numbered chronologically from 1 through T.',
    'period_durations_years': 'Duration in years of each period, in chronological order.',
    'attribute_names': 'Tonnage column names in order, rock followed by ore.',
    'blocks': 'Records in ID order. id is one-based, x and y are horizontal cell-centre grid coordinates, depth counts benches from zero at the surface, width_m and height_m are cell dimensions in metres, occupied_quarters counts material-bearing quarters, density is tonnes per cubic metre, score is dimensionless, grades are grams of gold per tonne in four quarters ordered by increasing x then y, and grade_factors are dimensionless sampled multipliers in occupied-quarter order when grades vary, otherwise an empty list.',
    'immediate_predecessors': 'At position i-1, the one-based IDs of all immediately overlying blocks required to expose block i.',
    'block_tonnages': 'Whole tonnes by block then attribute. Rock is total material moved and ore is the qualifying portion sent to the mill.',
    'period_capacities': 'Maximum whole tonnes in each period, ordered by period then attribute.',
    'discounted_cash_flows': 'Present-value dollars earned or lost on extraction, ordered by block then extraction period.',
    'geology': 'centre and radii are the lens centre coordinates and elliptical radii in grid cells, both in x,y order. perturbations are dimensionless score offsets in block-ID order.'
}

SOLUTION_FIELDS = {
    'mined_by_period': 'Binary statuses in block-ID then chronological period order. The first one identifies extraction, and an all-zero row leaves the block in the pit.'
}

_STENCIL = ((0, 0), (-1, 0), (1, 0), (0, -1), (0, 1))


def _above(cells):
    return {(x + dx, y + dy) for x, y in cells for dx, dy in _STENCIL}


def _benches(n):
    radius = math.isqrt(n) + 2
    axis = range(-radius, radius + 1)
    radial = sorted(((x, y) for x in axis for y in axis),
                    key=lambda p: (p[0] ** 2 + p[1] ** 2, p[0], p[1]))
    surface, middle, deep = set(), set(), set()
    for cell in radial:
        required = _above([cell])
        next_middle = middle | required
        next_surface = surface | _above(required)
        if len(deep) + 1 + len(next_middle) + len(next_surface) > n:
            break
        deep.add(cell)
        middle, surface = next_middle, next_surface
    for cell in radial:
        if len(surface) + len(middle) + len(deep) == n:
            break
        surface.add(cell)
    return [sorted(layer) for layer in (surface, middle, deep)]


def _name(i, t):
    return f'x_{i + 1}_{t + 1}'


def _decimal_ratio(value):
    """Express the profile number's decimal spelling as an integer ratio."""
    mantissa, _, exponent = str(value).lower().partition('e')
    whole, _, fraction = mantissa.partition('.')
    numerator = int(whole + fraction)
    scale = len(fraction) - int(exponent or '0')
    if scale < 0:
        return numerator * 10 ** (-scale), 1
    return numerator, 10 ** scale


def _equipment(tonnages, periods, margin):
    total_rock, total_ore = map(sum, zip(*tonnages))
    total_weight = 2 * total_rock * total_ore
    loads = [[0, 0] for _ in range(periods)]
    witness = {}
    before = 0
    for i, (rock, ore) in enumerate(tonnages):
        weight = rock * total_ore + ore * total_rock
        slot = periods * (2 * before + weight) // (2 * total_weight)
        before += weight
        loads[slot][0] += rock
        loads[slot][1] += ore
        for t in range(periods):
            witness[_name(i, t)] = int(t >= slot)
    numerator, denominator = _decimal_ratio(margin)
    limits = []
    for column in zip(*loads):
        scaled_peak = max(column) * (denominator + numerator)
        limits.append((scaled_peak + denominator - 1) // denominator)
    return [limits.copy() for _ in range(periods)], witness


def generate_data(seed: int, profile: dict) -> dict:
    n = int(profile['num_blocks'])
    margin = profile['capacity_margin']
    rng = random.Random(seed)
    periods = 10
    durations = [15.0 / periods for _ in range(periods)]
    benches = _benches(n)
    width = math.sqrt(23000 / n)
    centre, radii = [], []
    for axis in range(2):
        coords = [p[axis] for p in benches[0]]
        low = min(coords) - 0.5
        span = max(coords) + 0.5 - low
        centre.append(rng.uniform(low + 0.25 * span, low + 0.75 * span))
        radii.append(rng.uniform(0.25 * span, 0.5 * span))

    blocks, predecessors, perturbations = [], [], []
    upper_ids = {}
    for depth, cells in enumerate(benches):
        perimeter_order = sorted(range(len(cells)),
                                 key=lambda j: (-(cells[j][0] ** 2 + cells[j][1] ** 2), j))
        occupancy = [0] * len(cells)
        for rank, j in enumerate(perimeter_order):
            occupancy[j] = 1 + 4 * rank // len(cells)
        ids = {}
        for j, (x, y) in enumerate(cells):
            block_id = len(blocks) + 1
            ids[f'{x},{y}'] = block_id
            parents = [upper_ids[f'{x + dx},{y + dy}'] for dx, dy in _STENCIL] if depth else []
            predecessors.append(sorted(parents))
            noise = rng.uniform(-0.15, 0.15)
            perturbations.append(noise)
            distance_sq = ((x - centre[0]) / radii[0]) ** 2 + ((y - centre[1]) / radii[1]) ** 2
            density = rng.choices([2.692, 2.864, 2.896], weights=[2, 7, 1], k=1)[0]
            blocks.append({'id': block_id, 'x': x, 'y': y, 'depth': depth,
                           'width_m': width, 'height_m': 5, 'occupied_quarters': occupancy[j],
                           'density': density, 'score': -distance_sq + 0.15 * depth + noise,
                           'grades': [0.0] * 4, 'grade_factors': []})
        upper_ids = ids

    barren = 4 * n // 115
    marginal = max(1, n // 115)
    ranked = sorted(range(n), key=lambda i: (blocks[i]['score'], blocks[i]['id']))
    for rank, i in enumerate(ranked):
        block = blocks[i]
        for q in range(block['occupied_quarters']):
            if rank < barren:
                grade = 0.0
            elif rank < barren + marginal:
                grade = 0.30
            else:
                factor = rng.uniform(0.85, 1.15)
                block['grade_factors'].append(factor)
                grade = (0.65 + 9 * (rank / (n - 1)) ** 2) * factor
            block['grades'][q] = grade

    tonnages, cash_flows = [], []
    discounts = [1.10 ** (1.5 * (t + 1)) for t in range(periods)]
    for block in blocks:
        occupied = block['occupied_quarters']
        qualifying = [g for g in block['grades'][:occupied] if g >= 0.25]
        # Each quarter occupies 115000/(4*N) cubic metres. Round each total once, half up.
        mass_numerator = 115 * round(1000 * block['density'])
        rock, ore = [(count * mass_numerator + 2 * n) // (4 * n)
                     for count in (occupied, len(qualifying))]
        tonnages.append([rock, ore])
        grams = ore * sum(qualifying) / len(qualifying) if qualifying else 0.0
        net = 60 * 0.90 * grams - 5 * rock - 15 * ore
        cash_flows.append([net / discount for discount in discounts])

    capacities, witness = _equipment(tonnages, periods, margin)
    return {'num_blocks': n, 'num_periods': periods, 'period_durations_years': durations,
            'attribute_names': ['rock', 'ore'], 'blocks': blocks, 'immediate_predecessors': predecessors,
            'block_tonnages': tonnages, 'period_capacities': capacities, 'discounted_cash_flows': cash_flows,
            'geology': {'centre': centre, 'radii': radii, 'perturbations': perturbations},
            'feasibility_witness': witness}


def build_model(data: dict) -> pyscipopt.Model:
    model = pyscipopt.Model('pit')
    blocks = range(data['num_blocks'])
    periods = range(data['num_periods'])
    x = [[model.addVar(name=_name(i, t), vtype='B', lb=0, ub=1) for t in periods] for i in blocks]
    extracted = [[x[i][t] - (x[i][t - 1] if t else 0) for t in periods] for i in blocks]
    for i in blocks:
        for t in range(1, data['num_periods']):
            model.addCons(x[i][t - 1] <= x[i][t], name=f'persistence_{i + 1}_{t + 1}')
        for parent in data['immediate_predecessors'][i]:
            for t in periods:
                model.addCons(x[i][t] <= x[parent - 1][t], name=f'slope_{i + 1}_{parent}_{t + 1}')
    for t in periods:
        for a, limit in enumerate(data['period_capacities'][t]):
            terms = [data['block_tonnages'][i][a] * extracted[i][t]
                     for i in blocks if data['block_tonnages'][i][a]]
            if terms:
                model.addCons(pyscipopt.quicksum(terms) <= limit, name=f'capacity_{t + 1}_{a}')
    model.setObjective(pyscipopt.quicksum(data['discounted_cash_flows'][i][t] * extracted[i][t]
                                          for i in blocks for t in periods), 'maximize')
    return model


def solution_from_model(data, values) -> dict:
    return {'mined_by_period': [[int(values[_name(i, t)] >= 0.5) for t in range(data['num_periods'])]
                                for i in range(data['num_blocks'])]}


def model_from_solution(data, solution) -> dict:
    status = solution['mined_by_period']
    return {_name(i, t): status[i][t] for i in range(data['num_blocks']) for t in range(data['num_periods'])}
