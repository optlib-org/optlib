import math
import random


OBJECTIVE_SENSE = 'minimize'
BALANCE_TOLERANCE = 1e-9


def _sequence(value):
    return isinstance(value, (list, tuple))


def _finite_number(value):
    return type(value) is int or (type(value) is float and math.isfinite(value))


def _positive_quantity(value):
    return _finite_number(value) and value >= 1 and (type(value) is int or value.is_integer())


def _margins(data, errors):
    dimensions = []
    margins = []
    for kind, count_field, field in (('source', 'n_sources', 'supplies'), ('sink', 'n_sinks', 'demands')):
        count = data.get(count_field)
        if type(count) is not int or count < 1:
            errors.append(f'{count_field} must be a positive integer.')
            count = None
        values = data.get(field)
        if not _sequence(values):
            errors.append(f'{field} must be a sequence of quantities.')
            values = []
        for index, value in enumerate(values):
            if count is not None and index >= count:
                errors.append(f'{kind.capitalize()} {index} is outside the declared {kind} count.')
            if not _positive_quantity(value):
                errors.append(f'{kind.capitalize()} {index} must have a positive integer quantity.')
        if count is not None:
            for index in range(len(values), count):
                errors.append(f'{kind.capitalize()} {index} is missing its quantity in {field}.')
        dimensions.append(count)
        margins.append(values)
    if not errors and sum(map(int, margins[0])) != sum(map(int, margins[1])):
        errors.append('Total supply must equal total demand.')
    return dimensions, margins


def check_objects(data):
    if not isinstance(data, dict):
        return ['Instance data must contain the source, sink and route fields.']
    errors = []
    (n, m), (supplies, demands) = _margins(data, errors)
    routes = data.get('routes')
    if not _sequence(routes):
        errors.append('The routes field must contain the directed source-to-sink pairs.')
        routes = []
    seen = set()
    previous = None
    for index, route in enumerate(routes):
        if not _sequence(route) or len(route) != 2:
            errors.append(f'Route entry {index} must contain a source index and a sink index.')
            continue
        i, j = route
        source_exists = type(i) is int and n is not None and 0 <= i < min(n, len(supplies))
        sink_exists = type(j) is int and m is not None and 0 <= j < min(m, len(demands))
        if not source_exists:
            errors.append(f'Route entry {index} references an unknown source {i!r}.')
        if not sink_exists:
            errors.append(f'Route entry {index} references an unknown sink {j!r}.')
        if not source_exists or not sink_exists:
            continue
        pair = (i, j)
        if pair in seen:
            errors.append(f'Route entry {index} duplicates the route from source {i} to sink {j}.')
        if previous is not None and pair < previous:
            errors.append(f'Route entry {index} for {pair} breaks source-major order.')
        previous = pair
        seen.add(pair)
    if n is not None and m is not None:
        for i in range(n):
            for j in range(m):
                if (i, j) not in seen:
                    errors.append(f'The route from source {i} to sink {j} is missing.')
    return errors


def _matrix(solution, field, n, m, errors):
    values = solution.get(field)
    if not _sequence(values):
        errors.append(f'{field} must be a matrix with {n} rows and {m} columns.')
        return []
    if len(values) != n:
        errors.append(f'{field} has {len(values)} rows and requires {n}.')
    for i, row in enumerate(values[:n]):
        if not _sequence(row) or len(row) != m:
            errors.append(f'{field} row {i} must contain {m} entries.')
    return values


def _entry(matrix, i, j):
    if i < len(matrix) and _sequence(matrix[i]) and j < len(matrix[i]):
        return matrix[i][j]
    return None


