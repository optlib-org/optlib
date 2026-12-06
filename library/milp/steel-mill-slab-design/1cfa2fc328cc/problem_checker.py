import math
import random

OBJECTIVE_SENSE = 'minimize'


def _tolerance(a, b):
    return 1e-6 + 1e-6 * max(abs(a), abs(b))


def _fits(load, capacity):
    return load <= capacity + _tolerance(load, capacity)


def _sequence(value):
    return isinstance(value, (list, tuple))


def _number(value):
    return type(value) in (int, float) and math.isfinite(value)


def _count(value):
    return type(value) is int and value >= 0


def check_objects(data):
    orders = data.get('orders')
    declared = data.get('num_orders')
    catalogue = data.get('num_colours')
    if not _sequence(orders):
        if _count(declared) and declared > 0:
            return [f'Order {i} is missing its weight and route colour.' for i in range(declared)]
        return ['The orders field must contain order records.']
    errors = []
    for i, record in enumerate(orders):
        if not _sequence(record) or len(record) != 2:
            errors.append(f'Order {i} must contain one weight followed by one route colour.')
            continue
        weight, colour = record
        defects = []
        if not _number(weight) or not _fits(0, weight):
            defects.append('a finite nonnegative weight is required')
        if not _count(catalogue):
            defects.append('the route colour cannot be checked without the catalogue size')
        elif not _number(colour) or int(colour) != colour or not 1 <= colour <= catalogue:
            defects.append(f'the route colour must be an integer from 1 through {catalogue}')
        if defects:
            errors.append(f'Order {i} is invalid because ' + ' and '.join(defects) + '.')
    if _count(declared):
        errors.extend(f'Order {i} is missing its weight and route colour.' for i in range(len(orders), declared))
    return errors


def _instance_errors(data):
    errors = check_objects(data)
    for name in ('num_orders', 'num_slab_sizes', 'num_colours', 'max_colours_per_slab'):
        if not _count(data.get(name)):
            errors.append(f'{name} must be a nonnegative integer.')
    orders = data.get('orders')
    if _sequence(orders) and len(orders) != data.get('num_orders'):
        errors.append('The number of order records must equal num_orders.')
    sizes = data.get('slab_sizes')
    if not _sequence(sizes) or len(sizes) != data.get('num_slab_sizes'):
        errors.append('The capacity catalogue must contain num_slab_sizes entries.')
    elif any(not _number(size) or not _fits(0, size) for size in sizes):
        errors.append('Every size option must have a finite nonnegative capacity.')
    elif len(set(sizes)) != len(sizes):
        errors.append('The size options must be distinct.')
    return errors


def _bit(value):
    if isinstance(value, bool):
        return int(value)
    if _number(value):
        if abs(value) <= _tolerance(value, 0):
            return 0
        if abs(value - 1) <= _tolerance(value, 1):
            return 1
    return None


def _matrix(solution, name, rows, columns, errors):
    matrix = solution.get(name) if isinstance(solution, dict) else None
    if not _sequence(matrix) or len(matrix) != rows:
        errors.append(f'{name} must have {rows} rows.')
        return [None] * rows
    decoded = []
    for i, row in enumerate(matrix):
        if not _sequence(row) or len(row) != columns:
            errors.append(f'{name}[{i}] must have {columns} entries.')
            decoded.append(None)
            continue
        bits = [_bit(value) for value in row]
        bad = [j for j, bit in enumerate(bits) if bit is None]
        if bad:
            errors.append(f'{name}[{i}] must be binary at columns {bad}.')
        decoded.append(bits)
    return decoded


