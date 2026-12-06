import math
import random


OBJECTIVE_SENSE = 'minimize'
TOLERANCE_DENOMINATOR = 10000000


def _sequence(value):
    return isinstance(value, (list, tuple))


def _number(value):
    return type(value) is int or (type(value) is float and math.isfinite(value))


def _integer(value):
    return type(value) is int or (type(value) is float and value.is_integer())


def _node(value, n):
    return type(value) is int and 0 <= value < n


def _item(values, index):
    if _sequence(values) and index < len(values):
        return values[index]
    return None


def check_objects(data):
    errors = []
    if not isinstance(data, dict):
        return ['Network data must be a mapping.']
    n = data.get('num_nodes')
    if type(n) is not int or n < 1:
        errors.append('The network needs a positive node count to identify its endpoints and check connectivity.')
        n = 0
    edges = data.get('edges')
    lengths = data.get('edge_lengths')
    adjacency = [[] for _ in range(n)]
    links = set()
    if not _sequence(edges):
        errors.append('The network is missing its list of undirected links.')
        edges = []
    if not _sequence(lengths) or len(lengths) > len(edges):
        errors.append('The network needs a length array indexed by its links.')
    for e, pair in enumerate(edges):
        if not _sequence(pair) or len(pair) != 2 or not all(_node(v, n) for v in pair):
            errors.append(f'Link {e} needs two endpoints belonging to the network.')
        else:
            u, v = pair
            key = (min(u, v), max(u, v))
            if u == v:
                errors.append(f'Link {e} has the same site at both ends.')
            elif key in links:
                errors.append(f'Link {e} repeats the undirected link between nodes {u} and {v}.')
            else:
                links.add(key)
                adjacency[u].append(v)
                adjacency[v].append(u)
        length = _item(lengths, e)
        if not _number(length) or length <= 0:
            errors.append(f'Link {e} needs a finite positive physical length.')
    if n:
        reached = {0}
        pending = [0]
        while pending:
            u = pending.pop()
            for v in adjacency[u]:
                if v not in reached:
                    reached.add(v)
                    pending.append(v)
        if len(reached) != n:
            errors.append(f'The undirected network is disconnected. Node 0 reaches {len(reached)} of {n} nodes.')

    sink = data.get('sink_node')
    sink_valid = _node(sink, n)
    if not sink_valid:
        errors.append('The network needs one common sink belonging to its node set.')
    sources = data.get('source_nodes')
    demands = data.get('source_demands')
    if not _sequence(sources):
        errors.append('The network is missing its source list.')
        sources = []
    if _sequence(demands) and len(demands) > len(sources):
        errors.append('The demand array contains entries without a source.')
    seen_sources = set()
    for i, v in enumerate(sources):
        label = f'Source entry {i} (node {v!r})'
        if not _node(v, n):
            errors.append(f'{label} does not identify a network node.')
        else:
            if v in seen_sources:
                errors.append(f'{label} repeats a source node.')
            seen_sources.add(v)
            if v == sink:
                errors.append(f'{label} also identifies the sink.')
        if not sink_valid:
            errors.append(f'{label} lacks a valid common destination.')
        demand = _item(demands, i)
        if not _integer(demand) or demand < 0:
            errors.append(f'{label} needs a nonnegative integer demand.')

    types = data.get('cable_types')
    capacities = data.get('cable_capacities')
    costs = data.get('cable_unit_costs')
    if not _sequence(types):
        errors.append('The network is missing its cable catalog.')
        types = []
    for name, values in [('capacity', capacities), ('unit cost', costs)]:
        if _sequence(values) and len(values) > len(types):
            errors.append(f'The catalog has {name} entries without a cable type.')
    last_capacity = last_cost = last_ratio = last_id = None
    for j, cable in enumerate(types):
        label = f'Cable type {cable!r} at catalog position {j}'
        if type(cable) is not int or cable < 1:
            errors.append(f'{label} needs a positive integer catalog ID.')
        else:
            if last_id is not None and cable <= last_id:
                errors.append(f'{label} is out of catalog ID order or repeats an ID.')
            last_id = cable
        capacity = _item(capacities, j)
        cost = _item(costs, j)
        valid_capacity = _number(capacity) and capacity > 0
        valid_cost = _number(cost) and cost >= 0
        if valid_capacity:
            if last_capacity is not None and capacity < last_capacity:
                errors.append(f'{label} decreases capacity in catalog order.')
            last_capacity = capacity
        else:
            errors.append(f'{label} needs a finite positive capacity.')
        if valid_cost:
            if last_cost is not None and cost < last_cost:
                errors.append(f'{label} decreases unit-length cost in catalog order.')
            last_cost = cost
        else:
            errors.append(f'{label} needs a finite nonnegative cost per unit length.')
        if valid_capacity and valid_cost:
            a, b = cost.as_integer_ratio()
            c, d = capacity.as_integer_ratio()
            numerator, denominator = a * d, b * c
            if last_ratio is not None and numerator * last_ratio[1] >= last_ratio[0] * denominator:
                errors.append(f'{label} fails the strict decrease in cost per unit of capacity.')
            last_ratio = (numerator, denominator)
    return errors


