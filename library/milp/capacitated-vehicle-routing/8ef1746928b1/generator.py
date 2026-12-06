import math
import numpy
import pyscipopt


parameter_schema = [
    {'name': 'customer_tens', 'type': 'integer', 'default': 5, 'minimum': 2, 'maximum': 100, 'role': 'size', 'description': 'Number of groups of ten customers.'},
    {'name': 'batch_rank', 'type': 'integer', 'default': 1, 'minimum': 1, 'maximum': 100, 'role': 'data', 'description': 'One-based position in the seeded 100-instance attribute plan.'}
]

DATA_FIELDS = {
    'num_customers': 'Number n of delivery customers, excluding the depot.',
    'coordinates': 'coordinates[i] is [x, y] in integer grid units for node i, with depot 0 and customers 1 through n.',
    'demands': 'demands[i-1] is the positive integer delivery quantity for customer i in load units.',
    'vehicle_capacity': 'Common vehicle capacity Q in integer load units per route.',
    'travel_costs': 'travel_costs[i][j] is the rounded Euclidean distance in grid units from node i to node j.',
    'depot_positioning': 'Depot location category, one of central, eccentric or random.',
    'customer_positioning': 'Customer location category, one of random, clustered or random-clustered.',
    'demand_distribution': 'Customer demand category, one of U, 1-10, 5-10, 1-100, 50-100, Q or SL.',
    'target_route_size': 'Target r for n divided by the minimum feasible route count, in customers per route.'
}

SOLUTION_FIELDS = {
    'routes': 'Unordered list of nonempty routes, each an ordered list of customer IDs with the depot implicit at both ends.'
}


def _category(rng, categories, index):
    plan = []
    for start in range(0, 100, len(categories)):
        plan.extend(rng.permutation(categories).tolist())
    return plan[index]


