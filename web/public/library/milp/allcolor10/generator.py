import random
import pyscipopt


parameter_schema = [{'name': 'num_stores', 'type': 'integer', 'default': 10, 'minimum': 1, 'maximum': 80, 'role': 'size', 'description': 'Number of stores served by the shared box configurations.'}]

DATA_FIELDS = {
    'num_stores': 'Number of selected stores.',
    'stores': 'stores[s] is the integer parent-store identifier at selected store position s.',
    'num_sizes': 'Number of T-shirt sizes, ordered from 1 through num_sizes.',
    'shirt_colors': 'shirt_colors[c] is the color name at color position c.',
    'num_product_types': 'Number of distinct size and color combinations.',
    'product_types': 'product_types[i] is [size identifier, color name] for product i, with color varying fastest.',
    'max_configurations': 'Maximum number of distinct box designs shared across all stores, in configurations.',
    'bin_capacities': 'bin_capacities[k] is the capacity in items per box of unlimited-supply bin type k, in ascending order.',
    'demand': 'demand[i][s] is the number of items of product i requested by selected store s.',
    'overstock_limit': 'overstock_limit[i][s] is the maximum excess in items of product i at selected store s.',
    'understock_penalty': 'Common cost per item short of demand.',
    'overstock_penalty': 'Common cost per item in excess of demand.',
    'parent_stores': 'parent_stores[p] records id (integer store identifier p), volume (relative demand multiplier), preferred_color (name), size_shift (size steps), perturbation[i] (dimensionless request multiplier), and demand[i] (items requested) in product order.'
}

SOLUTION_FIELDS = {
    'capacity_selected': 'capacity_selected[b][k] is 1 if configuration b uses bin type k and 0 otherwise.',
    'box_contents': 'box_contents[b][i] is the integer count of product i in one box of configuration b.',
    'boxes_shipped': 'boxes_shipped[b][s] is the number of whole boxes of configuration b shipped to selected store s.',
    'understock': 'understock[i][s] is the shortfall in items of product i at selected store s.',
    'overstock': 'overstock[i][s] is the excess in items of product i at selected store s.'
}


def _name(family, *indices):
    return family + '_' + '_'.join(str(j) for j in indices)


