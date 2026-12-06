import math
import random
from pyscipopt import Model, quicksum
from pyscipopt.recipes.nonlinear import set_nonlinear_objective


parameter_schema = [
    {'name': 'num_buses', 'type': 'integer', 'default': 300, 'minimum': 3, 'maximum': 2400, 'role': 'size', 'description': 'Number of buses in the synthetic transmission grid.'}
]

DATA_FIELDS = {
    'num_buses': 'Number of buses, with bus identifiers from 0 through num_buses - 1.',
    'branches': 'List in lexicographic branch order. Each [i, j] with i < j identifies the two buses joined by one undirected branch.',
    'bus_locations': 'List in bus identifier order. Each [east, north] gives the synthetic bus coordinates in kilometres.'
}

SOLUTION_FIELDS = {
    'pmu_placed': 'List of binary values in bus order. A one means a PMU is installed at that bus.',
    'surplus_bits': 'Lists of binary values in bus order, least significant bit first. At zero penalty their weighted sum at bus i equals the number of PMUs observing i minus one.'
}


def _closed_neighborhoods(data):
    neighbors = [{i} for i in range(data['num_buses'])]
    for i, j in data['branches']:
        neighbors[i].add(j)
        neighbors[j].add(i)
    return [sorted(row) for row in neighbors]


def _root(parent, i):
    while parent[i] != i:
        parent[i] = parent[parent[i]]
        i = parent[i]
    return i


def generate_data(seed: int, profile: dict) -> dict:
    n = int(profile['num_buses'])
    rng = random.Random(seed)
    width = math.isqrt(n - 1) + 1
    locations = []
    for i in range(n):
        row, col = divmod(i, width)
        east = 25 * col + 30 * (col // 4) + rng.uniform(-8, 8)
        north = 25 * row + 30 * (row // 4) + rng.uniform(-8, 8)
        locations.append([east, north])

    corridors = []
    for i in range(n):
        row, col = divmod(i, width)
        for dr, dc in ((0, 1), (1, -1), (1, 0), (1, 1)):
            next_col = col + dc
            j = (row + dr) * width + next_col
            if 0 <= next_col < width and j < n:
                corridors.append([math.dist(locations[i], locations[j]), i, j])
    corridors.sort()

    parent = list(range(n))
    branches = []
    extra = []
    for _, i, j in corridors:
        a = _root(parent, i)
        b = _root(parent, j)
        if a != b:
            parent[b] = a
            branches.append([i, j])
        else:
            extra.append([i, j])
    target = min(len(corridors), (409 * n + 150) // 300)
    branches.extend(extra[:target - len(branches)])
    branches.sort()

    data = {'num_buses': n, 'branches': branches, 'bus_locations': locations}
    witness = {}
    for i, neighborhood in enumerate(_closed_neighborhoods(data)):
        degree = len(neighborhood) - 1
        witness[f'x_{i}'] = 1
        for mu in range(degree.bit_length()):
            witness[f'z_{i}_{mu}'] = (degree >> mu) & 1
    data['feasibility_witness'] = witness
    return data


def build_model(data: dict) -> Model:
    model = Model('PMU')
    x = [model.addVar(name=f'x_{i}', vtype='B', lb=0, ub=1) for i in range(data['num_buses'])]
    penalties = []
    for i, neighborhood in enumerate(_closed_neighborhoods(data)):
        degree = len(neighborhood) - 1
        weighted_bits = [(1, x[j]) for j in neighborhood]
        for mu in range(degree.bit_length()):
            bit = model.addVar(name=f'z_{i}_{mu}', vtype='B', lb=0, ub=1)
            weighted_bits.append((-(1 << mu), bit))

        # In the squared residual, a*a*v*v - 2*a*v equals a*(a-2)*v*v for a bit v.
        diagonal = quicksum(a * (a - 2) * v * v for a, v in weighted_bits)
        pairs = quicksum(2 * a * b * v * w
                         for p, (a, v) in enumerate(weighted_bits)
                         for b, w in weighted_bits[:p])
        penalties.append(1 + diagonal + pairs)

    installation_cost = quicksum(v * v for v in x)
    objective = installation_cost + 2 * quicksum(penalties)
    set_nonlinear_objective(model, objective, 'minimize')
    return model


def solution_from_model(data, values) -> dict:
    placements = [int(round(values[f'x_{i}'])) for i in range(data['num_buses'])]
    bits = []
    for i, neighborhood in enumerate(_closed_neighborhoods(data)):
        width = (len(neighborhood) - 1).bit_length()
        bits.append([int(round(values[f'z_{i}_{mu}'])) for mu in range(width)])
    return {'pmu_placed': placements, 'surplus_bits': bits}


def model_from_solution(data, solution) -> dict:
    values = {}
    for i, neighborhood in enumerate(_closed_neighborhoods(data)):
        values[f'x_{i}'] = solution['pmu_placed'][i]
        for mu in range((len(neighborhood) - 1).bit_length()):
            values[f'z_{i}_{mu}'] = solution['surplus_bits'][i][mu]
    return values