def _coordinates(rng, n, depot_kind, customer_kind):
    side = 1001
    if depot_kind == 'random':
        depot = int(rng.integers(side * side))
    elif depot_kind == 'central':
        depot = 500 * side + 500
    else:
        depot = 0
    nodes = [depot]
    vacant = numpy.ones(side * side, dtype=bool)
    vacant[depot] = False
    if customer_kind != 'random':
        clustered = n if customer_kind == 'clustered' else n // 2
        seeds = rng.choice(numpy.flatnonzero(vacant), size=int(rng.integers(3, 9)), replace=False)
        nodes.extend(seeds.tolist())
        vacant[seeds] = False
        axis = numpy.arange(side)
        weights = numpy.zeros((side, side))
        for seed_point in seeds:
            x, y = divmod(int(seed_point), side)
            distance = numpy.hypot(axis[:, None] - x, axis[None, :] - y)
            weights += numpy.exp(-distance / 40.0)
        # Exponential clocks in arrival order sample vacant points by their remaining weights.
        clocks = rng.exponential(size=side * side) / weights.ravel()
        clocks[~vacant] = numpy.inf
        count = clustered - len(seeds)
        first = numpy.argpartition(clocks, count - 1)[:count]
        selected = first[numpy.argsort(clocks[first], kind='stable')]
        nodes.extend(selected.tolist())
        vacant[selected] = False
    remaining = n + 1 - len(nodes)
    if remaining:
        nodes.extend(rng.choice(numpy.flatnonzero(vacant), size=remaining, replace=False).tolist())
    return [[point // side, point % side] for point in nodes]


def _intervals(rng, coordinates, kind, r):
    n = len(coordinates) - 1
    if kind == 'Q':
        return [[51, 100] if (x >= 500) == (y >= 500) else [1, 50] for x, y in coordinates[1:]]
    if kind == 'SL':
        counts = []
        for m in range(7 * n // 10, 95 * n // 100 + 1):
            small_total = 11 * (m // 2) + m % 2
            if math.ceil(r * (100 * (n - m) + small_total) / n) >= 100:
                counts.append(m)
        m = int(rng.choice(counts))
        small = set(rng.choice(n, size=m, replace=False).tolist())
        return [[1, 10] if i in small else [50, 100] for i in range(n)]
    low, high = [int(endpoint) for endpoint in kind.split('-')]
    return [[low, high] for i in range(n)]


def _pair_rows(table, indices, endpoint_sum):
    for a, b in zip(indices[::2], indices[1::2]):
        table[b] = endpoint_sum - table[a]


def _demands(rng, coordinates, kind, r):
    n = len(coordinates) - 1
    if kind == 'U':
        return [1] * n
    intervals = _intervals(rng, coordinates, kind, r)
    widths = {hi - lo + 1 for lo, hi in intervals}
    columns = math.lcm(*widths)
    table = numpy.empty((n, columns), dtype=numpy.int64)
    for i, (lo, hi) in enumerate(intervals):
        table[i] = numpy.resize(rng.permutation(numpy.arange(lo, hi + 1)), columns)
    capacities = numpy.ceil(r * table.sum(axis=0) / n)
    if numpy.any(table.max(axis=0) > capacities):
        order = rng.permutation(n).tolist()
        low = [i for i in order if intervals[i][0] == 1]
        high = [i for i in order if intervals[i][0] != 1]
        if kind == 'SL':
            table[high] = table[high[0]].copy()
            _pair_rows(table, low, 11)
        elif kind == 'Q' and low and high:
            t = rng.permutation(numpy.arange(1, 51))
            table[high] = 50 + t
            triples_end = len(low) - len(low) % 3
            for j in range(0, triples_end, 3):
                a, b, c = low[j:j + 3]
                table[a] = t
                table[c] = 51 - table[b]
            for i in low[triples_end:]:
                table[i] = t
        else:
            _pair_rows(table, order, sum(intervals[0]))
    return table[:, int(rng.integers(columns))].tolist()


def _travel_costs(coordinates):
    costs = [[0] * len(coordinates) for point in coordinates]
    for i, (x, y) in enumerate(coordinates):
        for j in range(i):
            a, b = coordinates[j]
            cost = math.floor(math.hypot(x - a, y - b) + 0.5)
            costs[i][j] = cost
            costs[j][i] = cost
    return costs


def generate_data(seed: int, profile: dict) -> dict:
    n = 10 * int(profile['customer_tens'])
    index = int(profile['batch_rank']) - 1
    data = {'num_customers': n}
    singletons = [[i] for i in range(1, n + 1)]
    data['feasibility_witness'] = model_from_solution(data, {'routes': singletons})
    rng = numpy.random.Generator(numpy.random.PCG64(seed))
    depot = _category(rng, ['central', 'eccentric', 'random'], index)
    customers = _category(rng, ['random', 'clustered', 'random-clustered'], index)
    demand_kind = _category(rng, ['U', '1-10', '5-10', '1-100', '50-100', 'Q', 'SL'], index)
    quintiles = numpy.sort(rng.triangular(3.0, 6.0, 25.0, size=100)).reshape(5, 20)
    for group in quintiles:
        rng.shuffle(group)
    r = float(quintiles[index % 5, index // 5])
    # Each rank shares the attribute plan and has a separate stream segment for instance data.
    rng.bit_generator.advance((index + 1) << 64)
    coordinates = _coordinates(rng, n, depot, customers)
    demands = _demands(rng, coordinates, demand_kind, r)
    data.update(coordinates=coordinates, demands=demands, vehicle_capacity=math.ceil(r * sum(demands) / n),
                travel_costs=_travel_costs(coordinates), depot_positioning=depot, customer_positioning=customers,
                demand_distribution=demand_kind, target_route_size=r)
    return data


def _arc(i, j):
    return f'x_{i}_{j}'


def build_model(data: dict) -> pyscipopt.Model:
    model = pyscipopt.Model('CVRP')
    n = data['num_customers']
    nodes = range(n + 1)
    customers = range(1, n + 1)
    demand = data['demands']
    limit = data['vehicle_capacity']
    costs = data['travel_costs']
    x = [[model.addVar(name=_arc(i, j), vtype='B', lb=0, ub=1) if i != j else None for j in nodes] for i in nodes]
    u = [None] + [model.addVar(name=f'u_{i}', vtype='C', lb=demand[i - 1], ub=limit) for i in customers]
    for i in customers:
        model.addCons(pyscipopt.quicksum(x[j][i] for j in nodes if j != i) == 1, name=f'arrival_{i}')
        model.addCons(pyscipopt.quicksum(x[i][j] for j in nodes if j != i) == 1, name=f'departure_{i}')
        for j in customers:
            if i != j:
                model.addCons(u[j] >= u[i] + demand[j - 1] - limit * (1 - x[i][j]), name=f'capacity_{i}_{j}')
    model.setObjective(pyscipopt.quicksum(costs[i][j] * x[i][j] for i in nodes for j in nodes if i != j), 'minimize')
    return model


def solution_from_model(data, values) -> dict:
    n = data['num_customers']
    customers = range(1, n + 1)
    successor = [0] + [next(j for j in range(n + 1) if j != i and values[_arc(i, j)] > 0.5) for i in customers]
    routes = []
    for first in customers:
        if values[_arc(0, first)] > 0.5:
            route = []
            node = first
            while node:
                route.append(node)
                node = successor[node]
            routes.append(route)
    return {'routes': routes}


def model_from_solution(data, solution) -> dict:
    nodes = range(data['num_customers'] + 1)
    values = {_arc(i, j): 0 for i in nodes for j in nodes if i != j}
    for route in solution['routes']:
        previous = 0
        for customer in route:
            values[_arc(previous, customer)] = 1
            previous = customer
        values[_arc(previous, 0)] = 1
    return values
