import math
import random


OBJECTIVE_SENSE = 'minimize'


def _sequence(value):
    return isinstance(value, (list, tuple))


def _finite(value):
    return isinstance(value, int) or (isinstance(value, float) and math.isfinite(value))


def _whole(value):
    return isinstance(value, int) or (isinstance(value, float) and value.is_integer())


def _matrix(mapping, name, rows, columns, domain, errors):
    matrix = mapping.get(name)
    if not _sequence(matrix):
        errors.append(f'{name} must be a matrix with {rows} rows and {columns} columns.')
        return [[None] * columns for _ in range(rows)]
    if len(matrix) != rows:
        errors.append(f'{name} has {len(matrix)} rows and requires {rows}.')
    result = []
    for r in range(rows):
        row = matrix[r] if r < len(matrix) else None
        values = [None] * columns
        result.append(values)
        if not _sequence(row):
            if r < len(matrix):
                errors.append(f'{name}[{r}] must be a row of length {columns}.')
            continue
        if len(row) != columns:
            errors.append(f'{name}[{r}] has {len(row)} columns and requires {columns}.')
        for c in range(min(columns, len(row))):
            value = row[c]
            if domain == 'binary':
                valid = _whole(value) and value in (0, 1)
            elif domain == 'a nonnegative integer':
                valid = _whole(value) and value >= 0
            else:
                valid = _finite(value) and value >= 0
            if valid:
                values[c] = int(value) if _whole(value) else value
            else:
                errors.append(f'{name}[{r}][{c}] must be {domain}.')
    return result


def check_objects(data):
    errors = []
    stores = data.get('stores')
    store_count = data.get('num_stores')
    products = data.get('product_types')
    product_count = data.get('num_product_types')
    demand = data.get('demand')
    if not _sequence(stores):
        errors.append('The ordered list of stores is missing or invalid.')
        stores = []
    if store_count != len(stores):
        errors.append('The number of store identifiers differs from num_stores.')
    products_known = isinstance(product_count, int) and product_count >= 0
    if not products_known or not _sequence(products) or len(products) != product_count:
        errors.append('The ordered product identifiers and num_product_types must define the same product set.')
    for s, store in enumerate(stores):
        if not products_known or not _sequence(demand):
            errors.append(f'Store {store!r} at position {s} lacks verifiable demand for each product.')
            continue
        invalid = []
        for i in range(product_count):
            row = demand[i] if i < len(demand) else None
            if not _sequence(row) or s >= len(row) or not _whole(row[s]) or row[s] < 0:
                invalid.append(i)
        if invalid:
            errors.append(f'Store {store!r} at position {s} needs nonnegative integer demand for product positions {invalid}.')
    capacities = data.get('bin_capacities')
    if not _sequence(capacities):
        errors.append('The list of bin capacities is missing or invalid.')
    else:
        seen = set()
        for k, capacity in enumerate(capacities):
            if not _whole(capacity) or capacity <= 0:
                errors.append(f'Bin type {k} must have a positive integer capacity in items.')
            elif capacity in seen:
                errors.append(f'Bin type {k} repeats capacity {capacity}, which already identifies a bin type.')
            else:
                seen.add(capacity)
    return errors


