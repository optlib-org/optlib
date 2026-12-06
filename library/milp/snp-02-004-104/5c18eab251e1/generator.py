import math
import random
import collections
import pyscipopt


parameter_schema = [
    {'name': 'product_lines', 'type': 'integer', 'default': 12, 'minimum': 1, 'maximum': 96, 'role': 'size', 'description': 'Number of lines with one intermediate and two finished products each.'},
    {'name': 'alternative_sources', 'type': 'integer', 'default': 1, 'minimum': 0, 'maximum': 2, 'role': 'difficulty', 'description': 'Additional upstream districts contracted by each receiving site.'},
    {'name': 'capacity_factor', 'type': 'number', 'default': 0.95, 'minimum': 0.65, 'maximum': 1.4, 'role': 'difficulty', 'description': 'Multiplier on average weekly workload for staffing each pool.'}
]

DATA_FIELDS = {
    'num_time_buckets': 'Number of weekly planning intervals.',
    'num_locations': 'Number of supply network sites.',
    'num_products': 'Number of distinct materials and finished goods.',
    'num_arcs': 'Number of directed transportation lanes.',
    'num_production_models': 'Number of site-specific production recipes.',
    'num_demands': 'Number of standing customer requests.',
    'num_resources': 'Number of shared capacity pools.',
    'time_buckets': 'At week t, [start, end] in days from horizon opening, with end exclusive.',
    'locations': 'At site l, [district, role, x, y] with coordinates in km.',
    'products': 'At product p, stage, line (-1 for common raw grades), quantity unit and weekly holding tariff per unit; stage-specific attributes give purchase tariff, raw grade and units per intermediate, or finish index and units per case.',
    'handled_products': 'Rows [l,p] identify products handled at site l.',
    'arcs': 'At lane a, [origin, destination, distance_km, service, transit_days, freight_tariff] with tariff in currency per shipped product unit.',
    'arc_products': 'Rows [a,p] identify products accepted on lane a.',
    'production_models': 'At recipe o, [plant, process, line, duration_days, equipment, minimum_run, batch_size, tariff]; run sizes are applications, zero denotes inapplicability, and tariff is currency per application.',
    'recipe_inputs': 'Rows [o,p,q] give units of product p consumed per application of recipe o.',
    'recipe_outputs': 'Rows [o,p,q] give units of product p produced per application of recipe o.',
    'procurement_options': 'Rows [l,p,t] identify available purchase receipts at site l for product p in week t.',
    'production_receipt_buckets': 'Rows [o,t,u] give the receipt week u for output of recipe o started in week t.',
    'transport_receipt_buckets': 'Rows [a,p,t,u] give the receipt week u for product p dispatched on lane a in week t.',
    'demands': 'At request d, customer site, assortment of product IDs, alternating-week phase, annual peak week, baseline units per scheduled order in assortment order, and contract class.',
    'requested_quantities': 'Rows [d,p,t,q] give units of product p due on request d in week t.',
    'initial_stock': 'Rows [l,p,q] give product units at site l immediately before week zero.',
    'resources': 'At pool r, [site, function, unit] identifies the site, operating function and unit of weekly capacity.',
    'resource_capacities': 'Rows [r,t,c] give available units of pool r in week t.',
    'resource_use': 'Rows [r,t,activity,key,c] give units of pool r consumed in week t per activity unit; key is [l,p,receipt] for buy, [o,start] for make, or [a,p,departure] for ship.',
    'minimum_production_lots': 'Rows [o,t,q] give minimum positive recipe applications per start.',
    'fixed_production_lots': 'Rows [o,t,q] give recipe applications per indivisible production batch.',
    'fixed_transport_lots': 'Rows [a,p,t,q] give product units per indivisible shipping load.',
    'procurement_costs': 'Rows [l,p,t,c] give currency per purchased product unit received.',
    'production_costs': 'Rows [o,t,c] give currency per recipe application started.',
    'transport_costs': 'Rows [a,p,t,c] give currency per product unit dispatched.',
    'holding_costs': 'Rows [l,p,t,c] give currency per product unit in ending stock for the entire week.',
    'non_delivery_penalties': 'Rows [d,p,t,c] give currency per product unit missing on its due date.'
}

SOLUTION_FIELDS = {
    'procured_quantity': 'Rows [l,p,t,q] give product units purchased for receipt at site l in week t.',
    'production_activity': 'Rows [o,t,q] give applications of recipe o started in week t.',
    'shipped_quantity': 'Rows [a,p,t,q] give product units dispatched on lane a in week t.',
    'ending_stock': 'Rows [l,p,t,q] give product units at site l at the end of week t.',
    'delivered_quantity': 'Rows [d,p,t,q] give product units delivered on request d in its due week.',
    'undelivered_quantity': 'Rows [d,p,t,q] give product units left unfulfilled on request d in its due week.',
    'production_active': 'Rows [o,t,b] give the binary run decision on minimum-lot recipe starts.',
    'production_lot_count': 'Rows [o,t,n] give the integer number of production batches started.',
    'transport_lot_count': 'Rows [a,p,t,n] give the integer number of shipping loads dispatched.'
}