def check_solution(data, solution):
    errors = _instance_errors(data)
    if errors:
        return errors
    d = data['num_orders']
    k = data['num_colours']
    sizes = data['slab_sizes']
    orders = data['orders']
    assignment = _matrix(solution, 'order_to_slab', d, d, errors)
    choices = _matrix(solution, 'slab_size_choice', d, len(sizes), errors)
    indicators = _matrix(solution, 'colour_used', d, k, errors)
    for i, row in enumerate(assignment):
        if row is not None and (row.count(1) > 1 or (None not in row and row.count(1) != 1)):
            errors.append(f'Order {i} must be assigned to exactly one slab.')
    for s in range(d):
        members = []
        uncertain_colours = set()
        for i, row in enumerate(assignment):
            if row is None or row[s] is None:
                uncertain_colours.add(orders[i][1])
            elif row[s] == 1:
                members.append(i)
        colours = {orders[i][1] for i in members}
        if len(colours) > data['max_colours_per_slab']:
            errors.append(f'Slab {s} contains {len(colours)} distinct route colours, exceeding its limit.')
        flags = indicators[s]
        if flags is not None:
            for c, flag in enumerate(flags, start=1):
                if flag == 0 and c in colours:
                    errors.append(f'Slab {s} omits the indicator for assigned colour {c}.')
                elif flag == 1 and c not in colours and c not in uncertain_colours:
                    errors.append(f'Slab {s} declares colour {c} without an order of that colour.')
        row = choices[s]
        if row is None:
            continue
        selected = [j for j, bit in enumerate(row) if bit == 1]
        if not members and not uncertain_colours:
            if selected:
                errors.append(f'Unused slab {s} must select no size.')
        elif len(selected) > 1 or (members and not selected and None not in row):
            errors.append(f'Slab {s} must select exactly one size when used.')
        if members and len(selected) == 1 and None not in row:
            load = math.fsum(orders[i][0] for i in members)
            capacity = sizes[selected[0]]
            if not _fits(load, capacity):
                errors.append(f'Slab {s} has assigned weight {load} exceeding its chosen capacity {capacity}.')
    return errors


def solution_objective(data, solution):
    errors = []
    rows = _matrix(solution, 'slab_size_choice', data['num_orders'], data['num_slab_sizes'], errors)
    if errors:
        raise ValueError(' '.join(errors))
    sizes = data['slab_sizes']
    return math.fsum(sizes[j] for row in rows for j, bit in enumerate(row) if bit == 1)


def _pack(data, rng):
    orders = data['orders']
    sizes = data['slab_sizes']
    d = len(orders)
    largest = max(sizes, default=0)
    limit = data['max_colours_per_slab']
    sequence = list(range(d))
    rng.shuffle(sequence)
    if rng.random() < 0.5:
        sequence.sort(key=lambda i: orders[i][0], reverse=True)
    groups = []
    loads = []
    routes = []
    open_probability = rng.random() ** 2
    for i in sequence:
        weight, colour = orders[i]
        candidates = [s for s in range(len(groups)) if _fits(loads[s] + weight, largest) and (colour in routes[s] or len(routes[s]) < limit)]
        if candidates and rng.random() >= open_probability:
            s = rng.choice(candidates)
        else:
            s = len(groups)
            groups.append([])
            loads.append(0)
            routes.append(set())
        groups[s].append(i)
        loads[s] += weight
        routes[s].add(colour)
    slots = rng.sample(range(d), len(groups))
    locations = [0] * d
    options = [-1] * d
    for group, slot in enumerate(slots):
        for i in groups[group]:
            locations[i] = slot
        load = math.fsum(orders[i][0] for i in groups[group])
        fitting = [j for j, size in enumerate(sizes) if _fits(load, size)]
        if not fitting:
            return None
        options[slot] = rng.choice(fitting)
    return tuple(locations), tuple(options)


def _encode(data, locations, options):
    d = data['num_orders']
    assignment = [[0] * d for _ in range(d)]
    choices = [[0] * data['num_slab_sizes'] for _ in range(d)]
    indicators = [[0] * data['num_colours'] for _ in range(d)]
    for i, s in enumerate(locations):
        assignment[i][s] = 1
        colour = int(data['orders'][i][1])
        indicators[s][colour - 1] = 1
    for s, j in enumerate(options):
        if j >= 0:
            choices[s][j] = 1
    return {'order_to_slab': assignment, 'slab_size_choice': choices, 'colour_used': indicators}


def random_solutions(data, seed, count):
    if count <= 0 or _instance_errors(data):
        return []
    d = data['num_orders']
    if d == 0:
        return [_encode(data, (), ())]
    sizes = data['slab_sizes']
    if not sizes or data['max_colours_per_slab'] == 0:
        return []
    largest = max(sizes)
    if any(not _fits(weight, largest) for weight, colour in data['orders']):
        return []
    rng = random.Random(seed)
    if d == 1:
        fitting = [j for j, size in enumerate(sizes) if _fits(data['orders'][0][0], size)]
        rng.shuffle(fitting)
        return [_encode(data, (0,), (j,)) for j in fitting[:count]]
    results = []
    seen = set()
    misses = 0
    while len(results) < count and misses < 64:
        packing = _pack(data, rng)
        if packing is None or packing in seen:
            misses += 1
            continue
        seen.add(packing)
        results.append(_encode(data, *packing))
        misses = 0
    return results
