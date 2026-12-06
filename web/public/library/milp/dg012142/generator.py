import math
import random
from pyscipopt import Model, quicksum


parameter_schema = [
    {'name': 'num_items', 'type': 'integer', 'default': 40, 'minimum': 8, 'maximum': 320, 'role': 'size', 'description': 'Number of manufactured items.'},
    {'name': 'regular_time_ratio', 'type': 'number', 'default': 0.95, 'minimum': 0.75, 'maximum': 1.25, 'role': 'difficulty', 'description': 'Regular capacity as a fraction of mean lot-for-lot machine load.'}
]

DATA_FIELDS = {
    'num_items': 'Count of manufactured items, including parts, modules and finished products.',
    'num_periods': 'Count of planning periods in chronological order.',
    'num_machines': 'Count of separately capacitated machines.',
    'end_items': 'List of zero-based finished-product item indices with external orders.',
    'demand': 'demand[str(i)][t] is the external order for finished product i due in period t, in item units.',
    'component_requirements': 'Row i lists [j, r] for each immediate successor j consuming r units of i per unit of j. An omitted link consumes zero.',
    'initial_inventory': 'Entry i is the stock of item i before period zero, in item units.',
    'setup_costs': 'Entry i is the cost per setup of item i, in monetary units.',
    'holding_costs': 'Entry i is the cost per unit of item i in closing stock per period, in monetary units.',
    'processing_times': 'Entry [i][k] is the time used on machine k per unit produced of item i.',
    'setup_times': 'Entry [i][k] is the time used on machine k per setup of item i.',
    'machine_capacities': 'Entry k is the regular time available on machine k in each period, in time units.',
    'overtime_costs': 'Entry k is the price of one additional time unit on machine k, in monetary units.',
    'item_attributes': 'Record i gives zero-based cell and machine indices, stage (0 part, 1 module, 2 finished), cycle_time in time units per item, fixture_duration in time units per setup, crew_rate in money per time unit, carrying_tariff in money per item unit per period, and opening_stock_fraction of first-period gross requirements. Finished products also have baseline_order in item units, peak_phase in periods modulo four, and order_deviations[t] in item units.'
}

SOLUTION_FIELDS = {
    'production': 'production[i][t] is the quantity of item i produced in period t, in item units.',
    'setup': 'setup[i][t] is 1 if item i is set up in period t and 0 otherwise, including setups authorizing zero production.',
    'inventory': 'inventory[i][t] is the closing stock of item i in period t, in item units.',
    'overtime': 'overtime[k][t] is the additional time purchased on machine k in period t, in time units.'
}

_FAMILIES = {'production': 'x', 'setup': 'y', 'inventory': 's', 'overtime': 'o'}


def _name(family, i, t):
    return f'{family}_{i}_{t}'


def _zeros(rows, columns):
    return [[0] * columns for _ in range(rows)]


def _add_installation(links, rng, component, successor):
    units = 2 if rng.randrange(4) == 0 else 1
    links[component].append([successor, units])


def _connect(links, rng, lower, upper):
    lower = lower.copy()
    upper = upper.copy()
    rng.shuffle(lower)
    rng.shuffle(upper)
    for p, i in enumerate(lower):
        j = upper[p % len(upper)]
        _add_installation(links, rng, i, j)
        if len(upper) > 1 and (p == 0 or rng.randrange(4) == 0):
            second = rng.choice([other for other in upper if other != j])
            _add_installation(links, rng, i, second)


def _lot_for_lot(data, opening_stock):
    n = data['num_items']
    periods = data['num_periods']
    lots = _zeros(n, periods)
    stock = _zeros(n, periods)
    order = sorted(range(n), key=lambda i: data['item_attributes'][i]['stage'], reverse=True)
    for i in order:
        opening = opening_stock[i]
        orders = data['demand'].get(str(i))
        for t in range(periods):
            need = orders[t] if orders is not None else sum(r * lots[j][t] for j, r in data['component_requirements'][i])
            lots[i][t] = max(0, need - opening)
            stock[i][t] = opening + lots[i][t] - need
            opening = stock[i][t]
    return lots, stock


