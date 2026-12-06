from pyscipopt import Model, quicksum
from pyscipopt.recipes.nonlinear import set_nonlinear_objective


parameter_schema = [
    {'name': 'Q', 'type': 'integer', 'default': 100, 'minimum': 2, 'maximum': 800, 'role': 'size', 'description': 'Half the number of grid nodes per side, including endpoints.'}
]

DATA_FIELDS = {
    'grid_size': 'Number P of grid nodes per side, including both endpoints.',
    'force_constant': 'Uniform force coefficient c = 5 in normalized energy per unit area per unit height.',
    'grid_spacing': 'Distance h = 1/(P-1) between adjacent axial nodes in side-length units.',
    'grid_nodes': 'grid_nodes[i-1][j-1] gives the coordinates [(i-1)h, (j-1)h] of one-based node (i,j) in side-length units.',
    'height_bounds': 'height_bounds[i-1][j-1] gives the lower and upper heights at one-based node (i,j) in side-length units. The pair [-1e21, 1e21] denotes a free height.',
    'linear_coefficient': 'Common coefficient -c h squared of each interior height in normalized energy per unit height.'
}

SOLUTION_FIELDS = {
    'interior_heights': 'interior_heights[i-2][j-2] gives the height in side-length units at one-based node (i,j), for 2 <= i,j <= P-1.'
}


def _name(i, j):
    return f'v_{i}_{j}'


def generate_data(seed: int, profile: dict) -> dict:
    q = int(profile['Q'])
    p = 2 * q
    h = 1.0 / (p - 1)
    c = 5.0
    axis = [k * h for k in range(p)]
    nodes = [[[x, y] for y in axis] for x in axis]
    bounds = []
    witness = {}
    for i in range(1, p + 1):
        row = []
        for j in range(1, p + 1):
            if i == 1 or i == p or j == 1 or j == p:
                row.append([0.0, 0.0])
            else:
                limit = 1e21 if i <= q else h * min(i - 1, p - i, j - 1, p - j)
                row.append([-limit, limit])
                witness[_name(i, j)] = 0.0
        bounds.append(row)
    return {'grid_size': p, 'force_constant': c, 'grid_spacing': h,
            'grid_nodes': nodes, 'height_bounds': bounds,
            'linear_coefficient': -c * (h * h), 'feasibility_witness': witness}


def _energy_terms(heights, linear):
    last = len(heights) - 1
    for i, row in enumerate(heights):
        for j, v in enumerate(row):
            # Each interior neighbor contributes half a square at v, each fixed boundary neighbor a quarter.
            boundary_neighbors = int(i == 0) + int(i == last) + int(j == 0) + int(j == last)
            yield (2.0 - 0.25 * boundary_neighbors) * v * v
            yield linear * v
            # Each undirected interior edge contributes one mixed product with coefficient -1.
            if j < last:
                yield -1.0 * v * row[j + 1]
            if i < last:
                yield -1.0 * v * heights[i + 1][j]


def build_model(data: dict) -> Model:
    model = Model('NOBNDTOR')
    interior = range(2, data['grid_size'])
    heights = []
    for i in interior:
        row = []
        for j in interior:
            lower, upper = data['height_bounds'][i - 1][j - 1]
            if lower == -1e21 and upper == 1e21:
                lower, upper = None, None
            row.append(model.addVar(name=_name(i, j), vtype='C', lb=lower, ub=upper))
        heights.append(row)
    energy = quicksum(_energy_terms(heights, data['linear_coefficient']))
    set_nonlinear_objective(model, energy, 'minimize')
    return model


def solution_from_model(data: dict, values: dict) -> dict:
    interior = range(2, data['grid_size'])
    return {'interior_heights': [[float(values[_name(i, j)]) for j in interior] for i in interior]}


def model_from_solution(data: dict, solution: dict) -> dict:
    interior = range(2, data['grid_size'])
    heights = solution['interior_heights']
    return {_name(i, j): float(heights[i - 2][j - 2]) for i in interior for j in interior}
