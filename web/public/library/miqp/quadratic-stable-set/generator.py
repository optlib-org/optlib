import random
from itertools import combinations

from pyscipopt import Model, quicksum
from pyscipopt.recipes.nonlinear import set_nonlinear_objective


DATA_FIELDS = {
    'vertices': 'Vertex identifiers in index order, numbered 0 through n-1.',
    'edges': 'Undirected edges [i, j] in lexicographic order, with i < j. Their endpoints cannot both be selected.',
    'linear_costs': 'Entry i is the signed cost in objective units of selecting vertex i.',
    'quadratic_costs': 'Signed costs in objective units for all pairs i < j in lexicographic order. Each is charged once when both vertices are selected.',
}

SOLUTION_FIELDS = {
    'selected_vertices': 'Binary vector in vertex order. Entry i is 1 if vertex i is selected and 0 otherwise.',
}


def generate_data(seed: int, profile: dict) -> dict:
    rng = random.Random(seed)
    n = int(profile['n'])
    density = int(profile['edge_density_percent'])
    negative_percent = int(profile['negative_cost_percent'])
    vertices = list(range(n))
    witness = {f'x_{i}': 0 for i in vertices}

    pair_count = n * (n - 1) // 2
    edge_count = density * pair_count // 100
    edge_positions = set(rng.sample(range(pair_count), edge_count))
    edges = [
        [i, j] for k, (i, j) in enumerate(combinations(vertices, 2))
        if k in edge_positions
    ]

    cost_count = n + pair_count
    costs = [rng.randint(1, 100) for _ in range(cost_count)]
    negative_count = (negative_percent * cost_count + 50) // 100
    for k in rng.sample(range(cost_count), negative_count):
        costs[k] = -costs[k]

    return {
        'vertices': vertices,
        'edges': edges,
        'linear_costs': costs[:n],
        'quadratic_costs': costs[n:],
        'feasibility_witness': witness,
    }


def build_model(data: dict) -> Model:
    model = Model('qssp')
    vertices = data['vertices']
    x = [model.addVar(name=f'x_{i}', vtype='B', lb=0, ub=1) for i in vertices]
    for i, j in data['edges']:
        model.addCons(x[i] + x[j] <= 1, name=f'conflict_{i}_{j}')

    linear = quicksum(data['linear_costs'][i] * x[i] for i in vertices)
    quadratic = quicksum(
        cost * x[i] * x[j]
        for cost, (i, j) in zip(data['quadratic_costs'], combinations(vertices, 2))
    )
    set_nonlinear_objective(model, linear + quadratic, 'minimize')
    return model


def solution_from_model(data: dict, values: dict) -> dict:
    return {'selected_vertices': [int(values[f'x_{i}'] > 0.5) for i in data['vertices']]}


def model_from_solution(data: dict, solution: dict) -> dict:
    selected = solution['selected_vertices']
    return {f'x_{i}': selected[i] for i in data['vertices']}
