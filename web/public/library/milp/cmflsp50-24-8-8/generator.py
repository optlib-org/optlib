"""Capacitated multi-family lot sizing on a shared line.

The supplied benchmark structure specifies the variable and row groups. The
supplied formulation interprets them as exact-requirement intervals and two
levels of setup. Plant inputs, prices, and the witness calendar are synthetic.
"""
import math
import random
import pyscipopt


parameter_schema = [
    {'name': 'items', 'type': 'integer', 'default': 50, 'minimum': 4, 'maximum': 400, 'role': 'size', 'description': 'Number of distinct products sharing the line. Family count grows with the product assortment.'},
    {'name': 'utilization', 'type': 'number', 'default': 0.95, 'minimum': 0.70, 'maximum': 0.95, 'role': 'difficulty', 'description': 'Fraction of the fixed 1722.2 line-minutes available as the peak workload budget for the planted calendar. Raw workloads below the budget retain their original scale.'}
]

DATA_FIELDS = {
    'N': 'Number of items, numbered 1 through N.',
    'F': 'Number of tooling families, numbered 1 through F.',
    'T': 'Number of production periods, numbered 1 through T.',
    'family': 'family[i-1] is the one-based tooling family ID of item i.',
    'd': 'd[i-1][r-1] is demand for item i in period r, in units requiring one line-minute each.',
    'a': 'a[i-1] is the line-minutes required for one setup of item i.',
    'A': 'A[f-1] is the line-minutes required for one setup of family f.',
    'C': 'Available line-minutes in each production period.',
    'h': 'h[i-1] is the currency charged per unit of item i carried for one period.',
    'k': 'k[i-1] is the currency charged for one setup of item i.',
    'K': 'K[f-1] is the currency charged for one setup of family f.'
}

SOLUTION_FIELDS = {
    'lot_fractions': 'List of [i,s,e,fraction] for nonzero lots, including selected empty lots. The fraction of each demand from s through e is produced in s for item i. Indices are one-based.',
    'item_setups': 'List of active [i,s] item and period pairs, including unused setups. Indices are one-based.',
    'family_setups': 'List of active [f,s] family and period pairs, including unused setups. Indices are one-based.'
}


def _intervals(demand):
    for s in range(1, len(demand) + 1):
        quantity = 0.0
        unit_periods = 0.0
        for e in range(s, len(demand) + 1):
            quantity += demand[e - 1]
            unit_periods += (e - s) * demand[e - 1]
            yield s, e, quantity, unit_periods


def _lot_name(i, s, e, has_holding):
    stem = 'x' if has_holding else 'w'
    return f'{stem}_{i}_{s}_{e}'


def _quantile_draw(rng, low, middle, high):
    u = 2 * rng.random()
    if u < 1:
        return low * (middle / low) ** u
    return middle * (high / middle) ** (u - 1)


def _plant(starts, active, family, periods):
    lots = []
    items = []
    family_days = [set() for _ in range(max(family))]
    for i, dates in enumerate(starts):
        for s, following in zip(dates, dates[1:] + [periods + 1]):
            if any(active[i][s - 1:following - 1]):
                lots.append([i + 1, s, following - 1, 1.0])
                items.append([i + 1, s])
                family_days[family[i] - 1].add(s)
    families = [[f, s] for f, dates in enumerate(family_days, 1) for s in sorted(dates)]
    return {'lot_fractions': lots, 'item_setups': items, 'family_setups': families}


def _loads(demand, item_time, family_time, plan):
    loads = [0.0] * len(demand[0])
    for i, s, e, fraction in plan['lot_fractions']:
        loads[s - 1] += fraction * sum(demand[i - 1][s - 1:e])
    for i, s in plan['item_setups']:
        loads[s - 1] += item_time[i - 1]
    for f, s in plan['family_setups']:
        loads[s - 1] += family_time[f - 1]
    return loads


