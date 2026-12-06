import math
import random
from collections import defaultdict

OBJECTIVE_SENSE = 'minimize'
TOL = 1e-6
FIELDS = ('procured_quantity', 'production_activity', 'shipped_quantity', 'ending_stock', 'delivered_quantity', 'undelivered_quantity', 'production_active', 'production_lot_count', 'transport_lot_count')
WIDTHS = (3, 2, 3, 3, 3, 3, 2, 2, 3)
COSTS = (('procured_quantity', 'procurement_costs'), ('production_activity', 'production_costs'), ('shipped_quantity', 'transport_costs'), ('ending_stock', 'holding_costs'), ('undelivered_quantity', 'non_delivery_penalties'))
ENTITIES = ('time_buckets', 'locations', 'products', 'arcs', 'production_models', 'demands', 'resources')


def _seq(x):
    return isinstance(x, (list, tuple))


def _index(x):
    return isinstance(x, int) and not isinstance(x, bool) and x >= 0


def _number(x):
    if not isinstance(x, (int, float)):
        return False
    try:
        return math.isfinite(x)
    except OverflowError:
        return False


def _counts(data):
    errors = []
    for field in ENTITIES:
        n = data.get('num_' + field)
        rows = data.get(field)
        if not _index(n) or not _seq(rows) or len(rows) != n:
            errors.append(f'{field} must contain the declared number of indexed entities.')
    return errors


def _ref(data, field, i):
    n = data.get('num_' + field)
    rows = data.get(field)
    return _index(i) and _index(n) and i < n and _seq(rows) and i < len(rows) and rows[i] is not None


def check_objects(data):
    errors = _counts(data)

    def rows(field):
        value = data.get(field)
        if _seq(value):
            return value
        if field not in ENTITIES:
            errors.append(f'{field} is missing or is not a row table.')
        return ()

    handled = set()
    for i, row in enumerate(rows('handled_products')):
        if _seq(row) and len(row) == 2 and _ref(data, 'locations', row[0]) and _ref(data, 'products', row[1]):
            handled.add(tuple(row))
        else:
            errors.append(f'Handled product row {i} must identify a location and product in the network.')

    endpoints = {}
    for a, lane in enumerate(rows('arcs')):
        if _seq(lane) and len(lane) >= 2 and all(_ref(data, 'locations', l) for l in lane[:2]):
            endpoints[a] = tuple(lane[:2])
        else:
            errors.append(f'Transportation lane {a} must have a valid origin and destination.')
    for i, row in enumerate(rows('arc_products')):
        valid = _seq(row) and len(row) == 2
        if valid:
            a, p = row
            valid = _ref(data, 'arcs', a) and a in endpoints and _ref(data, 'products', p) and all((l, p) in handled for l in endpoints[a])
        if not valid:
            errors.append(f'Transportable product row {i} must identify a lane and a product handled at its endpoints.')

    materials = defaultdict(list)
    for field in ('recipe_inputs', 'recipe_outputs'):
        for i, row in enumerate(rows(field)):
            if not _seq(row) or not row or not _ref(data, 'production_models', row[0]):
                errors.append(f'{field} row {i} has no identifiable production model.')
            else:
                materials[row[0]].append(row[1] if len(row) >= 2 else None)
    for o, model in enumerate(rows('production_models')):
        valid = _seq(model) and len(model) >= 1 and _ref(data, 'locations', model[0])
        if valid:
            valid = all(_seq(data.get(field)) for field in ('recipe_inputs', 'recipe_outputs')) and all(_ref(data, 'products', p) and (model[0], p) in handled for p in materials[o])
        if not valid:
            errors.append(f'Production model {o} needs an identifiable site that handles its recipe materials.')

    lines = defaultdict(list)
    for i, row in enumerate(rows('requested_quantities')):
        if not _seq(row) or not row or not _ref(data, 'demands', row[0]):
            errors.append(f'Requested quantity row {i} has no identifiable demand request.')
        else:
            lines[row[0]].append(row)
    for d, request in enumerate(rows('demands')):
        request = request if isinstance(request, dict) else {}
        l = request.get('location')
        assortment = request.get('assortment')
        phase = request.get('phase')
        site_ok = _ref(data, 'locations', l)
        if not site_ok:
            errors.append(f'Demand request {d} must identify a delivery location.')
        subset_ok = _seq(assortment) and all(_ref(data, 'products', p) for p in assortment) and _index(phase) and phase in (0, 1)
        applicable = set(assortment) if subset_ok else set()
        if site_ok and any((l, p) not in handled for p in applicable):
            subset_ok = False
        valid_lines = _seq(data.get('requested_quantities'))
        for row in lines[d]:
            if len(row) != 4 or not _ref(data, 'products', row[1]) or not _ref(data, 'time_buckets', row[2]) or not _number(row[3]) or row[3] < 0:
                valid_lines = False
            elif row[1] not in applicable or row[2] % 2 != phase:
                subset_ok = False
        if not valid_lines:
            errors.append(f'Demand request {d} must identify the product, due bucket and quantity of each request line.')
        if not subset_ok:
            errors.append(f'Demand request {d} must identify a valid assortment and schedule covering its request lines.')
    return errors


