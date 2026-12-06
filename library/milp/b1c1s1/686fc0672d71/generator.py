import random
from pyscipopt import Model, quicksum


parameter_schema = {
    'product_pairs': {'type': 'integer', 'default': 8, 'minimum': 1, 'maximum': 64, 'role': 'size', 'description': 'Number of pairs of finished-product variants.'},
    'demand_load': {'type': 'number', 'default': 0.9, 'minimum': 0.6, 'maximum': 1.0, 'role': 'difficulty', 'description': 'Maximum share of residual workstation capacity for planted orders. Order volumes are calibrated at a load of 0.9.'}
}

DATA_FIELDS = {
    'periods': 'Number of production periods. Chronological list position k represents period k+1.',
    'items': 'items[i] describes item i by zero-based product, pair and bay IDs, role (F finished, I intermediate, A/B/C components), immediate parent item ID or null, resource ID, processing time a in resource-time units per item unit, holding rate h in currency per unit-period, and required tool IDs. Each parent unit consumes one unit of each child.',
    'resources': 'resources[r] describes workstation r by bay ID, workstation type and capacity C in resource-time units per period.',
    'tools': 'tools[g] describes tool g by bay ID, tool type, setup cost f in currency per activation, assembly resource ID and assembly time b in resource-time units per activation.',
    'peak_phase': 'peak_phase[j] is the peak order phase of pair j, from 0 to 3, with phase 0 in period two and a four-period cycle.',
    'base_orders': 'base_orders[p][k] is the provisional order in units for finished product p in period k+1 at the reference load, before rounding, peak adjustment and scaling.',
    'demand': 'demand[p][k] is the firm external demand in whole units of finished product p in period k+1. Finished item IDs equal product IDs.',
    'lot_limit': 'Maximum units of a tooling-dependent item per period at full authorization.'
}

SOLUTION_FIELDS = {
    'production': 'production[i][k] is the number of units of item i completed or received in period k+1.',
    'setups': 'setups[g][k] is 1 if tool g is set up in period k+1 and 0 otherwise, including activations of idle tools.'
}

HOLDING = {
    'F': [5, 5, 5, 5, 6.27, 6.27, 6.50, 6.50],
    'I': [3, 3, 3, 3.25, 3.75, 4.25, 4.50, 4.75],
    'A': [0.75, 0.95, 1.08, 1.20, 1.32, 1.50, 2.50, 3],
    'B': [0.10, 0.20, 0.20, 0.25, 0.25, 0.25, 0.50, 0.50],
    'C': [0.02, 0.02, 0.02, 0.02, 0.05, 0.05, 0.05, 0.10]
}

REFERENCE_ORDER_LOAD = 0.9


def _name(family, entity, k):
    return f'{family}_{entity}_{k + 1}'


