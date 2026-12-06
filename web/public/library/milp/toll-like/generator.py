import math
import random
import pyscipopt


parameter_schema = [
    {'name': 'num_vertices', 'type': 'integer', 'default': 679, 'minimum': 32, 'maximum': 5432, 'role': 'size', 'description': 'Number of vertices in the synthetic signed graph.'}
]

DATA_FIELDS = {
    'num_vertices': 'Number of vertices, including isolated vertices, with identifiers from zero through num_vertices minus one.',
    'num_edges': 'Number of input edge occurrences, counting each parallel occurrence separately.',
    'edge_endpoints': 'edge_endpoints[e] contains the two vertex identifiers of undirected edge occurrence e in either endpoint order.',
    'edge_signs': 'edge_signs[e] is the unitless sign of edge occurrence e, +1 for equal colors and -1 for different colors when retained.',
    'graph_density': 'Unitless ratio of the synthetic simple graph edge count to the number of unordered distinct vertex pairs, or zero for a single vertex.'
}

SOLUTION_FIELDS = {
    'vertex_colors': 'Binary color of each vertex in vertex identifier order, with colors named 0 and 1.',
    'deleted_edges': 'Binary deletion decision for each edge in input order, with 1 for deletion and 0 for retention.'
}


def generate_data(seed: int, profile: dict) -> dict:
    rng = random.Random(seed)
    n = int(profile['num_vertices'])
    colors = [0] * n
    pair_count = n * (n - 1) // 2
    m = min(2204 * n // 679, pair_count // 25)

    module_count = (n + 23) // 24
    size, extra = divmod(n, module_count)
    starts = [i * size + min(i, extra) for i in range(module_count + 1)]
    modules = [range(starts[i], starts[i + 1]) for i in range(module_count)]
    regulators = {v for module in modules for v in module[:2]}

    # Store each unordered candidate once, under its smaller endpoint.
    neighbors = [set() for _ in range(n)]
    for i, module in enumerate(modules):
        for u in module:
            neighbors[u].update(range(u + 1, module.stop))
        successor = modules[(i + 1) % module_count]
        for u in module[:2]:
            for v in successor:
                if u != v:
                    neighbors[min(u, v)].add(max(u, v))

    ranked = []
    for u, row in enumerate(neighbors):
        for v in sorted(row):
            weight = 4 if u in regulators or v in regulators else 1
            priority = -math.log(1.0 - rng.random()) / weight
            ranked.append([priority, u, v])
    ranked.sort()
    endpoints = sorted([u, v] for _, u, v in ranked[:m])
    negative_count = (1155 * m + 1102) // 2204
    signs = [1] * m
    for e in rng.sample(range(m), negative_count):
        signs[e] = -1

    data = {
        'num_vertices': n,
        'num_edges': len(endpoints),
        'edge_endpoints': endpoints,
        'edge_signs': signs,
        'graph_density': len(endpoints) / pair_count if pair_count else 0.0
    }
    deleted = [int(sign == -1) for sign in data['edge_signs']]
    data['feasibility_witness'] = model_from_solution(data, {'vertex_colors': colors, 'deleted_edges': deleted})
    return data


def build_model(data: dict) -> pyscipopt.Model:
    model = pyscipopt.Model('balance')
    s = [model.addVar(name=f's_{v}', vtype='B', lb=0, ub=1) for v in range(data['num_vertices'])]
    c = [model.addVar(name=f'c_{e}', vtype='B', lb=0, ub=1) for e in range(data['num_edges'])]
    for e, (u, v) in enumerate(data['edge_endpoints']):
        if data['edge_signs'][e] == 1:
            model.addCons(s[u] - s[v] + c[e] >= 0, name=f'agree_{e}_0')
            model.addCons(s[v] - s[u] + c[e] >= 0, name=f'agree_{e}_1')
        else:
            model.addCons(s[u] + s[v] + c[e] >= 1, name=f'differ_{e}_0')
            model.addCons(s[u] + s[v] - c[e] <= 1, name=f'differ_{e}_1')
    model.setObjective(pyscipopt.quicksum(c), 'minimize')
    return model


def solution_from_model(data: dict, values: dict) -> dict:
    return {
        'vertex_colors': [round(values[f's_{v}']) for v in range(data['num_vertices'])],
        'deleted_edges': [round(values[f'c_{e}']) for e in range(data['num_edges'])]
    }


def model_from_solution(data: dict, solution: dict) -> dict:
    values = {f's_{v}': solution['vertex_colors'][v] for v in range(data['num_vertices'])}
    values.update({f'c_{e}': solution['deleted_edges'][e] for e in range(data['num_edges'])})
    return values
