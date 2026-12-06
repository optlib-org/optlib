import random
import pyscipopt


parameter_schema = [
    {'name': 'num_vertices', 'type': 'integer', 'default': 60, 'minimum': 1, 'maximum': 500, 'role': 'size', 'description': 'Number of vertices in the unit square.'},
    {'name': 'radius', 'type': 'number', 'default': 0.5, 'minimum': 0.1, 'maximum': 0.5, 'role': 'difficulty', 'description': 'Inclusive Euclidean distance threshold in unit-square side lengths.'}
]

DATA_FIELDS = {
    'num_vertices': 'Number of vertices, including isolated vertices, with identifiers from 0 through num_vertices minus 1.',
    'edges': 'Undirected edges in lexicographic order, each given once as [u, v] with vertex identifiers u < v.',
    'coordinates': 'coordinates[v] gives the horizontal and vertical coordinates of vertex v in unit-square side lengths.',
    'radius': 'Inclusive Euclidean distance threshold for an edge, in unit-square side lengths.'
}

SOLUTION_FIELDS = {
    'vertex_color': 'vertex_color[v] is the integer label from 1 through num_vertices assigned to vertex v. Equal labels identify one color class.'
}


def model_from_solution(data, solution) -> dict:
    n = data['num_vertices']
    labels = solution['vertex_color']
    present = set(labels)
    values = {f'used_{c}': int(c in present) for c in range(1, n + 1)}
    for v in range(n):
        for c in range(1, n + 1):
            values[f'x_{v}_{c}'] = int(labels[v] == c)
    return values


def solution_from_model(data, values) -> dict:
    n = data['num_vertices']
    colors = range(1, n + 1)
    return {'vertex_color': [next(c for c in colors if values[f'x_{v}_{c}'] > 0.5) for v in range(n)]}


def generate_data(seed: int, profile: dict) -> dict:
    n = int(profile['num_vertices'])
    radius = float(profile['radius'])
    witness_solution = {'vertex_color': list(range(1, n + 1))}
    rng = random.Random(seed)
    scale = 1 << 52
    coordinates = [[(rng.getrandbits(52) + 0.5) / scale for axis in range(2)] for v in range(n)]

    # Midpoints have a common offset, so grid-index differences give exact distances in grid steps.
    grid = [[int(x * scale), int(y * scale)] for x, y in coordinates]
    numerator, denominator = radius.as_integer_ratio()
    squared_limit = (numerator * scale) ** 2 // denominator ** 2
    edges = []
    for u, (xu, yu) in enumerate(grid):
        for v in range(u + 1, n):
            xv, yv = grid[v]
            if (xu - xv) ** 2 + (yu - yv) ** 2 <= squared_limit:
                edges.append([u, v])
    data = {'num_vertices': n, 'edges': edges, 'coordinates': coordinates, 'radius': radius}
    data['feasibility_witness'] = model_from_solution(data, witness_solution)
    return data


def _cover_cliques(n, edges):
    neighbors = [set() for v in range(n)]
    uncovered = [set() for v in range(n)]
    for u, v in edges:
        neighbors[u].add(v)
        neighbors[v].add(u)
        uncovered[u].add(v)

    for u, v in edges:
        if v not in uncovered[u]:
            continue
        clique = [u, v]
        candidates = neighbors[u] & neighbors[v]
        for w in sorted(candidates):
            if w in candidates:
                clique.append(w)
                candidates.intersection_update(neighbors[w])
        for w in clique:
            uncovered[w].difference_update(clique)
        yield clique
    for v in range(n):
        if not neighbors[v]:
            yield [v]


def build_model(data: dict) -> pyscipopt.Model:
    n = data['num_vertices']
    colors = range(1, n + 1)
    model = pyscipopt.Model('Coloring')
    x = [[model.addVar(name=f'x_{v}_{c}', vtype='B', lb=0, ub=1) for c in colors] for v in range(n)]
    used = [model.addVar(name=f'used_{c}', vtype='B', lb=0, ub=1) for c in colors]

    for v in range(n):
        model.addCons(pyscipopt.quicksum(x[v]) == 1, name=f'assign_{v}')
    for q, clique in enumerate(_cover_cliques(n, data['edges'])):
        for c in colors:
            model.addCons(pyscipopt.quicksum(x[v][c - 1] for v in clique) <= used[c - 1], name=f'conflict_{q}_{c}')
    for c in colors:
        model.addCons(used[c - 1] <= pyscipopt.quicksum(x[v][c - 1] for v in range(n)), name=f'occupancy_{c}')
    model.setObjective(pyscipopt.quicksum(used), 'minimize')
    return model