def generate_data(seed: int, profile: dict) -> dict:
    rng = random.Random(seed)
    n = int(profile['num_items'])
    ratio = float(profile['regular_time_ratio'])
    periods = 16
    cell_count = (n + 19) // 20
    machines = 3 * cell_count
    attributes = []
    cells = []
    ends = []
    demand = {}
    links = [[] for _ in range(n)]
    processing = _zeros(n, machines)
    setup_times = _zeros(n, machines)
    tariffs = [[1, 2], [2, 3, 6], [3, 6, 12]]
    multipliers = [1.5, 1, 0.7, 1]
    for c in range(cell_count):
        size = n // cell_count + int(c < n % cell_count)
        finished = size // 4
        modules = size // 3
        groups = []
        for stage, count in enumerate([size - finished - modules, modules, finished]):
            machine = 3 * c + stage
            group = list(range(len(attributes), len(attributes) + count))
            groups.append(group)
            for i in group:
                a = {'cell': c, 'stage': stage, 'machine': machine,
                     'cycle_time': 2 if rng.randrange(4) == 0 else 1,
                     'fixture_duration': rng.choice([20, 30, 40, 50]),
                     'crew_rate': rng.choice([40, 60, 80]),
                     'carrying_tariff': rng.choice(tariffs[stage]),
                     'opening_stock_fraction': rng.choice([0, 0.25, 0.5])}
                processing[i][machine] = a['cycle_time']
                setup_times[i][machine] = a['fixture_duration']
                if stage == 2:
                    ends.append(i)
                    base = rng.randint(18, 60)
                    phase = rng.randrange(4)
                    deviations = [rng.randint(-8, 8) for _ in range(periods)]
                    a.update(baseline_order=base, peak_phase=phase, order_deviations=deviations)
                    demand[str(i)] = [round(base * multipliers[(t - phase) % 4]) + deviations[t] for t in range(periods)]
                attributes.append(a)
        cells.append(groups)
        _connect(links, rng, groups[0], groups[1])
        _connect(links, rng, groups[1], groups[2])
    if cell_count > 1:
        for c, groups in enumerate(cells):
            neighbor = cells[(c + 1) % cell_count]
            _add_installation(links, rng, rng.choice(groups[0]), rng.choice(neighbor[1]))
    data = {'num_items': n, 'num_periods': periods, 'num_machines': machines,
            'end_items': ends, 'demand': demand, 'component_requirements': links,
            'setup_costs': [a['crew_rate'] * a['fixture_duration'] for a in attributes],
            'holding_costs': [a['carrying_tariff'] for a in attributes],
            'processing_times': processing, 'setup_times': setup_times,
            'overtime_costs': [10000] * machines, 'item_attributes': attributes}
    gross, _ = _lot_for_lot(data, [0] * n)
    initial = [math.floor(a['opening_stock_fraction'] * gross[i][0]) for i, a in enumerate(attributes)]
    data['initial_inventory'] = initial
    lots, stock = _lot_for_lot(data, initial)
    setups = [[int(q > 0) for q in row] for row in lots]
    loads = _zeros(machines, periods)
    for i, a in enumerate(attributes):
        k = a['machine']
        for t in range(periods):
            loads[k][t] += processing[i][k] * lots[i][t] + setup_times[i][k] * setups[i][t]
    capacities = [math.ceil(ratio * (sum(row) / periods)) for row in loads]
    data['machine_capacities'] = capacities
    overtime = [[max(0, load - capacities[k]) for load in row] for k, row in enumerate(loads)]
    plan = {'production': lots, 'setup': setups, 'inventory': stock, 'overtime': overtime}
    data['feasibility_witness'] = model_from_solution(data, plan)
    return data


def _variables(model, family, bounds, kind):
    return [[model.addVar(name=_name(family, i, t), vtype=kind, lb=0, ub=limit)
             for t, limit in enumerate(row)] for i, row in enumerate(bounds)]


def build_model(data: dict) -> Model:
    model = Model('lot_sizing')
    n = data['num_items']
    periods = data['num_periods']
    machines = data['num_machines']
    initial = data['initial_inventory']
    processing = data['processing_times']
    setup_times = data['setup_times']
    capacities = data['machine_capacities']
    gross, _ = _lot_for_lot(data, [0] * n)
    lot_limit = [[sum(row[t:]) for t in range(periods)] for row in gross]
    stock_limit = [[initial[i] + sum(row[:t + 1]) for t in range(periods)] for i, row in enumerate(lot_limit)]
    routed = [[i for i in range(n) if processing[i][k] or setup_times[i][k]] for k in range(machines)]
    overtime_limit = [[max(0, sum(processing[i][k] * lot_limit[i][t] + setup_times[i][k] for i in items) - capacities[k])
                       for t in range(periods)] for k, items in enumerate(routed)]
    x = _variables(model, 'x', lot_limit, 'C')
    y = _variables(model, 'y', [[1] * periods for _ in range(n)], 'B')
    s = _variables(model, 's', stock_limit, 'C')
    o = _variables(model, 'o', overtime_limit, 'C')
    ends = set(data['end_items'])
    for i in range(n):
        for t in range(periods):
            opening = initial[i] if t == 0 else s[i][t - 1]
            available = opening + x[i][t] - s[i][t]
            if i in ends:
                model.addCons(available == data['demand'][str(i)][t], name=_name('service', i, t))
            else:
                terms = [r * x[j][t] for j, r in data['component_requirements'][i]]
                need = quicksum(terms) if terms else 0
                model.addCons(available == need, name=_name('material', i, t))
            model.addCons(x[i][t] <= lot_limit[i][t] * y[i][t], name=_name('link', i, t))
    for k, items in enumerate(routed):
        for t in range(periods):
            terms = [processing[i][k] * x[i][t] + setup_times[i][k] * y[i][t] for i in items]
            if terms:
                model.addCons(quicksum(terms) <= capacities[k] + o[k][t], name=_name('capacity', k, t))
    item_cost = quicksum(data['setup_costs'][i] * y[i][t] + data['holding_costs'][i] * s[i][t]
                         for i in range(n) for t in range(periods))
    overtime_cost = quicksum(data['overtime_costs'][k] * o[k][t] for k in range(machines) for t in range(periods))
    model.setObjective(item_cost + overtime_cost, 'minimize')
    return model


def solution_from_model(data, values) -> dict:
    solution = {}
    for field, family in _FAMILIES.items():
        rows = data['num_machines'] if field == 'overtime' else data['num_items']
        solution[field] = [[values[_name(family, i, t)] for t in range(data['num_periods'])] for i in range(rows)]
    return solution


def model_from_solution(data, solution) -> dict:
    return {_name(family, i, t): value for field, family in _FAMILIES.items()
            for i, row in enumerate(solution[field]) for t, value in enumerate(row)}
