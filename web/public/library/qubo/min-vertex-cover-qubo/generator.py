import random
from pyscipopt import Model, quicksum
from pyscipopt.recipes.nonlinear import set_nonlinear_objective


DATA_FIELDS = {
    'num_vertices': 'Number n of vertices, including isolates, with identifiers 0 through n - 1.',
    'edges': 'Undirected edges in lexicographic order, each stored once as [i, j] with i < j. The list length is the edge count.',
    'vertex_weights': 'Array of n selection costs in weight units, indexed by vertex identifier.',
    'penalty': 'Cost P in weight units per uncovered edge, strictly greater than every vertex weight.',
    'vertex_positions': 'Geometric graphs only. Entry i is vertex i\'s [x, y] position in unit-square length units. Omitted for G(n,p).',
    'graph_parameters': 'Configured graph inputs. geometric selects the geometric family when true. edge_probability is the dimensionless pair inclusion probability for G(n,p). radius is the inclusive geometric distance cutoff in unit-square length units. Both settings are recorded for every profile.'
}

SOLUTION_FIELDS = {
    'selected_vertices': 'Binary array of length n in vertex identifier order. Entry i is 1 if vertex i is selected and 0 otherwise.'
}


def generate_data(seed: int, profile: dict) -> dict:
    rng = random.Random(seed)
    n = int(profile['num_vertices'])
    weight_max = int(profile['weight_max'])
    graph_parameters = {
        'geometric': profile['geometric'],
        'edge_probability': float(profile['edge_probability']),
        'radius': float(profile['radius'])
    }
    data = {
        'num_vertices': n,
        'graph_parameters': graph_parameters,
        'feasibility_witness': {f'x_{i}': 1 for i in range(n)}
    }
    if graph_parameters['geometric']:
        positions = [[rng.random(), rng.random()] for _ in range(n)]
        data['vertex_positions'] = positions
        radius_squared = graph_parameters['radius'] ** 2
        edges = []
        for i, (xi, yi) in enumerate(positions):
            for j in range(i + 1, n):
                dx = xi - positions[j][0]
                dy = yi - positions[j][1]
                if dx * dx + dy * dy <= radius_squared:
                    edges.append([i, j])
    else:
        probability = graph_parameters['edge_probability']
        edges = [[i, j] for i in range(n) for j in range(i + 1, n)
                 if rng.random() < probability]
    data['edges'] = edges
    data['vertex_weights'] = [rng.randint(1, weight_max) for _ in range(n)]
    data['penalty'] = 1 + max(data['vertex_weights'])
    return data


def build_model(data: dict) -> Model:
    model = Model('VertexCover')
    n = data['num_vertices']
    x = [model.addVar(name=f'x_{i}', vtype='B', lb=0, ub=1) for i in range(n)]
    weights = data['vertex_weights']
    edges = data['edges']
    penalty = data['penalty']
    if edges:
        degree = [0] * n
        for i, j in edges:
            degree[i] += 1
            degree[j] += 1
        linear = quicksum((weights[i] - penalty * degree[i]) * x[i] for i in range(n))
        pair_cost = quicksum(penalty * x[i] * x[j] for i, j in edges)
        objective = penalty * len(edges) + linear + pair_cost
    else:
        # A binary square preserves the selection cost even for a single isolated vertex.
        objective = quicksum(weights[i] * x[i] * x[i] for i in range(n))
    set_nonlinear_objective(model, objective, 'minimize')
    return model


def solution_from_model(data: dict, values: dict) -> dict:
    selected = [int(round(values[f'x_{i}'])) for i in range(data['num_vertices'])]
    return {'selected_vertices': selected}


def model_from_solution(data: dict, solution: dict) -> dict:
    selected = solution['selected_vertices']
    return {f'x_{i}': selected[i] for i in range(data['num_vertices'])}
