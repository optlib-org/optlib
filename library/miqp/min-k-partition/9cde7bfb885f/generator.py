from pyscipopt import Model, quicksum
from pyscipopt.recipes.nonlinear import set_nonlinear_objective


parameter_schema = [
    {'name': 'num_vertices', 'type': 'integer', 'default': 40, 'minimum': 4, 'maximum': 320, 'role': 'size', 'description': 'Number of vertices in the complete graph.'},
    {'name': 'max_parts', 'type': 'integer', 'default': 3, 'minimum': 2, 'maximum': 4, 'role': 'difficulty', 'description': 'Maximum number of nonempty parts.'},
]

DATA_FIELDS = {
    'num_vertices': 'Number n of vertices, labeled 1 through n.',
    'max_parts': 'Maximum number k of nonempty parts, with available labels 1 through k.',
    'edges': 'edges[e] is the pair [i, j] of vertex labels for undirected edge e, with i < j, listed once in lexicographic order.',
    'edge_weights': 'edge_weights[e] is the cost in objective units incurred when the endpoints of edges[e] share a part.',
}

SOLUTION_FIELDS = {
    'vertex_assignment': 'vertex_assignment[i-1][p-1] is 1 if vertex i belongs to part p and 0 otherwise, in an n by k binary array.',
}


def _x_name(i, p):
    return f'x_{i}_{p}'


def generate_data(seed: int, profile: dict) -> dict:
    n = int(profile['num_vertices'])
    k = int(profile['max_parts'])
    witness = {
        _x_name(i, p): int(p == 1)
        for i in range(1, n + 1)
        for p in range(1, k + 1)
    }
    edges = [[i, j] for i in range(1, n + 1) for j in range(i + 1, n + 1)]
    return {
        'num_vertices': n,
        'max_parts': k,
        'edges': edges,
        'edge_weights': [j - i for i, j in edges],
        'feasibility_witness': witness,
    }


def build_model(data: dict) -> Model:
    model = Model('minimum_k_partition')
    k = data['max_parts']
    x = []
    for i in range(1, data['num_vertices'] + 1):
        row = [
            model.addVar(name=_x_name(i, p), vtype='B', lb=0, ub=1)
            for p in range(1, k + 1)
        ]
        x.append(row)
        model.addCons(quicksum(row) == 1, name=f'assign_{i}')

    objective = quicksum(
        weight * x[i - 1][p] * x[j - 1][p]
        for (i, j), weight in zip(data['edges'], data['edge_weights'])
        for p in range(k)
    )
    set_nonlinear_objective(model, objective, 'minimize')
    return model


def solution_from_model(data: dict, values: dict) -> dict:
    return {'vertex_assignment': [
        [int(round(values[_x_name(i, p)])) for p in range(1, data['max_parts'] + 1)]
        for i in range(1, data['num_vertices'] + 1)
    ]}


def model_from_solution(data: dict, solution: dict) -> dict:
    assignment = solution['vertex_assignment']
    return {
        _x_name(i, p): assignment[i - 1][p - 1]
        for i in range(1, data['num_vertices'] + 1)
        for p in range(1, data['max_parts'] + 1)
    }