_LAYOUT = [
    ['procured_quantity', 'buy', 'procurement_options', 3],
    ['production_activity', 'make', 'production_receipt_buckets', 2],
    ['shipped_quantity', 'ship', 'transport_receipt_buckets', 3],
    ['ending_stock', 'stock', 'holding_costs', 3],
    ['delivered_quantity', 'deliver', 'requested_quantities', 3],
    ['undelivered_quantity', 'miss', 'requested_quantities', 3],
    ['production_active', 'active', 'minimum_production_lots', 2],
    ['production_lot_count', 'batches', 'fixed_production_lots', 2],
    ['transport_lot_count', 'loads', 'fixed_transport_lots', 3]
]


def _name(family, key):
    return family + '_' + '_'.join(map(str, key))


def _materials(data, rng, lines):
    products = data['products']
    for price in [1, 1.1]:
        products.append({'stage': 'raw', 'line': -1, 'unit': 'material unit', 'purchase_tariff': price, 'weekly_holding': 0.1})
    for line in range(lines):
        grade = rng.randrange(2)
        usage = rng.choices([1, 1.072, 1.608, 2.01], weights=[6, 1, 1, 1])[0]
        products.append({'stage': 'intermediate', 'line': line, 'unit': 'intermediate unit', 'raw_grade': grade, 'raw_per_unit': usage, 'weekly_holding': 0.1})
        for finish in range(2):
            products.append({'stage': 'finished', 'line': line, 'unit': 'piece', 'finish': finish, 'units_per_case': 12 if line == 0 and finish == 0 else 1, 'weekly_holding': 0.1})


