import heapq
import math
import random

OBJECTIVE_SENSE = 'minimize'
RESIDUAL_DENOMINATOR = 10000000


def _number(value):
    return type(value) is int or (type(value) is float and math.isfinite(value))


def _sequence(value):
    return isinstance(value, (list, tuple))


def _item(values, index):
    return values[index] if index < len(values) else None


def _array(record, key, size, errors):
    value = record.get(key)
    if not _sequence(value):
        errors.append(f'{key} must be an array with {size} entries.')
        return ()
    if len(value) != size:
        errors.append(f'{key} has {len(value)} entries, expected {size}.')
    return value


def _endpoints(pair, nodes):
    return (_sequence(pair) and len(pair) == 2
            and all(type(node) is int and node in nodes for node in pair))


def check_objects(data):
    if not isinstance(data, dict):
        return ['Instance data must be a record.']
    errors = []
    counts = []
    for key in ('num_nodes', 'num_arcs', 'num_commodities', 'num_facility_types'):
        value = data.get(key)
        if type(value) is not int or value < 0:
            errors.append(f'{key} must be a nonnegative integer.')
            value = 0
        counts.append(value)
    n, m, k, t = counts
    network = data.get('network')
    if not isinstance(network, dict):
        network = {}
    nodes = _array(network, 'nodes', n, errors)
    for i, node in enumerate(nodes):
        if type(node) is not int or node != i:
            errors.append(f'Node entry {i} must contain node index {i}.')
    members = {node for node in nodes if type(node) is int and 0 <= node < n}
    arcs = _array(network, 'arcs', m, errors)
    for a in range(max(m, len(arcs))):
        if not _endpoints(_item(arcs, a), members):
            errors.append(f'Directed arc {a} requires an ordered tail and head in the node set.')
    pairs = _array(data, 'commodities', k, errors)
    demands = _array(data, 'commodity_demands', k, errors)
    for c in range(max(k, len(pairs), len(demands))):
        pair = _item(pairs, c)
        demand = _item(demands, c)
        problems = []
        if not _endpoints(pair, members):
            problems.append('an origin and a destination in the node set')
        elif pair[0] == pair[1]:
            problems.append('distinct nodes for its positive supply and withdrawal')
        if not _number(demand) or demand <= 0:
            problems.append('a positive finite demand')
        if problems:
            errors.append(f'Commodity {c} requires ' + ' and '.join(problems) + '.')
    capacities = _array(data, 'facility_capacities', t, errors)
    for j in range(max(t, len(capacities))):
        capacity = _item(capacities, j)
        if not _number(capacity) or capacity <= 0:
            errors.append(f'Facility type {j} requires a positive rational capacity.')
    return errors


def _matrix(solution, key, rows, columns, integral, errors):
    source = _array(solution, key, rows, errors)
    result = []
    for a in range(rows):
        row = _item(source, a)
        if not _sequence(row):
            if a < len(source):
                errors.append(f'{key}[{a}] must be an array with {columns} entries.')
            result.append([None] * columns)
            continue
        if len(row) != columns:
            errors.append(f'{key}[{a}] has {len(row)} entries, expected {columns}.')
        values = []
        for j in range(columns):
            value = _item(row, j)
            if not _number(value):
                if j < len(row):
                    errors.append(f'{key}[{a}][{j}] must be a finite number.')
                value = None
            elif integral and value != int(value):
                errors.append(f'{key}[{a}][{j}] must be a nonnegative integer.')
                value = None
            else:
                if value < 0:
                    errors.append(f'{key}[{a}][{j}] must be nonnegative.')
                if integral:
                    value = int(value)
            values.append(value)
        result.append(values)
    return result


def _scale(values):
    # All finite JSON numbers parsed as Python ints or floats have dyadic denominators.
    return max((v.as_integer_ratio()[1] for v in values if v is not None), default=1)


