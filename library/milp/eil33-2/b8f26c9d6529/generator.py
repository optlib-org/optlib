import math
import random
import numpy as np
import pyscipopt


parameter_schema = [
    {'name': 'num_customers', 'type': 'integer', 'default': 32, 'minimum': 8, 'maximum': 256, 'role': 'size', 'description': 'Number of delivery locations excluding the depot.'},
    {'name': 'routes_per_customer', 'type': 'integer', 'default': 128, 'minimum': 4, 'maximum': 144, 'role': 'difficulty', 'description': 'Number of extra tours sampled per anchor, subject to availability.'}
]

DATA_FIELDS = {
    'num_customers': 'Number of customer stops excluding the depot.',
    'nodes': 'Location identifiers in matrix order, with depot 0 followed by customers 1 through num_customers.',
    'coordinates': 'coordinates[i] gives the planar [x, y] position of node i in synthetic distance units.',
    'node_demands': 'node_demands[i] gives the delivery quantity at node i in load units, zero at the depot.',
    'vehicle_capacity': 'Maximum departure load of each vehicle in load units.',
    'arc_costs': 'arc_costs[i][j] gives the travel cost from node i to node j in calibrated cost units.',
    'num_routes': 'Number of distinct ordered routes in the restricted pool.',
    'candidate_routes': 'candidate_routes[r] lists the node identifiers of route r in travel order, including both depot endpoints.',
    'route_costs': 'route_costs[r] gives the total travel cost of route r in calibrated cost units, including its return to the depot.'
}

SOLUTION_FIELDS = {
    'route_selected': 'route_selected[r] is 1 if route r in pool order is selected and 0 otherwise.'
}


def _length(route, arcs):
    return sum(arcs[i][j] for i, j in zip(route, route[1:]))


def _distinct_ranks(rng, total, count):
    # Floyd sampling gives a uniform subset with one draw per retained rank.
    used = set()
    for upper in range(total - min(total, count), total):
        draw = rng.randrange(upper + 1)
        rank = upper if draw in used else draw
        used.add(rank)
        yield rank


def _insert_tour(anchor, stops, distances):
    route = [0, anchor, 0]
    for node in sorted(stops):
        def increase(pos):
            left, right = route[pos - 1], route[pos]
            return distances[left][node] + distances[node][right] - distances[left][right]

        pos = min(range(2, len(route)), key=increase)
        route.insert(pos, node)
    return route


def _anchor_draws(rng, anchor, customers, demands, capacity, distances, extra_count, batches):
    nearest = sorted((j for j in customers if j != anchor), key=lambda j: (distances[anchor][j], j))[:16]
    m = len(nearest)
    max_count = min(12, len(customers) - 1) - 1
    budget = capacity - demands[anchor]
    # ways[p, k, b] counts k-element subsets of nearest[p:] with load at most b.
    ways = np.zeros((m + 1, max_count + 1, budget + 1), dtype=np.int64)
    ways[m, 0, :] = 1
    for p in reversed(range(m)):
        weight = demands[nearest[p]]
        ways[p] = ways[p + 1]
        ways[p, 1:, weight:] = ways[p + 1, 1:, weight:] + ways[p + 1, :-1, :-weight]

    counts = [int(ways[0, k, budget]) for k in range(5, max_count + 1)]
    total = sum(counts)
    for batch, requested in zip(batches, [4, 4, extra_count]):
        for rank in _distinct_ranks(rng, total, requested):
            for needed, block in enumerate(counts, start=5):
                if rank < block:
                    break
                rank -= block
            remaining = budget
            stops = []
            for p, node in enumerate(nearest):
                if needed == 0:
                    break
                skip = int(ways[p + 1, needed, remaining])
                if rank >= skip:
                    rank -= skip
                    stops.append(node)
                    remaining -= demands[node]
                    needed -= 1
            batch.append(_insert_tour(anchor, stops, distances))


def generate_data(seed: int, profile: dict) -> dict:
    n = int(profile['num_customers'])
    extra_count = int(profile['routes_per_customer'])
    rng = random.Random(seed)
    nodes = list(range(n + 1))
    customers = nodes[1:]
    routes = [[0, i, 0] for i in customers]
    centers = [[1, 0], [0, 1], [-1, 0], [0, -1]]
    coordinates = [[0.0, 0.0]]
    demands = [0]
    capacity = 72
    for i in customers:
        cx, cy = rng.choice(centers)
        radius = 0.45 * math.sqrt(rng.random())
        angle = math.tau * rng.random()
        coordinates.append([cx + radius * math.cos(angle), cy + radius * math.sin(angle)])
        demands.append(rng.randint(4, 8))
    distances = [[math.dist(origin, dest) for dest in coordinates] for origin in coordinates]

    batches = [[], [], []]
    for anchor in customers:
        _anchor_draws(rng, anchor, customers, demands, capacity, distances, extra_count, batches)
    first, second, extras = batches
    prices = [distances[0][i] + distances[i][0] for i in nodes]

    def reduced_cost(route):
        return _length(route, distances) - sum(prices[i] for i in route[1:-1])

    scored = [(reduced_cost(route), route) for route in first]
    occupied = set()
    for reduced, route in sorted(scored, key=lambda entry: entry[0]):
        stops = route[1:-1]
        if reduced < 0 and occupied.isdisjoint(stops):
            routes.append(route)
            occupied.update(stops)
            factor = _length(route, distances) / sum(prices[i] for i in stops)
            for i in stops:
                prices[i] = prices[i] * factor

    seen = {tuple(route) for route in routes}
    for batch in ([route for route in second if reduced_cost(route) < 0], extras):
        for route in batch:
            key = tuple(route)
            if key not in seen:
                seen.add(key)
                routes.append(route)

    lengths = sorted(_length(route, distances) for route in routes)
    size = len(routes)
    median = (lengths[(size - 1) // 2] + lengths[size // 2]) / 2
    scale = 266.417 / median
    arc_costs = [[scale * d for d in row] for row in distances]
    return {
        'num_customers': n,
        'nodes': nodes,
        'coordinates': coordinates,
        'node_demands': demands,
        'vehicle_capacity': capacity,
        'arc_costs': arc_costs,
        'num_routes': size,
        'candidate_routes': routes,
        'route_costs': [_length(route, arc_costs) for route in routes],
        'feasibility_witness': {f'x_{r}': int(len(route) == 3) for r, route in enumerate(routes)}
    }


def build_model(data: dict) -> pyscipopt.Model:
    model = pyscipopt.Model('RestrictedRoutes')
    indices = range(data['num_routes'])
    x = [model.addVar(name=f'x_{r}', vtype='B', lb=0, ub=1) for r in indices]
    incident = [[] for i in range(data['num_customers'] + 1)]
    for r, route in enumerate(data['candidate_routes']):
        for i in route[1:-1]:
            incident[i].append(r)
    for i in data['nodes'][1:]:
        terms = [x[r] for r in incident[i]]
        if terms:
            model.addCons(pyscipopt.quicksum(terms) == 1, name=f'visit_{i}')
        else:
            zero = model.addVar(name=f'missing_{i}', vtype='C', lb=0, ub=0)
            model.addCons(zero == 1, name=f'visit_{i}')
    model.setObjective(pyscipopt.quicksum(data['route_costs'][r] * x[r] for r in indices), 'minimize')
    return model


def solution_from_model(data, values) -> dict:
    return {'route_selected': [int(round(values[f'x_{r}'])) for r in range(data['num_routes'])]}


def model_from_solution(data, solution) -> dict:
    return {f'x_{r}': solution['route_selected'][r] for r in range(data['num_routes'])}