def _balanced(values, target):
    # Binary floats have power-of-two denominators. Accumulate their exact
    # residual before applying the absolute tolerance in commodity units.
    denominator = 1
    numerator = -int(target)
    for value in values:
        top, bottom = value.as_integer_ratio()
        if bottom > denominator:
            numerator *= bottom // denominator
            denominator = bottom
        numerator += top * (denominator // bottom)
    return abs(numerator) <= BALANCE_TOLERANCE * denominator if denominator < 2 ** 1023 else abs(numerator) * 1000000000 <= denominator


def check_solution(data, solution):
    if not isinstance(data, dict) or not isinstance(solution, dict):
        return ['Instance data and solution must be mappings.']
    errors = []
    (n, m), (supplies, demands) = _margins(data, errors)
    if errors:
        return errors
    shipments = _matrix(solution, 'shipments', n, m, errors)
    used = _matrix(solution, 'route_used', n, m, errors)
    columns = [[] for j in range(m)]
    for i in range(n):
        row = []
        for j in range(m):
            x = _entry(shipments, i, j)
            y = _entry(used, i, j)
            numeric = _finite_number(x)
            binary = (_finite_number(y) or type(y) is bool) and y in (0, 1)
            if numeric:
                row.append(x)
                columns[j].append(x)
                if x < 0:
                    errors.append(f'Shipment [{i}, {j}] is negative.')
            else:
                errors.append(f'Shipment [{i}, {j}] requires a finite numeric quantity.')
            if not binary:
                errors.append(f'Route indicator [{i}, {j}] must be binary.')
            if numeric and x >= 0 and binary and y != int(x > 0):
                errors.append(f'Route indicator [{i}, {j}] must equal {int(x > 0)} for shipment {x}.')
        if len(row) == m and not _balanced(row, supplies[i]):
            errors.append(f'Source {i} must ship exactly {supplies[i]} units.')
    for j, column in enumerate(columns):
        if len(column) == n and not _balanced(column, demands[j]):
            errors.append(f'Sink {j} must receive exactly {demands[j]} units.')
    return errors


def solution_objective(data, solution):
    x = solution['shipments']
    y = solution['route_used']
    return math.fsum(
        term
        for i in range(data['n_sources'])
        for j in range(data['n_sinks'])
        for term in (data['unit_costs'][i][j] * x[i][j], data['fixed_costs'][i][j] * y[i][j])
    )


def _greedy_plan(supplies, demands, rng):
    rows = list(range(len(supplies)))
    cols = list(range(len(demands)))
    rng.shuffle(rows)
    rng.shuffle(cols)
    supply_left = list(map(int, supplies))
    demand_left = list(map(int, demands))
    x = [[0 for j in cols] for i in rows]
    r = 0
    c = 0
    while r < len(rows) and c < len(cols):
        i, j = rows[r], cols[c]
        quantity = min(supply_left[i], demand_left[j])
        x[i][j] = quantity
        supply_left[i] -= quantity
        demand_left[j] -= quantity
        if supply_left[i] == 0:
            r += 1
        if demand_left[j] == 0:
            c += 1
    return x, rows, cols


def random_solutions(data, seed, count):
    if count <= 0:
        return []
    errors = []
    (n, m), (supplies, demands) = _margins(data, errors)
    if errors:
        return []
    rng = random.Random(seed)
    results = []
    seen = set()
    for attempt in range(4 * count + 8):
        x, rows, cols = _greedy_plan(supplies, demands, rng)
        if n > 1 and m > 1 and attempt % 2:
            # The first and last allocations are positive and share no endpoint.
            # Moving flow around their rectangle preserves all row and column sums.
            a, b = rows[0], rows[-1]
            c, d = cols[0], cols[-1]
            limit = min(x[a][c], x[b][d])
            delta = min(limit, 1024) * rng.randrange(1, 65536) / 65536
            x[a][c] -= delta
            x[b][d] -= delta
            x[a][d] += delta
            x[b][c] += delta
        key = tuple(map(tuple, x))
        if key in seen:
            continue
        candidate = {'shipments': x, 'route_used': [[int(v > 0) for v in row] for row in x]}
        if not check_solution(data, candidate):
            results.append(candidate)
            seen.add(key)
        if len(results) == count or n == 1 or m == 1:
            break
    return results