def _units(value, scale):
    numerator, denominator = value.as_integer_ratio()
    return numerator * (scale // denominator)


def check_solution(data, solution):
    errors = check_objects(data)
    if errors:
        return errors
    if not isinstance(solution, dict):
        return ['Solution must be a record containing both decision matrices.']
    n = data['num_nodes']
    m = data['num_arcs']
    k = data['num_commodities']
    t = data['num_facility_types']
    arcs = data['network']['arcs']
    demands = data['commodity_demands']
    capacities = data['facility_capacities']
    installs = _matrix(solution, 'installed_facilities', m, t, True, errors)
    flows = _matrix(solution, 'commodity_flows', m, k, False, errors)
    scale = max(_scale(demands), _scale(capacities), _scale(v for row in flows for v in row))
    unit_capacity = [_units(v, scale) for v in capacities]
    residual = [[0] * k for _ in range(n)]
    unknown = set()
    for c, (origin, destination) in enumerate(data['commodities']):
        demand = _units(demands[c], scale)
        residual[origin][c] -= demand
        residual[destination][c] += demand
    for a, (tail, head) in enumerate(arcs):
        load = 0
        for c, value in enumerate(flows[a]):
            if value is None:
                if tail != head:
                    unknown.update(((tail, c), (head, c)))
                continue
            amount = _units(value, scale)
            load += amount
            residual[tail][c] += amount
            residual[head][c] -= amount
        if None not in flows[a] and None not in installs[a]:
            capacity = sum(count * size for count, size in zip(installs[a], unit_capacity))
            if (load - capacity) * RESIDUAL_DENOMINATOR > scale:
                errors.append(f'Directed arc {a} ({tail} to {head}) carries more flow than its installed capacity.')
    for node, row in enumerate(residual):
        for c, value in enumerate(row):
            if (node, c) not in unknown and abs(value) * RESIDUAL_DENOMINATOR > scale:
                errors.append(f'Commodity {c} at node {node} has net outflow different from its prescribed supply.')
    return errors


def solution_objective(data, solution):
    fields = (('installed_facilities', 'installation_costs', data['num_facility_types']),
              ('commodity_flows', 'routing_costs', data['num_commodities']))
    return math.fsum(solution[field][a][j] * data[cost][a][j]
                     for field, cost, width in fields
                     for a in range(data['num_arcs']) for j in range(width))


def _path(adjacency, origin, destination, rng):
    distance = {origin: 0}
    parent = {}
    queue = [(0, origin)]
    while queue:
        length, node = heapq.heappop(queue)
        if length != distance[node]:
            continue
        if node == destination:
            path = set()
            while node != origin:
                node, arc = parent[node]
                path.add(arc)
            return path
        for head, arc in adjacency[node]:
            candidate = length + rng.randint(1, 64)
            if head not in distance or candidate < distance[head]:
                distance[head] = candidate
                parent[head] = (node, arc)
                heapq.heappush(queue, (candidate, head))
    return None


def _signature(installs, flows):
    return (tuple(tuple(row) for row in installs), tuple(tuple(row) for row in flows))


def random_solutions(data, seed, count):
    if count <= 0 or check_objects(data):
        return []
    rng = random.Random(seed)
    m = data['num_arcs']
    k = data['num_commodities']
    t = data['num_facility_types']
    capacities = data['facility_capacities']
    adjacency = [[] for _ in range(data['num_nodes'])]
    for a, (tail, head) in enumerate(data['network']['arcs']):
        adjacency[tail].append((head, a))
    results = []
    seen = set()
    for _ in range(count):
        flows = [[0] * k for _ in range(m)]
        for c, (origin, destination) in enumerate(data['commodities']):
            first = _path(adjacency, origin, destination, rng)
            if first is None or t == 0:
                return []
            demand = data['commodity_demands'][c]
            second = _path(adjacency, origin, destination, rng) if rng.randrange(2) else first
            if first == second:
                for a in first:
                    flows[a][c] = demand
                continue
            if type(demand) is int and demand > 1:
                part = rng.randrange(1, demand)
            else:
                part = demand * 0.5
            for a in first & second:
                flows[a][c] = demand
            for a in first - second:
                flows[a][c] = part
            for a in second - first:
                flows[a][c] = demand - part
        installs = [[0] * t for _ in range(m)]
        scale = max(_scale(capacities), _scale(v for row in flows for v in row))
        sizes = [_units(v, scale) for v in capacities]
        for a, row in enumerate(flows):
            load = sum(_units(v, scale) for v in row)
            if load:
                j = rng.randrange(t)
                partial = rng.randrange(load // sizes[j] + 1)
                installs[a][j] = partial
                remaining = load - partial * sizes[j]
                j = rng.randrange(t)
                installs[a][j] += (remaining + sizes[j] - 1) // sizes[j]
        key = _signature(installs, flows)
        if key in seen:
            if not m or not t:
                break
            a, j = rng.randrange(m), rng.randrange(t)
            while key in seen:
                installs[a][j] += 1
                key = _signature(installs, flows)
        candidate = {'installed_facilities': installs, 'commodity_flows': flows}
        if not check_solution(data, candidate):
            seen.add(key)
            results.append(candidate)
    return results