def _shipment_bounds(data):
    bounds = []
    smallest_box = min(data['bin_capacities'])
    for s in range(data['num_stores']):
        limits = [r[s] + d[s] for r, d in zip(data['demand'], data['overstock_limit'])]
        bounds.append(min(max(limits), sum(limits) // smallest_box))
    return bounds, range(max(1, max(bounds).bit_length()))


def generate_data(seed: int, profile: dict) -> dict:
    rng = random.Random(seed)
    n = int(profile['num_stores'])
    colors = ['black', 'blue', 'red', 'green']
    products = [[size, color] for size in range(1, 7) for color in colors]
    items = range(len(products))
    allowed = rng.sample(items, 4)
    parents = []
    ranked = []
    for p in range(max(58, n)):
        volume = rng.uniform(0.8, 1.2)
        preferred = rng.choice(colors)
        shift = rng.randint(-1, 1)
        noise = [rng.uniform(0.75, 1.25) for i in items]
        parents.append({'id': p, 'volume': volume, 'preferred_color': preferred, 'size_shift': shift, 'perturbation': noise, 'demand': [0 for i in items]})
        for i, (size, color) in enumerate(products):
            affinity = 1.3 if color == preferred else 1.0
            score = volume * noise[i] * affinity / (1 + 0.35 * abs(size - 3.5 - shift))
            ranked.append([score, p, i])
    ranked.sort()
    # Invert the empirical CDF at each rank midpoint using integer arithmetic.
    frequencies = [37, 81, 44, 47, 22, 8, 1]
    total = sum(frequencies)
    count = 0
    cumulative = frequencies[0]
    for rank, (_, p, i) in enumerate(ranked):
        while (2 * rank + 1) * total > 2 * len(ranked) * cumulative:
            count += 1
            cumulative += frequencies[count]
        parents[p]['demand'][i] = count
    stores = rng.sample(range(len(parents)), n)
    demand = [[parents[p]['demand'][i] for p in stores] for i in items]
    data = {'num_stores': n, 'stores': stores, 'num_sizes': 6, 'shirt_colors': colors,
            'num_product_types': len(products), 'product_types': products, 'max_configurations': 14,
            'bin_capacities': [4, 6, 8, 10], 'demand': demand, 'parent_stores': parents,
            'overstock_limit': [[int(i in allowed) for s in stores] for i in items],
            'understock_penalty': 10, 'overstock_penalty': 1}
    slots = range(data['max_configurations'])
    capacities = data['bin_capacities']
    witness = {
        'capacity_selected': [[int(k == 0) for k in range(len(capacities))] for b in slots],
        'box_contents': [[capacities[0] if i == b % len(products) else 0 for i in items] for b in slots],
        'boxes_shipped': [[0 for s in stores] for b in slots],
        'understock': demand,
        'overstock': [[0 for s in stores] for i in items]
    }
    data['feasibility_witness'] = model_from_solution(data, witness)
    return data


def build_model(data: dict) -> pyscipopt.Model:
    model = pyscipopt.Model('prepack')
    qs = pyscipopt.quicksum
    slots = range(data['max_configurations'])
    items = range(data['num_product_types'])
    stores = range(data['num_stores'])
    capacities = data['bin_capacities']
    largest = max(capacities)
    demand, excess = data['demand'], data['overstock_limit']
    bounds, bits = _shipment_bounds(data)
    deliveries = [[[] for s in stores] for i in items]

    def var(family, kind, upper, *indices):
        return model.addVar(name=_name(family, *indices), vtype=kind, lb=0, ub=upper)

    for b in slots:
        t = [var('t', 'B', 1, b, k) for k in range(len(capacities))]
        y = [var('y', 'I', largest, b, i) for i in items]
        model.addCons(qs(t) == 1, name=_name('select', b))
        model.addCons(qs(y) == qs(c * flag for c, flag in zip(capacities, t)), name=_name('fill', b))
        for s in stores:
            x = var('x', 'C', bounds[s], b, s)
            v = [var('v', 'B', 1, b, s, l) for l in bits]
            model.addCons(x == qs((1 << l) * v[l] for l in bits), name=_name('expand', b, s))
            for i in items:
                q = var('q', 'I', demand[i][s] + excess[i][s], b, i, s)
                deliveries[i][s].append(q)
                weighted = []
                for l in bits:
                    w = var('w', 'I', largest, b, i, s, l)
                    model.addCons(w <= largest * v[l], name=_name('gate', b, i, s, l))
                    model.addCons(w <= y[i], name=_name('content', b, i, s, l))
                    model.addCons(w >= y[i] - largest * (1 - v[l]), name=_name('activate', b, i, s, l))
                    weighted.append((1 << l) * w)
                model.addCons(q == qs(weighted), name=_name('delivery', b, i, s))
    costs = []
    even_boxes = all(c % 2 == 0 for c in capacities)
    for s in stores:
        deviations = []
        for i in items:
            u = var('u', 'C', demand[i][s] + excess[i][s], i, s)
            o = var('o', 'C', excess[i][s], i, s)
            model.addCons(qs(deliveries[i][s]) + u - o == demand[i][s], name=_name('balance', i, s))
            deviations.extend([u, o])
            costs.append(data['understock_penalty'] * u + data['overstock_penalty'] * o)
        if even_boxes and sum(row[s] for row in demand) % 2:
            model.addCons(qs(deviations) >= 1, name=_name('parity', s))
    model.setObjective(qs(costs), 'minimize')
    return model


def solution_from_model(data, values) -> dict:
    boxes = range(data['max_configurations'])
    stores = range(data['num_stores'])
    items = range(data['num_product_types'])
    capacities = range(len(data['bin_capacities']))

    def matrix(family, rows, columns, convert):
        return [[convert(values[_name(family, a, j)]) for j in columns] for a in rows]

    return {'capacity_selected': matrix('t', boxes, capacities, round),
            'box_contents': matrix('y', boxes, items, round),
            'boxes_shipped': matrix('x', boxes, stores, round),
            'understock': matrix('u', items, stores, float),
            'overstock': matrix('o', items, stores, float)}


def model_from_solution(data, solution) -> dict:
    values = {}
    _, bits = _shipment_bounds(data)
    for field, family in [('capacity_selected', 't'), ('box_contents', 'y'), ('boxes_shipped', 'x'), ('understock', 'u'), ('overstock', 'o')]:
        for a, row in enumerate(solution[field]):
            for j, value in enumerate(row):
                values[_name(family, a, j)] = value
    for b, shipments in enumerate(solution['boxes_shipped']):
        for s, shipped in enumerate(shipments):
            x = int(shipped)
            flags = [(x >> l) & 1 for l in bits]
            for l in bits:
                values[_name('v', b, s, l)] = flags[l]
            for i, y in enumerate(solution['box_contents'][b]):
                values[_name('q', b, i, s)] = x * y
                for l in bits:
                    values[_name('w', b, i, s, l)] = flags[l] * y
    return values
