import pyscipopt


parameter_schema = [
    {'name': 'placement_budget', 'type': 'integer', 'default': 6200,
     'minimum': 4, 'maximum': 51038, 'role': 'size',
     'description': 'Maximum number of legal placements on the complete board. The largest board satisfying this budget is used.'}
]

DATA_FIELDS = {
    'n': 'Side length of the outer square in unit-cell widths.',
    'grid_cells': 'All [row, column] unit cells in row-major order, with one-based coordinates measured from the upper left.',
    'candidate_placements': 'All legal [row, column, side] triples in lexicographic order. Row and column identify the one-based upper-left cell, and side is the square width in unit cells.'
}

SOLUTION_FIELDS = {
    'use_square': 'Binary list in candidate_placements order. Entry k equals 1 exactly when the tiling uses placement k.'
}


def _placement_count(n):
    return n * (n + 1) * (2 * n + 1) // 6 - 1


def _name(i, j, h):
    return f'x_{i}_{j}_{h}'


def generate_data(seed: int, profile: dict) -> dict:
    budget = int(profile['placement_budget'])
    n = 2
    while _placement_count(n + 1) <= budget:
        n += 1

    cells = [[i, j] for i in range(1, n + 1) for j in range(1, n + 1)]
    placements = []
    witness = {}
    for i, j in cells:
        max_side = min(n - 1, n - i + 1, n - j + 1)
        for h in range(1, n):
            if h <= max_side:
                placements.append([i, j, h])
            witness[_name(i, j, h)] = int(h == 1)
    return {'n': n, 'grid_cells': cells, 'candidate_placements': placements,
            'feasibility_witness': witness}


def build_model(data: dict) -> pyscipopt.Model:
    model = pyscipopt.Model('square')
    n = data['n']
    sides = range(1, n)
    x = {}
    for i, j in data['grid_cells']:
        for h in sides:
            tile = model.addVar(name=_name(i, j, h), vtype='B', lb=0, ub=1)
            x[i, j, h] = tile
            if i + h - 1 > n or j + h - 1 > n:
                model.addCons(tile == 0, name=f'boundary_{i}_{j}_{h}')

    for r, c in data['grid_cells']:
        terms = [x[i, j, h] for h in sides
                 for i in range(max(1, r - h + 1), r + 1)
                 for j in range(max(1, c - h + 1), c + 1)]
        model.addCons(pyscipopt.quicksum(terms) == 1, name=f'cover_{r}_{c}')
    model.setObjective(pyscipopt.quicksum(x.values()), 'minimize')
    return model


def solution_from_model(data: dict, values: dict) -> dict:
    return {'use_square': [int(values[_name(i, j, h)] > 0.5)
                           for i, j, h in data['candidate_placements']]}


def model_from_solution(data: dict, solution: dict) -> dict:
    values = {_name(i, j, h): 0 for i, j in data['grid_cells']
              for h in range(1, data['n'])}
    for k, (i, j, h) in enumerate(data['candidate_placements']):
        values[_name(i, j, h)] = solution['use_square'][k]
    return values
