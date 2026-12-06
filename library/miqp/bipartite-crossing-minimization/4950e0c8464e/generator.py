import random
from itertools import combinations
from pyscipopt import Model, quicksum
from pyscipopt.recipes.nonlinear import set_nonlinear_objective


parameter_schema = [
    {'name': 'size_step', 'type': 'integer', 'default': 4, 'minimum': 0, 'maximum': 32, 'role': 'size', 'description': 'Number of two-vertex increments above ten vertices per layer.'},
    {'name': 'density_slot', 'type': 'integer', 'default': 9, 'minimum': 0, 'maximum': 17, 'role': 'data', 'description': 'Selects one of nine density levels for n <= 16 or two levels for n > 16.'}
]

DATA_FIELDS = {
    'layer_vertices': 'layer_vertices[layer][i] is the integer identifier of local vertex i on that layer. Each list includes its isolated vertices.',
    'edges': 'edges[e] is [i, a], the local endpoints on layers 0 and 1 of unweighted straight-line edge e. Each endpoint pair occurs once.',
    'density_percent': 'Integer target density d in percent of the n squared possible edges. The edge count is floor(d*n*n/100).'
}

SOLUTION_FIELDS = {
    'precedes': 'precedes[layer][i][j-i-1] is 1 if i precedes j and 0 if j precedes i, for i < j in the same reading direction on both lines. Each layer has one row per vertex, including an empty final row.'
}


def _xname(layer, i, j):
    return f'x_{layer}_{i}_{j}'


def generate_data(seed: int, profile: dict) -> dict:
    rng = random.Random(seed)
    n = 10 + 2 * int(profile['size_step'])
    slot = int(profile['density_slot'])
    levels = 9 if n <= 16 else 2
    density = 10 * (1 + levels * slot // 18)
    count = density * n * n // 100
    vertices = [[layer * n + i for i in range(n)] for layer in range(2)]
    witness = {
        _xname(layer, i, j): 1
        for layer, shore in enumerate(vertices)
        for i, j in combinations(range(len(shore)), 2)
    }
    selected = sorted(rng.sample(range(n * n), count))
    edges = [[t // n, t % n] for t in selected]
    return {'layer_vertices': vertices, 'edges': edges, 'density_percent': density, 'feasibility_witness': witness}


def _rectangle(edges):
    shores = [sorted({edge[layer] for edge in edges}) for layer in range(2)]
    if len(edges) != len(shores[0]) * len(shores[1]):
        return None
    # Every generated graph has at least ten edges, so one shore has a pair.
    layer = 0 if len(shores[0]) >= 2 else 1
    neighbors = len(shores[1 - layer])
    return layer, shores[layer], neighbors * (neighbors - 1) // 2


def _crossing_terms(edges, x):
    for (i, a), (j, b) in combinations(sorted(edges), 2):
        if i == j or a == b:
            continue
        p = x[0, i, j]
        q = x[1, a, b] if a < b else 1 - x[1, b, a]
        yield p + q - 2 * p * q


def build_model(data: dict) -> Model:
    model = Model('crossings')
    x = {}
    for layer, shore in enumerate(data['layer_vertices']):
        indices = range(len(shore))
        for i, j in combinations(indices, 2):
            x[layer, i, j] = model.addVar(name=_xname(layer, i, j), vtype='B', lb=0, ub=1)
        for i, j, k in combinations(indices, 3):
            triple = x[layer, i, j] + x[layer, j, k] - x[layer, i, k]
            suffix = f'_{layer}_{i}_{j}_{k}'
            model.addCons(triple >= 0, name='translower' + suffix)
            model.addCons(triple <= 1, name='transupper' + suffix)

    rectangle = _rectangle(data['edges'])
    if rectangle is None:
        objective = quicksum(_crossing_terms(data['edges'], x))
    else:
        layer, occupied, count = rectangle
        # For each occupied pair i < j, there are 2*count eligible edge pairs.
        # Exactly count have their opposite endpoints in reverse order, one
        # for each unordered pair of common neighbors. All i,j share this count.
        reverse = model.addVar(name='reversepairs', vtype='C', lb=count, ub=count)
        pairs = len(occupied) * (len(occupied) - 1) // 2
        forward = quicksum(x[layer, i, j] for i, j in combinations(occupied, 2))
        objective = forward * reverse + (pairs - forward) * (2 * count - reverse)
    set_nonlinear_objective(model, objective, 'minimize')
    return model


def solution_from_model(data, values) -> dict:
    precedes = []
    for layer, shore in enumerate(data['layer_vertices']):
        n = len(shore)
        precedes.append([[int(round(values[_xname(layer, i, j)])) for j in range(i + 1, n)] for i in range(n)])
    return {'precedes': precedes}


def model_from_solution(data, solution) -> dict:
    values = {
        _xname(layer, i, j): solution['precedes'][layer][i][j - i - 1]
        for layer, shore in enumerate(data['layer_vertices'])
        for i, j in combinations(range(len(shore)), 2)
    }
    rectangle = _rectangle(data['edges'])
    if rectangle is not None:
        values['reversepairs'] = rectangle[2]
    return values