def _calendar(rng, n, family_count, periods, budget):
    order = list(range(n))
    rng.shuffle(order)
    labels = list(range(1, family_count + 1))
    weights = [rng.uniform(0.5, 1.5) for _ in labels]
    assignments = labels + rng.choices(labels, weights=weights, k=n - family_count)
    family = [0] * n
    for i, f in zip(order, assignments):
        family[i] = f

    rng.shuffle(order)
    first = [1] * n
    for rank, i in enumerate(order):
        midpoint = (rank + 0.5) / n
        first[i] += sum(midpoint >= share for share in (0.40, 0.50, 0.60, 0.70))
    idle = [0] * n
    days = list(range(7, 23))
    for j, i in enumerate(rng.sample(order, round(0.28 * n))):
        if j % len(days) == 0:
            rng.shuffle(days)
        idle[i] = days[j % len(days)]
    active = [[r >= first[i] and r != idle[i] for r in range(1, periods + 1)] for i in range(n)]
    floors = [[(1.47 if r == periods else 0.86) if ordered else 0.0
               for r, ordered in enumerate(row, 1)] for row in active]

    parity = [rng.randrange(2) for _ in labels]
    starts = []
    for i, f in enumerate(family):
        later = [s for s in range(first[i] + 1, periods + 1) if s % 2 == parity[f - 1]]
        starts.append([first[i]] + later)
    plan = _plant(starts, active, family, periods)
    minimum = _loads(floors, [1.47] * n, [1.47] * family_count, plan)
    if max(minimum) > budget:
        # Every item with a period-one order is in the odd group.
        odd = set(order[:(n + 1) // 2])
        starts = [list(range(1 if i in odd else 2, periods + 1, 2)) for i in range(n)]
        plan = _plant(starts, active, family, periods)
        minimum = _loads(floors, [1.47] * n, [1.47] * family_count, plan)
    return family, floors, plan, minimum


def _raw_orders(rng, family, floors):
    periods = len(floors[0])
    dates = [[i, r] for i, row in enumerate(floors) for r in range(periods - 1) if row[r] > 0]
    smallest, small = rng.sample(dates, 2)
    final_item = rng.randrange(len(family))
    phases = [rng.uniform(0, 2 * math.pi) for _ in range(max(family))]
    demand = []
    for i, f in enumerate(family):
        base = math.exp(rng.uniform(math.log(8), math.log(42)))
        row = []
        for r, floor in enumerate(floors[i]):
            if floor == 0 or [i, r] == smallest or (i == final_item and r == periods - 1):
                units = floor
            elif [i, r] == small:
                units = rng.uniform(floor, 1.47)
            else:
                season = 1 + 0.20 * math.sin(2 * math.pi * (r + 1) / 12 + phases[f - 1])
                units = min(46.11, max(floor, base * season * rng.uniform(0.75, 1.25)))
            row.append(units)
        demand.append(row)
    return demand


def _holding_rates(rng, demand):
    relative = [math.exp(rng.uniform(math.log(0.45), math.log(2.2))) for _ in demand]
    costs = []
    bounds = []
    for rate, row in zip(relative, demand):
        positive = [g for _, _, _, g in _intervals(row) if g > 0]
        costs.extend(rate * g for g in positive)
        bounds.append([145.6637 / min(positive), 11083429.1 / max(positive)])
    costs.sort()
    size = len(costs)
    median = (costs[(size - 1) // 2] + costs[size // 2]) / 2
    scale = 260926.47865 / median
    return [min(high, max(low, rate * scale)) for rate, (low, high) in zip(relative, bounds)]


def generate_data(seed: int, profile: dict) -> dict:
    rng = random.Random(seed)
    n = int(profile['items'])
    utilization = float(profile['utilization'])
    periods = 24
    family_count = max(1, round(8 * n / 50))
    capacity = 1722.2
    budget = utilization * capacity
    family, floors, plan, minimum = _calendar(rng, n, family_count, periods, budget)
    raw_demand = _raw_orders(rng, family, floors)
    item_time = [_quantile_draw(rng, 1.47, 24.52, 55) for _ in range(n)]
    family_time = [_quantile_draw(rng, 35, 89.9, 239.19) for _ in range(family_count)]
    raw_load = _loads(raw_demand, item_time, family_time, plan)
    # Linearity gives load = minimum + scale * (raw_load - minimum) in each start period.
    limits = [(budget - base) / (load - base) for base, load in zip(minimum, raw_load) if load > base]
    scale = min([1.0] + limits)
    demand = [[floor + scale * (v - floor) for floor, v in zip(floor_row, raw_row)]
              for floor_row, raw_row in zip(floors, raw_demand)]
    data = {
        'N': n, 'F': family_count, 'T': periods, 'family': family, 'd': demand,
        'a': [1.47 + scale * (v - 1.47) for v in item_time],
        'A': [1.47 + scale * (v - 1.47) for v in family_time], 'C': capacity,
        'k': [round(_quantile_draw(rng, 12250.33, 53718.765, 174989.73), 2) for _ in range(n)],
        'K': [round(_quantile_draw(rng, 201722.07, 341407.685, 485311.56), 2) for _ in range(family_count)],
        'h': _holding_rates(rng, demand)
    }
    data['feasibility_witness'] = model_from_solution(data, plan)
    return data


def build_model(data: dict) -> pyscipopt.Model:
    model = pyscipopt.Model('cmflsp')
    periods = data['T']
    objective = []
    capacity = [[] for _ in range(periods)]
    family_vars = []
    for f in range(1, data['F'] + 1):
        row = []
        for s in range(1, periods + 1):
            z = model.addVar(name=f'z_{f}_{s}', vtype='B', lb=0, ub=1)
            row.append(z)
            objective.append(data['K'][f - 1] * z)
            capacity[s - 1].append(data['A'][f - 1] * z)
        family_vars.append(row)

    for i, demand in enumerate(data['d'], 1):
        starts = [[] for _ in range(periods)]
        coverage = [[] for _ in range(periods)]
        for s, e, quantity, g in _intervals(demand):
            lot = model.addVar(name=_lot_name(i, s, e, g > 0), vtype='C', lb=0, ub=1)
            starts[s - 1].append(lot)
            if g > 0:
                objective.append((data['h'][i - 1] * g) * lot)
            if quantity > 0:
                capacity[s - 1].append(quantity * lot)
            for r in range(s - 1, e):
                if demand[r] > 0:
                    coverage[r].append(lot)
        f = data['family'][i - 1]
        for s, lots in enumerate(starts, 1):
            y = model.addVar(name=f'y_{i}_{s}', vtype='B', lb=0, ub=1)
            objective.append(data['k'][i - 1] * y)
            capacity[s - 1].append(data['a'][i - 1] * y)
            model.addCons(y - family_vars[f - 1][s - 1] <= 0, name=f'familysetup_{i}_{s}')
            if s == periods:
                model.addCons(lots[0] - y <= 0, name=f'lastsetup_{i}')
            else:
                model.addCons(pyscipopt.quicksum(lots) - y <= 0, name=f'lotsetup_{i}_{s}')
        for r, terms in enumerate(coverage, 1):
            if terms:
                model.addCons(pyscipopt.quicksum(terms) == 1, name=f'balance_{i}_{r}')

    for s, terms in enumerate(capacity, 1):
        name = 'lastcapacity' if s == periods else f'capacity_{s}'
        model.addCons(pyscipopt.quicksum(terms) <= data['C'], name=name)
    model.setObjective(pyscipopt.quicksum(objective), 'minimize')
    return model


def _decisions(data):
    for i, row in enumerate(data['d'], 1):
        for s, e, _, g in _intervals(row):
            yield 'lot_fractions', [i, s, e], _lot_name(i, s, e, g > 0)
    for field, stem, count in [('item_setups', 'y', data['N']), ('family_setups', 'z', data['F'])]:
        for j in range(1, count + 1):
            for s in range(1, data['T'] + 1):
                yield field, [j, s], f'{stem}_{j}_{s}'


def solution_from_model(data, values) -> dict:
    solution = {field: [] for field in SOLUTION_FIELDS}
    for field, indices, name in _decisions(data):
        value = values[name]
        if field == 'lot_fractions':
            if value > 0:
                solution[field].append(indices + [float(value)])
        elif value > 0.5:
            solution[field].append(indices)
    return solution


def model_from_solution(data, solution) -> dict:
    values = {name: 0 for _, _, name in _decisions(data)}
    for i, s, e, fraction in solution['lot_fractions']:
        has_holding = any(data['d'][i - 1][s:e])
        values[_lot_name(i, s, e, has_holding)] = float(fraction)
    for i, s in solution['item_setups']:
        values[f'y_{i}_{s}'] = 1
    for f, s in solution['family_setups']:
        values[f'z_{f}_{s}'] = 1
    return values