def _values(data, field):
    return {tuple(row[:-1]): row[-1] for row in data[field]}


def _instance(data):
    periods = range(data['num_time_buckets'])
    pairs = {tuple(row) for row in data['handled_products']}
    eligible = {tuple(row) for row in data['arc_products']}
    buy = {(l, p, t) for l, p, t in data['procurement_options'] if (l, p) in pairs and t in periods}
    make = {(o, t): u for o, t, u in data['production_receipt_buckets'] if _ref(data, 'production_models', o) and t in periods and u in periods}
    ship = {(a, p, t): u for a, p, t, u in data['transport_receipt_buckets'] if (a, p) in eligible and _ref(data, 'arcs', a) and t in periods and u in periods and all((l, p) in pairs for l in data['arcs'][a][:2])}
    stock = {(l, p, t) for l, p in pairs for t in periods}
    demand = _values(data, 'requested_quantities')
    minimum = {k: v for k, v in _values(data, 'minimum_production_lots').items() if v > 0}
    batches = _values(data, 'fixed_production_lots')
    loads = _values(data, 'fixed_transport_lots')
    domains = dict(zip(FIELDS, (buy, make, ship, stock, demand, demand, minimum, batches, loads)))
    inputs = defaultdict(list)
    outputs = defaultdict(list)
    for table, by_recipe in (('recipe_inputs', inputs), ('recipe_outputs', outputs)):
        for o, p, rate in data[table]:
            by_recipe[o].append((p, rate))
    use = defaultdict(dict)
    for r, t, kind, key, rate in data['resource_use']:
        activity = use[kind, tuple(key)]
        activity[r, t] = activity.get((r, t), 0) + rate
    return dict(domains=domains, pairs=pairs, periods=periods, make=make, ship=ship, demand=demand, minimum=minimum, batches=batches, loads=loads, inputs=inputs, outputs=outputs, initial=_values(data, 'initial_stock'), capacity=_values(data, 'resource_capacities'), use=use)


def _read(solution, domains):
    values = {f: {} for f in FIELDS}
    errors = []
    if not isinstance(solution, dict):
        return values, ['The solution must be a mapping of decision fields to rows.']
    for f, width in zip(FIELDS, WIDTHS):
        rows = solution.get(f, ())
        if not _seq(rows):
            errors.append(f'{f} must be a row table.')
            continue
        seen = set()
        for i, row in enumerate(rows):
            if not _seq(row) or len(row) != width + 1 or not all(_index(v) for v in row[:-1]):
                errors.append(f'{f} row {i} has invalid indices or width.')
                continue
            k = tuple(row[:-1])
            if k not in domains[f]:
                errors.append(f'{f}{k} has no eligible decision at these indices.')
                continue
            if k in seen:
                errors.append(f'{f}{k} occurs more than once.')
                continue
            seen.add(k)
            x = row[-1]
            if not _number(x):
                errors.append(f'{f}{k} must be finite and numeric.')
                continue
            values[f][k] = x
            if x < -TOL:
                errors.append(f'{f}{k} must be nonnegative.')
            if f == 'production_active' and min(abs(x), abs(x - 1)) > TOL:
                errors.append(f'{f}{k} must be binary.')
            if f in ('production_lot_count', 'transport_lot_count') and abs(x - round(x)) > TOL:
                errors.append(f'{f}{k} must be integral.')
    return values, errors


