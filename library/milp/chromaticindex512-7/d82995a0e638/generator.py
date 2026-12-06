import random
import pyscipopt


parameter_schema = [
    {'name': 'num_blocks', 'type': 'integer', 'default': 128, 'minimum': 1, 'maximum': 1024, 'role': 'size', 'description': 'Number of Petersen-like blocks in the chain.'}
]

DATA_FIELDS = {
    'num_blocks': 'Number k of blocks in chain order, starting with P1 and followed by k-1 copies of P2.',
    'vertices': 'vertices[v] is vertex identifier v, in increasing order from 0 through 12k-1.',
    'edges': 'edges[e] is the increasing pair of endpoint identifiers of undirected edge e, in lexicographic order across all 18k-1 edges.',
    'colors': 'colors[j] is the color identifier at palette position j, in the order 1, 2, 3, 4.',
    'row_order': 'row_order[p] is the canonical row ID at zero-based insertion position p. Assignment row e has ID e. The incident row for vertex v and color i has ID len(edges)+4*v+i-1.'
}

SOLUTION_FIELDS = {
    'edge_color': 'edge_color[e][i-1] is 1 if edge e receives color identifier i and 0 otherwise.',
    'color_used': 'color_used[i-1] is 1 if color identifier i is enabled and counted in the objective and 0 otherwise.'
}


def _colored_cycle(base, cycle):
    records = []
    for j, local in enumerate(cycle):
        u = base + local
        v = base + cycle[(j + 1) % len(cycle)]
        color = 3 if j == len(cycle) - 1 else 1 + j % 2
        records.append([min(u, v), max(u, v), color])
    return records


def generate_data(seed: int, profile: dict) -> dict:
    k = int(profile['num_blocks'])
    vertices = list(range(12 * k))
    colors = [1, 2, 3, 4]
    records = []
    for b in range(k):
        base = 12 * b
        outer = [0, 10, 1, 11, 2, 3, 4] if b == 0 else [0, 10, 1, 2, 11, 3, 4]
        records.extend(_colored_cycle(base, outer))
        records.extend(_colored_cycle(base, [5, 7, 9, 6, 8]))
        for j in range(5):
            records.append([base + j, base + 5 + j, 4])
        if b > 0:
            records.append([base - 1, base + 10, 4])
    records.sort()
    edges = [[u, v] for u, v, color in records]
    row_order = list(range(len(edges) + len(colors) * len(vertices)))
    random.Random(seed).shuffle(row_order)
    data = {'num_blocks': k, 'vertices': vertices, 'edges': edges, 'colors': colors, 'row_order': row_order}
    coloring = {
        'edge_color': [[int(i == color) for i in colors] for u, v, color in records],
        'color_used': [1 for i in colors]
    }
    data['feasibility_witness'] = model_from_solution(data, coloring)
    return data


def build_model(data: dict) -> pyscipopt.Model:
    model = pyscipopt.Model('petersenchain')
    edges = data['edges']
    colors = data['colors']
    incidence = [[] for v in data['vertices']]
    x = []
    for e, (u, v) in enumerate(edges):
        incidence[u].append(e)
        incidence[v].append(e)
        x.append([model.addVar(name=f'x_{e}_{i}', vtype='B', lb=0, ub=1) for i in colors])
    c = [model.addVar(name=f'c_{i}', vtype='B', lb=0, ub=1) for i in colors]
    for position, row in enumerate(data['row_order']):
        if row < len(edges):
            # Row orientation is an encoding convention. Both signs enforce exactly one color.
            sign = 1 if position % 2 == 0 else -1
            model.addCons(sign * pyscipopt.quicksum(x[row]) == sign, name=f'assign_{row}')
        else:
            v, j = divmod(row - len(edges), len(colors))
            terms = [x[e][j] for e in incidence[v]]
            if terms:
                model.addCons(pyscipopt.quicksum(terms) <= c[j], name=f'incident_{v}_{colors[j]}')
    model.setObjective(pyscipopt.quicksum(c), 'minimize')
    return model


def solution_from_model(data, values) -> dict:
    colors = data['colors']
    return {
        'edge_color': [[round(values[f'x_{e}_{i}']) for i in colors] for e in range(len(data['edges']))],
        'color_used': [round(values[f'c_{i}']) for i in colors]
    }


def model_from_solution(data, solution) -> dict:
    colors = data['colors']
    values = {f'c_{i}': solution['color_used'][j] for j, i in enumerate(colors)}
    for e in range(len(data['edges'])):
        for j, i in enumerate(colors):
            values[f'x_{e}_{i}'] = solution['edge_color'][e][j]
    return values
