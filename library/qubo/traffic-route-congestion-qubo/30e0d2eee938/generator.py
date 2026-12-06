"""Traffic route assignment for one interval.

The supplied formulation specifies squared segment loads, a squared assignment
penalty, and substitution of single-route selections. The authorized synthetic
instance replaces Beijing map and GPS data with a directed district strip.
The inferred appearance count uses each distinct segment once per proposal.
Alternative pairs maximize the sum of three segment-set Jaccard distances.
"""

import math
import random
from itertools import combinations
from pyscipopt import Model, quicksum
from pyscipopt.recipes.nonlinear import set_nonlinear_objective


parameter_schema = [
    {'name': 'num_cars', 'type': 'integer', 'default': 418, 'minimum': 4, 'maximum': 3344, 'role': 'size', 'description': 'Number of taxis in the assignment interval.'},
    {'name': 'cars_per_district', 'type': 'integer', 'default': 12, 'minimum': 3, 'maximum': 12, 'role': 'difficulty', 'description': 'Maximum number of taxis sharing a district crossing.'}
]

DATA_FIELDS = {
    'num_cars': 'Number of cars in the interval, with contiguous zero-based car IDs.',
    'num_nodes': 'Number of road junctions and street endpoints, with contiguous zero-based node IDs.',
    'num_segments': 'Number of directed street segments, with contiguous zero-based segment IDs.',
    'road_segments': 'road_segments[s] gives the tail and head node IDs of segment s in travel order. Parallel streets have distinct segment IDs.',
    'car_sources': 'car_sources[i] is the pickup node ID for car i.',
    'car_destinations': 'car_destinations[i] is the arrival node ID for car i.',
    'candidate_routes': 'candidate_routes[i][j][k] is the segment ID at traversal position k of proposal j for car i. Proposal zero is the current route.'
}

SOLUTION_FIELDS = {
    'route_selected': 'route_selected[i][j] is 1 if car i takes proposal j and 0 otherwise. Exactly one entry per car is 1, including the sole entry of a single-proposal car.'
}


def _proposals(paths, rng):
    paths = sorted(paths)
    current = min(paths, key=len)
    alternatives = [path for path in paths if path != current]
    if len(alternatives) <= 2:
        return [current] + alternatives

    routes = [current] + alternatives
    segments = [set(path) for path in routes]
    pairs = list(combinations(range(len(routes)), 2))
    unions = [len(segments[a] | segments[b]) for a, b in pairs]
    # A common denominator preserves exact ties in the three-distance score.
    scale = math.lcm(*unions)
    distance = [[0] * len(routes) for _ in routes]
    for (a, b), union in zip(pairs, unions):
        distance[a][b] = len(segments[a] ^ segments[b]) * (scale // union)

    choices = list(combinations(range(1, len(routes)), 2))
    scores = [distance[0][a] + distance[0][b] + distance[a][b] for a, b in choices]
    best = max(scores)
    a, b = rng.choice([pair for pair, score in zip(choices, scores) if score == best])
    return [current, routes[a], routes[b]]


def generate_data(seed: int, profile: dict) -> dict:
    rng = random.Random(seed)
    n = int(profile['num_cars'])
    capacity = int(profile['cars_per_district'])
    districts = (n + capacity - 1) // capacity
    roads = []
    node_count = 0

    def fresh(count):
        nonlocal node_count
        start = node_count
        node_count += count
        return list(range(start, node_count))

    def street(tail, head):
        segment = len(roads)
        roads.append([tail, head])
        return segment

    def chain(nodes):
        return [street(a, b) for a, b in zip(nodes, nodes[1:])]

    city = fresh(districts)
    airport = fresh(districts)
    crossings = [[[street(city[d], airport[d])]] for d in range(districts)]
    for boundary in range(districts + 1):
        arterial_nodes = fresh(1 + rng.randint(1, 3))
        arterial = chain(arterial_nodes)
        for d in (boundary - 1, boundary):
            if 0 <= d < districts:
                last = street(arterial_nodes[-1], airport[d])
                for _ in range(2):
                    first = street(city[d], arterial_nodes[0])
                    crossings[d].append([first] + arterial + [last])

    order = list(range(n))
    rng.shuffle(order)
    sources = [0] * n
    destinations = [0] * n
    proposals = [[] for _ in range(n)]
    for position, i in enumerate(order):
        d = position % districts
        pickup = fresh(rng.randint(5, 9)) + [city[d]]
        arrival = [airport[d]] + fresh(rng.randint(5, 9))
        sources[i] = pickup[0]
        destinations[i] = arrival[-1]
        prefix = chain(pickup)
        suffix = chain(arrival)
        # Both private chains are forced. Only crossings ending at this
        # district's airport junction can reach this car's arrival chain.
        paths = [prefix + crossing + suffix for crossing in crossings[d]]
        proposals[i] = _proposals(paths, rng)

    witness = {f'q_{i}_{j}': int(j == 0)
               for i, routes in enumerate(proposals) if len(routes) > 1
               for j in range(len(routes))}
    return {
        'num_cars': n, 'num_nodes': node_count, 'num_segments': len(roads),
        'road_segments': roads, 'car_sources': sources, 'car_destinations': destinations,
        'candidate_routes': proposals, 'feasibility_witness': witness
    }


def _squared_sum(bits, offset):
    """Expand (offset + sum(bits)) squared, counting each unordered pair once."""
    diagonal = quicksum(bit * bit for bit in bits)
    pairs = quicksum(a * b for a, b in combinations(bits, 2))
    return offset * offset + 2 * offset * quicksum(bits) + diagonal + 2 * pairs


def build_model(data: dict) -> Model:
    model = Model('traffic')
    fixed = [0] * data['num_segments']
    users = [[] for _ in fixed]
    penalties = []
    weight = 0
    for i, routes in enumerate(data['candidate_routes']):
        distinct = [sorted(set(route)) for route in routes]
        weight = max(weight, sum(map(len, distinct)))
        if len(routes) == 1:
            for s in distinct[0]:
                fixed[s] += 1
            continue
        bits = []
        for j, segments in enumerate(distinct):
            bit = model.addVar(name=f'q_{i}_{j}', vtype='B', lb=0, ub=1)
            bits.append(bit)
            for s in segments:
                users[s].append(bit)
        penalties.append(_squared_sum(bits, -1))

    congestion = quicksum(_squared_sum(bits, count)
                          for count, bits in zip(fixed, users) if count or bits)
    objective = congestion + weight * quicksum(penalties)
    set_nonlinear_objective(model, objective, 'minimize')
    return model


def solution_from_model(data, values) -> dict:
    selected = []
    for i, routes in enumerate(data['candidate_routes']):
        row = [1] if len(routes) == 1 else [int(values[f'q_{i}_{j}'] > 0.5) for j in range(len(routes))]
        selected.append(row)
    return {'route_selected': selected}


def model_from_solution(data, solution) -> dict:
    selected = solution['route_selected']
    return {f'q_{i}_{j}': selected[i][j]
            for i, routes in enumerate(data['candidate_routes']) if len(routes) > 1
            for j in range(len(routes))}