def generate_data(seed: int, profile: dict) -> dict:
    rng = random.Random(seed)
    pairs = int(profile['product_pairs'])
    load_share = float(profile['demand_load'])
    products = 2 * pairs
    bays = (pairs + 7) // 8
    periods = 16
    resources = []
    for bay in range(bays):
        for kind, capacity in [('receiving1', 120), ('receiving2', 120), ('fabrication', 7500), ('assembly', 400)]:
            resources.append({'bay': bay, 'type': kind, 'C': capacity})

    tools = []
    for p in range(products):
        bay = p // 16
        cycle = (p // 2) % 4
        cost = [10, 30, 500, 600][cycle] if p % 2 else 50
        time = [10, 20, 40, 0][cycle] if p % 2 else 2
        tools.append({'bay': bay, 'type': 'die', 'f': cost, 'resource': 4 * bay + 3, 'b': time})
    for bay in range(bays):
        for kind, cost in [('fixture1', 800), ('fixture2', 1200)]:
            tools.append({'bay': bay, 'type': kind, 'f': cost, 'resource': 4 * bay + 3, 'b': 0})
    witness = {_name('u', g, k): 1 for g in range(len(tools)) for k in range(periods)}

    items = []
    for role in ['F', 'I', 'A', 'B', 'C']:
        for p in range(products):
            if p % 8 == 0:
                grades = HOLDING[role].copy()
                rng.shuffle(grades)
            pair = p // 2
            bay = pair // 8
            variant = p % 2
            fixture = products + 2 * bay
            parent = p
            resource = 4 * bay + 2
            time = 1
            required = [p]
            if role == 'F':
                parent = None
                resource = 4 * bay + 3
                required = [p, fixture, fixture + 1]
            elif role == 'I':
                time = 2 if variant else 50
                required = [p] if variant else [fixture]
            elif role == 'A':
                if variant == 0 and pair % 8 < 6:
                    time = 0.5
            elif role == 'B':
                parent = products + p
                # In a one-pair bay each receiving station handles both B and C for its variant.
                if pairs - 8 * bay == 1:
                    resource = 4 * bay + variant
            else:
                parent = products + p
                resource = 4 * bay + variant
                time = 1 if variant else 0.2
                required = []
            items.append({'product': p, 'pair': pair, 'bay': bay, 'role': role, 'parent': parent, 'resource': resource, 'a': time, 'h': grades[p % 8], 'tools': required})

    phase = [rng.randrange(4) for pair in range(pairs)]
    base = [[0.0] + [rng.triangular(0, 25, 0) for k in range(1, periods)] for p in range(products)]
    demand = [[0] * periods for p in range(products)]
    for k in range(1, periods):
        lots = []
        for p in range(products):
            peak = (k - 1) % 4 == phase[p // 2]
            lots.append(min(25, round(base[p][k]) + 4 * peak))
        loads = [0.0] * len(resources)
        reserved = [0] * len(resources)
        for item in items:
            loads[item['resource']] += item['a'] * lots[item['product']]
        for g, tool in enumerate(tools):
            reserved[tool['resource']] += tool['b'] * witness[_name('u', g, k)]
        scale = [load_share / REFERENCE_ORDER_LOAD] * bays
        for r, station in enumerate(resources):
            if loads[r] > 0:
                bay = station['bay']
                available = station['C'] - reserved[r]
                scale[bay] = min(scale[bay], load_share * available / loads[r])
        for p, lot in enumerate(lots):
            demand[p][k] = min(25, int(scale[p // 16] * lot))
    return {'periods': periods, 'items': items, 'resources': resources, 'tools': tools, 'peak_phase': phase, 'base_orders': base, 'demand': demand, 'lot_limit': 480, 'feasibility_witness': witness}


def build_model(data: dict) -> Model:
    model = Model('lotsizing')
    periods = range(data['periods'])
    items = data['items']
    tools = data['tools']
    resources = data['resources']
    s, x, y, u = {}, {}, {}, {}
    costs = []
    routed = [[] for station in resources]
    charged = [[] for station in resources]
    for g, tool in enumerate(tools):
        if tool['b'] > 0:
            charged[tool['resource']].append(g)
        for k in periods:
            u[g, k] = model.addVar(name=_name('u', g, k), vtype='B', lb=0, ub=1)
            costs.append(tool['f'] * u[g, k])
    for i, item in enumerate(items):
        routed[item['resource']].append(i)
        for k in periods:
            s[i, k] = model.addVar(name=_name('s', i, k), vtype='C', lb=0, ub=None)
            x[i, k] = model.addVar(name=_name('x', i, k), vtype='C', lb=0, ub=None)
            costs.append(item['h'] * s[i, k])
            if item['tools']:
                y[i, k] = model.addVar(name=_name('y', i, k), vtype='C', lb=0, ub=None)
                model.addCons(x[i, k] - data['lot_limit'] * y[i, k] <= 0, name=_name('lotlimit', i, k))
                for g in item['tools']:
                    model.addCons(y[i, k] - u[g, k] <= 0, name=f'tooling_{i}_{g}_{k + 1}')
    for i, item in enumerate(items):
        parent = item['parent']
        for k in periods:
            opening_stock = s[i, k - 1] if k else 0
            balance = x[i, k] + opening_stock - s[i, k]
            if parent is not None:
                model.addCons(balance - x[parent, k] == 0, name=_name('component', i, k))
            elif k == 0:
                model.addCons(balance == 0, name=f'opening_{i}')
            else:
                model.addCons(balance == data['demand'][item['product']][k], name=_name('demand', i, k))
    for r, station in enumerate(resources):
        family = 'assembly' if station['type'] == 'assembly' else 'processing'
        for k in periods:
            terms = [items[i]['a'] * x[i, k] for i in routed[r]]
            terms.extend(tools[g]['b'] * u[g, k] for g in charged[r])
            if terms:
                model.addCons(quicksum(terms) <= station['C'], name=_name(family, r, k))
    model.setObjective(quicksum(costs), 'minimize')
    return model


def solution_from_model(data, values) -> dict:
    periods = range(data['periods'])
    return {
        'production': [[float(values[_name('x', i, k)]) for k in periods] for i in range(len(data['items']))],
        'setups': [[int(round(values[_name('u', g, k)])) for k in periods] for g in range(len(data['tools']))]
    }


def model_from_solution(data, solution) -> dict:
    production = solution['production']
    values = {_name('u', g, k): on for g, row in enumerate(solution['setups']) for k, on in enumerate(row)}
    for i, item in enumerate(data['items']):
        parent = item['parent']
        use = data['demand'][item['product']] if parent is None else production[parent]
        stock = 0.0
        for k, quantity in enumerate(production[i]):
            stock = stock + quantity - use[k]
            values[_name('x', i, k)] = quantity
            values[_name('s', i, k)] = stock
            if item['tools']:
                values[_name('y', i, k)] = quantity / data['lot_limit']
    return values