def check_solution(data, solution):
    if not isinstance(solution, dict):
        return ['The solution must be a mapping containing the five decision matrices.']
    errors = []
    slots = data['max_configurations']
    products = data['num_product_types']
    stores = data['num_stores']
    capacities = data['bin_capacities']
    selected = _matrix(solution, 'capacity_selected', slots, len(capacities), 'binary', errors)
    contents = _matrix(solution, 'box_contents', slots, products, 'a nonnegative integer', errors)
    shipped = _matrix(solution, 'boxes_shipped', slots, stores, 'a nonnegative integer', errors)
    short = _matrix(solution, 'understock', products, stores, 'a finite nonnegative number', errors)
    excess = _matrix(solution, 'overstock', products, stores, 'a finite nonnegative number', errors)
    for b in range(slots):
        if None in selected[b]:
            continue
        if sum(selected[b]) != 1:
            errors.append(f'Configuration {b} must select exactly one capacity.')
        if None not in contents[b]:
            capacity = sum(int(k) * t for k, t in zip(capacities, selected[b]))
            if sum(contents[b]) != capacity:
                errors.append(f'Configuration {b} contains {sum(contents[b])} items but its capacity selection specifies {capacity}.')
    for i in range(products):
        for s in range(stores):
            u, o = short[i][s], excess[i][s]
            if o is not None and o > data['overstock_limit'][i][s]:
                errors.append(f'Overstock exceeds the limit for product {i} at store position {s}.')
            if u is None or o is None:
                continue
            if any(contents[b][i] is None or shipped[b][s] is None for b in range(slots)):
                continue
            delivered = sum(contents[b][i] * shipped[b][s] for b in range(slots))
            gap = data['demand'][i][s] - delivered
            if isinstance(u, int) and isinstance(o, int):
                balanced = u - o == gap
            else:
                balanced = math.isclose(u - o, gap, rel_tol=0.0, abs_tol=1e-9)
            if not balanced:
                errors.append(f'Delivery of {delivered} items with understock {u} and overstock {o} fails demand balance for product {i} at store position {s}.')
    return errors


def solution_objective(data, solution):
    shortage = sum(sum(row) for row in solution['understock'])
    excess = sum(sum(row) for row in solution['overstock'])
    return float(data['understock_penalty'] * shortage + data['overstock_penalty'] * excess)


def _candidate(data, rng, idle):
    products = data['num_product_types']
    stores = data['num_stores']
    capacities = data['bin_capacities']
    demand = data['demand']
    limit = data['overstock_limit']
    delivered = [[0] * stores for _ in range(products)]
    selected, contents, shipped = [], [], []
    for b in range(data['max_configurations']):
        k = rng.randrange(len(capacities))
        size = int(capacities[k])
        selected.append([int(j == k) for j in range(len(capacities))])
        box = [0] * products
        anchor = rng.randrange(stores) if stores else None
        if anchor is not None:
            room = [demand[i][anchor] + limit[i][anchor] - delivered[i][anchor] for i in range(products)]
        if anchor is not None and sum(room) >= size and not idle:
            for _ in range(size):
                choices = [i for i in range(products) if room[i] > 0]
                i = rng.choice(choices)
                box[i] += 1
                room[i] -= 1
        else:
            for _ in range(size):
                box[rng.randrange(products)] += 1
        contents.append(box)
        loads = [0] * stores
        shipped.append(loads)
        if idle:
            continue
        packed = [i for i in range(products) if box[i]]
        for s in range(stores):
            maximum = min((demand[i][s] + limit[i][s] - delivered[i][s]) // box[i] for i in packed)
            minimum = int(s == anchor and maximum > 0)
            loads[s] = rng.randint(minimum, int(maximum))
            for i in packed:
                delivered[i][s] += loads[s] * box[i]
    short = [[max(0, demand[i][s] - delivered[i][s]) for s in range(stores)] for i in range(products)]
    excess = [[max(0, delivered[i][s] - demand[i][s]) for s in range(stores)] for i in range(products)]
    return {'capacity_selected': selected, 'box_contents': contents, 'boxes_shipped': shipped, 'understock': short, 'overstock': excess}


def random_solutions(data, seed, count):
    if count <= 0:
        return []
    rng = random.Random(seed)
    solutions = []
    seen = set()
    for attempt in range(12 * count):
        candidate = _candidate(data, rng, idle=(attempt % 11 == 10))
        key = tuple(tuple(map(tuple, candidate[field])) for field in ('capacity_selected', 'box_contents', 'boxes_shipped'))
        if key not in seen and not check_solution(data, candidate):
            seen.add(key)
            solutions.append(candidate)
            if len(solutions) == count:
                break
    return solutions