def _violations(data, plan):
    c = _instance(data)
    v, errors = _read(plan, c['domains'])
    flow = defaultdict(float)
    for k, x in v['procured_quantity'].items():
        flow[k] += x
    for (o, t), x in v['production_activity'].items():
        l = data['production_models'][o][0]
        receipt = c['make'][o, t]
        for p, rate in c['inputs'][o]:
            flow[l, p, t] -= rate * x
        for p, rate in c['outputs'][o]:
            flow[l, p, receipt] += rate * x
    for (a, p, t), x in v['shipped_quantity'].items():
        origin, destination = data['arcs'][a][:2]
        flow[origin, p, t] -= x
        flow[destination, p, c['ship'][a, p, t]] += x
    for k, requested in c['demand'].items():
        d, p, t = k
        delivered = v['delivered_quantity'].get(k, 0)
        missed = v['undelivered_quantity'].get(k, 0)
        if delivered - requested > TOL:
            errors.append(f'Delivery for request {k} exceeds the requested quantity.')
        if not abs(delivered + missed - requested) <= TOL:
            errors.append(f'Delivered and undelivered units for request {k} must sum to {requested}.')
        flow[data['demands'][d]['location'], p, t] -= delivered
    for l, p in sorted(c['pairs']):
        opening = c['initial'][l, p]
        for t in c['periods']:
            k = (l, p, t)
            ending = v['ending_stock'].get(k, 0)
            if not abs((ending - opening) - flow.get(k, 0)) <= TOL:
                errors.append(f'Stock balance fails at location {l}, product {p}, bucket {t}.')
            opening = ending
    used = defaultdict(float)
    for kind, field in (('buy', 'procured_quantity'), ('make', 'production_activity'), ('ship', 'shipped_quantity')):
        for k, x in v[field].items():
            for pool, rate in c['use'].get((kind, k), {}).items():
                used[pool] += rate * x
    for r in range(data['num_resources']):
        for t in c['periods']:
            pool = (r, t)
            if not used.get(pool, 0) - c['capacity'][pool] <= TOL:
                errors.append(f'Resource {r} exceeds its capacity in bucket {t}.')
    for k, minimum in c['minimum'].items():
        x = v['production_activity'].get(k, 0)
        active = v['production_active'].get(k, 0)
        if abs(active) <= TOL and x > TOL:
            errors.append(f'Inactive production start {k} must have zero activity.')
        if abs(active - 1) <= TOL and x < minimum - TOL:
            errors.append(f'Active production start {k} falls below its minimum lot.')
    for rules, quantity, count in ((c['batches'], 'production_activity', 'production_lot_count'), (c['loads'], 'shipped_quantity', 'transport_lot_count')):
        for k, size in rules.items():
            n = v[count].get(k, 0)
            if not abs(v[quantity].get(k, 0) - size * n) <= TOL:
                errors.append(f'{quantity}{k} must equal {count} times the fixed lot size {size}.')
    return errors


def check_solution(data, solution):
    errors = _counts(data)
    if errors:
        return errors
    try:
        return _violations(data, solution)
    except (KeyError, TypeError, ValueError, IndexError, OverflowError) as exc:
        return [f'The plan cannot be evaluated with the provided indices and numeric data ({exc}).']


def solution_objective(data, solution):
    terms = []
    for field, table in COSTS:
        rates = _values(data, table)
        terms.extend(row[-1] * rates[tuple(row[:-1])] for row in solution.get(field, ()))
    return float(math.fsum(terms))


