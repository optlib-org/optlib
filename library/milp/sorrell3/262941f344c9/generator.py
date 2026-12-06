import random
import pyscipopt


parameter_schema = [
    {'name': 'num_vertices', 'type': 'integer', 'default': 224, 'minimum': 12, 'maximum': 1792, 'role': 'size', 'description': 'Number of vertices, including isolated vertices.'},
    {'name': 'density_setting', 'type': 'integer', 'default': 2, 'minimum': 0, 'maximum': 2, 'role': 'difficulty', 'description': 'Settings 0, 1 and 2 give edge probabilities 0.2, 0.5 and 0.7, respectively.'}
]

DATA_FIELDS = {
    'num_vertices': 'Count of all vertices, including isolated vertices, with identifiers from 0 through num_vertices - 1.',
    'graph': 'List in lexicographic edge order. Each entry [u, v] gives the unitless vertex identifiers of one undirected edge, stored once with u < v.'
}

SOLUTION_FIELDS = {
    'selected_vertices': 'Binary vector in vertex identifier order, with 1 for a selected vertex and 0 for an excluded vertex.'
}


def generate_data(seed: int, profile: dict) -> dict:
    n = int(profile['num_vertices'])
    witness = {f'x_{v}': int(v == 0) for v in range(n)}
    setting = int(profile['density_setting'])
    probability = [0.2, 0.5, 0.7][setting]
    rng = random.Random(seed)
    graph = []
    for u in range(n):
        for v in range(u + 1, n):
            if rng.random() < probability:
                graph.append([u, v])
    return {'num_vertices': n, 'graph': graph, 'feasibility_witness': witness}


def build_model(data: dict) -> pyscipopt.Model:
    model = pyscipopt.Model('maximum_independent_set')
    x = [model.addVar(name=f'x_{v}', vtype='B', lb=0, ub=1)
         for v in range(data['num_vertices'])]
    for u, v in data['graph']:
        model.addCons(x[u] + x[v] <= 1, name=f'conflict_{u}_{v}')
    model.setObjective(pyscipopt.quicksum(x), sense='maximize')
    return model


def solution_from_model(data: dict, values: dict) -> dict:
    selected = [int(round(values[f'x_{v}'])) for v in range(data['num_vertices'])]
    return {'selected_vertices': selected}


def model_from_solution(data: dict, solution: dict) -> dict:
    selected = solution['selected_vertices']
    return {f'x_{v}': selected[v] for v in range(data['num_vertices'])}