def _matrix(solution, field, height, width, counts, errors):
    values = solution.get(field)
    if not _sequence(values) or len(values) != height:
        errors.append(f'{field} must contain exactly {height} edge rows.')
    rows = []
    for e in range(height):
        row = _item(values, e)
        if not _sequence(row) or len(row) != width:
            if row is not None or (_sequence(values) and e < len(values)):
                errors.append(f'{field} on edge {e} needs exactly {width} entries.')
            rows.append(None)
            continue
        valid = True
        for j, value in enumerate(row):
            if counts:
                if not _integer(value) or value < 0:
                    errors.append(f'Cable count on edge {e} at catalog position {j} must be a nonnegative integer.')
                    valid = False
            elif not _number(value) or value < 0:
                errors.append(f'Traffic on edge {e} in direction {j} must be finite and nonnegative.')
                valid = False
        rows.append(row if valid else None)
    return rows


def _scaled(value, scale):
    numerator, denominator = value.as_integer_ratio()
    return numerator * (scale // denominator)


def check_solution(data, solution):
    if not isinstance(solution, dict):
        return ['The solution must supply the cable and traffic matrices.']
    edges = data['edges']
    capacities = data['cable_capacities']
    m = len(edges)
    errors = []
    counts = _matrix(solution, 'cables_installed', m, len(data['cable_types']), True, errors)
    flows = _matrix(solution, 'traffic_flow', m, 2, False, errors)
    # Binary floating-point denominators are powers of two. A common scale
    # preserves small residuals even when opposing traffic volumes are large.
    scale = max((value.as_integer_ratio()[1] for row in flows if row is not None for value in row), default=1)
    for capacity in capacities:
        scale = max(scale, capacity.as_integer_ratio()[1])
    bandwidth = [_scaled(capacity, scale) for capacity in capacities]
    n = data['num_nodes']
    balance = [0] * n
    expected = [0] * n
    complete = [True] * n
    sink = data['sink_node']
    for i, source in enumerate(data['source_nodes']):
        demand = int(data['source_demands'][i]) * scale
        expected[source] += demand
        expected[sink] -= demand
    for e, (u, v) in enumerate(edges):
        if flows[e] is None:
            complete[u] = complete[v] = False
            continue
        forward, reverse = (_scaled(value, scale) for value in flows[e])
        net = forward - reverse
        balance[u] += net
        balance[v] -= net
        if counts[e] is not None:
            installed = sum(int(value) * bandwidth[j] for j, value in enumerate(counts[e]))
            if (forward + reverse - installed) * TOLERANCE_DENOMINATOR > scale:
                errors.append(f'Combined traffic in both directions exceeds installed bandwidth on edge {e}.')
    for v in range(n):
        if complete[v] and abs(balance[v] - expected[v]) * TOLERANCE_DENOMINATOR > scale:
            errors.append(f'Node {v} violates flow balance. Its required net outflow is {expected[v] // scale}.')
    return errors


def solution_objective(data, solution):
    counts = solution['cables_installed']
    costs = data['cable_unit_costs']
    return math.fsum(data['edge_lengths'][e] * costs[j] * counts[e][j]
                     for e in range(len(data['edges']))
                     for j in range(len(data['cable_types'])))


def _route_batch(adjacency, sink, supply, traffic, rng):
    # Supply and traffic are measured in half bandwidth units during construction.
    parent = {sink: None}
    order = [sink]
    frontier = list(adjacency[sink])
    while frontier:
        k = rng.randrange(len(frontier))
        frontier[k], frontier[-1] = frontier[-1], frontier[k]
        u, v, edge, toward_parent = frontier.pop()
        if v in parent:
            continue
        parent[v] = (u, edge, toward_parent)
        order.append(v)
        frontier.extend(adjacency[v])
    for v in reversed(order[1:]):
        u, edge, direction = parent[v]
        traffic[edge][direction] += supply[v]
        supply[u] += supply[v]


def random_solutions(data, seed, count):
    if count <= 0:
        return []
    rng = random.Random(seed)
    n = data['num_nodes']
    edges = data['edges']
    capacities = data['cable_capacities']
    q = len(data['cable_types'])
    adjacency = [[] for _ in range(n)]
    for e, (u, v) in enumerate(edges):
        adjacency[u].append((u, v, e, 1))
        adjacency[v].append((v, u, e, 0))
    results = []
    seen = set()
    for _ in range(count):
        first, second = [0] * n, [0] * n
        for i, source in enumerate(data['source_nodes']):
            units = 2 * int(data['source_demands'][i])
            share = rng.randrange(units + 1)
            first[source] += share
            second[source] += units - share
        traffic = [[0, 0] for _ in edges]
        for supply in (first, second):
            _route_batch(adjacency, data['sink_node'], supply, traffic, rng)
        counts = [[0] * q for _ in edges]
        for e, row in enumerate(traffic):
            load = sum(row)
            if load:
                j = rng.randrange(q)
                whole, remainder = divmod(load, 2 * capacities[j])
                counts[e][j] = int(whole)
                if remainder:
                    k = rng.randrange(q)
                    counts[e][k] += math.ceil(remainder / (2 * capacities[k]))
        flows = [[forward / 2, reverse / 2] for forward, reverse in traffic]
        flow_key = tuple(map(tuple, traffic))
        key = (flow_key, tuple(map(tuple, counts)))
        if key in seen:
            if not edges or not q:
                break
            e, j = rng.randrange(len(edges)), rng.randrange(q)
            while key in seen:
                counts[e][j] += 1
                key = (flow_key, tuple(map(tuple, counts)))
        candidate = {'cables_installed': counts, 'traffic_flow': flows}
        if check_solution(data, candidate):
            raise ValueError('Constructed routing failed validation on the supplied instance.')
        seen.add(key)
        results.append(candidate)
    return results