def _by_period(keys):
    groups = defaultdict(list)
    for k in sorted(keys):
        groups[k[-1]].append(k)
    return groups


def _construct(data, c, groups, rng, idle):
    plan = {f: [] for f in FIELDS}
    stock = dict(c['initial'])
    inbound = defaultdict(list)
    remaining = dict(c['capacity'])

    def record(field, k, x):
        if x:
            plan[field].append([*k, x])

    def receive(l, p, t, u, x):
        if t == u:
            stock[l, p] += x
        else:
            inbound[u].append((l, p, x))

    for t in c['periods']:
        for l, p, x in inbound.pop(t, []):
            stock[l, p] += x
        for kind, field in (('buy', 'procured_quantity'), ('make', 'production_activity'), ('ship', 'shipped_quantity'), ('deliver', 'delivered_quantity')):
            if idle and kind != 'deliver':
                continue
            keys = list(groups[kind].get(t, ()))
            rng.shuffle(keys)
            for k in keys:
                if kind == 'deliver':
                    d, p, due = k
                    pair = (data['demands'][d]['location'], p)
                    requested = c['demand'][k]
                    limit = max(0, min(requested, stock[pair]))
                    x = 0 if idle else limit * rng.choice((1, 1, rng.random()))
                    record(field, k, x)
                    record('undelivered_quantity', k, requested - x)
                    stock[pair] -= x
                    continue
                rates = c['use'].get((kind, k), {})
                limit = min((remaining[pool] / rate for pool, rate in rates.items() if rate > 0), default=math.inf)
                lot = 0
                minimum = 0
                if kind == 'make':
                    o = k[0]
                    l = data['production_models'][o][0]
                    needed = defaultdict(float)
                    for p, rate in c['inputs'][o]:
                        needed[p] += rate
                    for p, rate in needed.items():
                        if rate > 0:
                            limit = min(limit, stock[l, p] / rate)
                    minimum = c['minimum'].get(k, 0)
                    lot = c['batches'].get(k, 0)
                elif kind == 'ship':
                    a, p, departure = k
                    origin, destination = data['arcs'][a][:2]
                    limit = min(limit, stock[origin, p])
                    lot = c['loads'].get(k, 0)
                if math.isinf(limit):
                    limit = 2 * max(100, minimum, lot)
                if limit <= 0 or limit < minimum or rng.random() < 0.12:
                    continue
                if lot:
                    first = max(1, math.ceil(minimum / lot))
                    last = math.floor(limit / lot)
                    if last < first:
                        continue
                    n = rng.randint(first, last)
                    x = n * lot
                    record('production_lot_count' if kind == 'make' else 'transport_lot_count', k, n)
                else:
                    x = rng.uniform(minimum, limit)
                record(field, k, x)
                for pool, rate in rates.items():
                    remaining[pool] -= rate * x
                if kind == 'buy':
                    stock[k[:2]] += x
                elif kind == 'make':
                    if minimum and x:
                        record('production_active', k, 1)
                    for p, rate in needed.items():
                        stock[l, p] -= rate * x
                    for p, rate in c['outputs'][o]:
                        receive(l, p, t, c['make'][k], rate * x)
                else:
                    stock[origin, p] -= x
                    receive(destination, p, t, c['ship'][k], x)
        for l, p in sorted(c['pairs']):
            record('ending_stock', (l, p, t), stock[l, p])
    for rows in plan.values():
        rows.sort()
    return plan


def random_solutions(data, seed, count):
    if count <= 0:
        return []
    rng = random.Random(seed)
    c = _instance(data)
    groups = {kind: _by_period(c['domains'][field]) for kind, field in (('buy', 'procured_quantity'), ('make', 'production_activity'), ('ship', 'shipped_quantity'), ('deliver', 'delivered_quantity'))}
    results = []
    for attempt in range(max(3, 3 * count)):
        plan = _construct(data, c, groups, rng, idle=(attempt == 1))
        if plan not in results and not check_solution(data, plan):
            results.append(plan)
            if len(results) == count:
                break
    return results