def _network(data, rng, alternatives):
    sites = data['locations']
    products = data['products']
    handled = []
    for district in range(4):
        for role in ['supplier', 'plant', 'depot', 'town', 'town']:
            l = len(sites)
            x = 200 * (district % 2) + rng.uniform(-20, 20)
            y = 200 * (district // 2) + rng.uniform(-20, 20)
            sites.append([district, role, x, y])
            eligible = [p for p, item in enumerate(products) if role == 'plant' or (role == 'supplier' and item['stage'] == 'raw') or (role in ['depot', 'town'] and item['stage'] == 'finished')]
            handled.append(eligible)
            data['handled_products'].extend([l, p] for p in eligible)
    for dest, (district, role, x, y) in enumerate(sites):
        if role == 'supplier':
            continue
        upstream = {'plant': 0, 'depot': 1, 'town': 2}[role]
        origins = [5 * k + upstream for k in range(4)]
        distances = [math.hypot(x - sites[l][2], y - sites[l][3]) for l in origins]
        contracted = [district]
        others = [k for k in range(4) if k != district]
        for _ in range(alternatives):
            k = rng.choices(others, weights=[1 / distances[j] for j in others])[0]
            contracted.append(k)
            others.remove(k)
        for k in contracted:
            origin = origins[k]
            local = k == district
            a = len(data['arcs'])
            data['arcs'].append([origin, dest, distances[k], 'local' if local else 'regional', 7 if local else 14, 1 if local else 1.1])
            accepted = set(handled[dest])
            data['arc_products'].extend([a, p] for p in handled[origin] if p in accepted)


def _requests_and_pools(data, rng, lines, factor):
    weeks = len(data['time_buckets'])
    # District totals in hundredths of a finished unit, by product line.
    volumes = [[0] * lines for _ in range(4)]
    contracts = ['standard', 'preferred', 'critical']
    penalties = {'standard': 100, 'preferred': 200, 'critical': 10000}
    for l, (district, role, x, y) in enumerate(data['locations']):
        if role != 'town':
            continue
        contract = rng.choices(contracts, weights=[45, 35, 20])[0]
        for finish in range(2):
            assortment = [3 + 3 * line + finish for line in range(lines)]
            phase = rng.randrange(2)
            peak = rng.randrange(52)
            baseline = [math.exp(rng.uniform(math.log(8), math.log(260))) for p in assortment]
            d = len(data['demands'])
            data['demands'].append({'location': l, 'assortment': assortment, 'phase': phase, 'peak_week': peak, 'baseline_units': baseline, 'contract': contract})
            for t in range(phase, weeks, 2):
                season = 1 + 0.3 * math.cos(2 * math.pi * (t - peak) / 52)
                for line, p in enumerate(assortment):
                    hundredths = round(100 * baseline[line] * season)
                    data['requested_quantities'].append([d, p, t, hundredths / 100])
                    data['non_delivery_penalties'].append([d, p, t, penalties[contract]])
                    volumes[district][line] += hundredths
    pools = [{} for site in data['locations']]
    for l, (district, role, x, y) in enumerate(data['locations']):
        # One unit of each finish needs one intermediate and two recipe applications.
        units = sum(volumes[district]) / (100 * weeks)
        raw = sum(n * round(1000 * data['products'][2 + 3 * i]['raw_per_unit']) for i, n in enumerate(volumes[district])) / (100000 * weeks)
        functions = {'supplier': [['receiving', raw], ['dispatch', raw]], 'plant': [['processing', 2 * units], ['dispatch', units]], 'depot': [['dispatch', units]], 'town': []}
        for function, workload in functions[role]:
            r = len(data['resources'])
            pools[l][function] = r
            data['resources'].append([l, function, 'machine-hour' if function == 'processing' else 'handling unit'])
            capacity = math.ceil(factor * workload)
            data['resource_capacities'].extend([r, t, capacity] for t in range(weeks))
    return pools


def _operations(data, pools):
    weeks = len(data['time_buckets'])
    products = data['products']
    for l, p in data['handled_products']:
        role = data['locations'][l][1]
        item = products[p]
        data['initial_stock'].append([l, p, 0])
        data['holding_costs'].extend([l, p, t, item['weekly_holding']] for t in range(weeks))
        if role == 'supplier':
            for t in range(weeks):
                key = [l, p, t]
                data['procurement_options'].append(key)
                data['procurement_costs'].append(key + [item['purchase_tariff']])
                data['resource_use'].append([pools[l]['receiving'], t, 'buy', key, 1])
        if role != 'plant' or item['stage'] == 'raw':
            continue
        line = item['line']
        kettle = item['stage'] == 'intermediate'
        minimum = 2 if kettle and line == 0 else 0
        batch = 12 if not kettle and line == 0 and item['finish'] == 0 else 0
        tariff = 1 if kettle else 1.1
        o = len(data['production_models'])
        recipe = [l, 'convert' if kettle else 'finish', line, 7, 'kettle' if kettle else 'packer', minimum, batch, tariff]
        data['production_models'].append(recipe)
        data['recipe_inputs'].append([o, item['raw_grade'], item['raw_per_unit']] if kettle else [o, 2 + 3 * line, 1])
        data['recipe_outputs'].append([o, p, 1])
        lag = recipe[3] // 7
        for t in range(weeks - lag):
            key = [o, t]
            data['production_receipt_buckets'].append(key + [t + lag])
            data['production_costs'].append(key + [tariff])
            data['resource_use'].append([pools[l]['processing'], t, 'make', key, 1])
            if minimum:
                data['minimum_production_lots'].append(key + [minimum])
            if batch:
                data['fixed_production_lots'].append(key + [batch])
    for a, p in data['arc_products']:
        origin, dest, distance, service, days, tariff = data['arcs'][a]
        lag = days // 7
        case = products[p].get('units_per_case', 1)
        case_lane = service == 'local' and dest % 5 == 3
        for t in range(weeks - lag):
            key = [a, p, t]
            data['transport_receipt_buckets'].append(key + [t + lag])
            data['transport_costs'].append(key + [tariff])
            data['resource_use'].append([pools[origin]['dispatch'], t, 'ship', key, 1])
            if case_lane and case > 1:
                data['fixed_transport_lots'].append(key + [case])


def generate_data(seed: int, profile: dict) -> dict:
    rng = random.Random(seed)
    lines = int(profile['product_lines'])
    alternatives = int(profile['alternative_sources'])
    factor = float(profile['capacity_factor'])
    data = {field: [] for field in DATA_FIELDS}
    witness = {}
    data['time_buckets'] = [[7 * t, 7 * (t + 1)] for t in range(104)]
    _materials(data, rng, lines)
    _network(data, rng, alternatives)
    pools = _requests_and_pools(data, rng, lines, factor)
    _operations(data, pools)
    for field in ['time_buckets', 'locations', 'products', 'arcs', 'production_models', 'demands', 'resources']:
        data['num_' + field] = len(data[field])
    # The idle plan carries zero opening stock forward and misses each request in full.
    for field, family, table, width in _LAYOUT:
        for row in data[table]:
            witness[_name(family, row[:width])] = row[width] if family == 'miss' else 0
    data['feasibility_witness'] = witness
    return data


def build_model(data: dict) -> pyscipopt.Model:
    model = pyscipopt.Model('supplynetwork')
    variables = {}
    capacities = {(r, t): c for r, t, c in data['resource_capacities']}
    upper = {}
    for r, t, family, key, use in data['resource_use']:
        if use > 0:
            name = _name(family, key)
            limit = capacities[r, t] / use
            upper[name] = min(limit, upper.get(name, limit))

    def variable(family, key, limit, kind='C'):
        name = _name(family, key)
        v = model.addVar(name=name, vtype=kind, lb=0, ub=limit)
        variables[name] = v
        return v

    net = collections.defaultdict(list)
    incoming_bound = collections.defaultdict(float)

    def receipt(l, p, t, v, amount, limit):
        net[l, p, t].append(amount * v)
        incoming_bound[l, p, t] += amount * limit

    for key in data['procurement_options']:
        limit = upper[_name('buy', key)]
        v = variable('buy', key, limit)
        l, p, t = key
        receipt(l, p, t, v, 1, limit)
    inputs = collections.defaultdict(list)
    outputs = collections.defaultdict(list)
    for o, p, amount in data['recipe_inputs']:
        inputs[o].append((p, amount))
    for o, p, amount in data['recipe_outputs']:
        outputs[o].append((p, amount))
    for o, t, arriving in data['production_receipt_buckets']:
        key = [o, t]
        l = data['production_models'][o][0]
        limit = upper[_name('make', key)]
        v = variable('make', key, limit)
        for p, amount in inputs[o]:
            net[l, p, t].append(-amount * v)
        for p, amount in outputs[o]:
            receipt(l, p, arriving, v, amount, limit)
    for a, p, t, arriving in data['transport_receipt_buckets']:
        key = [a, p, t]
        origin, dest = data['arcs'][a][:2]
        limit = upper[_name('ship', key)]
        v = variable('ship', key, limit)
        net[origin, p, t].append(-v)
        receipt(dest, p, arriving, v, 1, limit)
    for d, p, t, quantity in data['requested_quantities']:
        key = [d, p, t]
        delivered = variable('deliver', key, quantity)
        missing = variable('miss', key, quantity)
        model.addCons(delivered + missing == quantity, name=_name('fulfillment', key))
        net[data['demands'][d]['location'], p, t].append(-delivered)
    initial = {(l, p): q for l, p, q in data['initial_stock']}
    for l, p in data['handled_products']:
        opening = initial[l, p]
        limit = opening
        for t in range(len(data['time_buckets'])):
            key = [l, p, t]
            limit = limit + incoming_bound.get((l, p, t), 0)
            ending = variable('stock', key, limit)
            terms = net.pop((l, p, t), [])
            rhs = opening + pyscipopt.quicksum(terms) if terms else opening
            model.addCons(ending == rhs, name=_name('balance', key))
            opening = ending

    consumption = collections.defaultdict(list)
    for r, t, family, key, use in data['resource_use']:
        consumption[r, t].append(use * variables[_name(family, key)])
    for r, t, available in data['resource_capacities']:
        terms = consumption.pop((r, t), [])
        if terms:
            model.addCons(pyscipopt.quicksum(terms) <= available, name=_name('capacity', [r, t]))
    for o, t, minimum in data['minimum_production_lots']:
        key = [o, t]
        name = _name('make', key)
        active = variable('active', key, 1, 'B')
        model.addCons(variables[name] <= upper[name] * active, name=_name('activation', key))
        model.addCons(variables[name] >= minimum * active, name=_name('minimum', key))
    for table, family, count, constraint in [('fixed_production_lots', 'make', 'batches', 'batching'), ('fixed_transport_lots', 'ship', 'loads', 'loading')]:
        for row in data[table]:
            key, lot = row[:-1], row[-1]
            name = _name(family, key)
            n = variable(count, key, math.floor(upper[name] / lot), 'I')
            model.addCons(variables[name] == lot * n, name=_name(constraint, key))
    tariffs = [('buy', 'procurement_costs'), ('make', 'production_costs'), ('ship', 'transport_costs'), ('stock', 'holding_costs'), ('miss', 'non_delivery_penalties')]
    objective = pyscipopt.quicksum(row[-1] * variables[_name(family, row[:-1])] for family, table in tariffs for row in data[table])
    model.setObjective(objective, 'minimize')
    return model


def solution_from_model(data, values) -> dict:
    solution = {}
    for field, family, table, width in _LAYOUT:
        rows = []
        for record in data[table]:
            key = record[:width]
            value = values[_name(family, key)]
            q = int(round(value)) if family in ['active', 'batches', 'loads'] else float(value)
            rows.append(key + [q])
        solution[field] = rows
    return solution


def model_from_solution(data, solution) -> dict:
    return {_name(family, row[:width]): row[width] for field, family, table, width in _LAYOUT for row in solution[field]}
