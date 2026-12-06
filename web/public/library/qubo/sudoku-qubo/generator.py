import random
from math import isqrt
from pyscipopt import Model, quicksum
from pyscipopt.recipes.nonlinear import set_nonlinear_objective


parameter_schema = [
    {'name': 'cell_budget', 'type': 'integer', 'default': 81, 'minimum': 16, 'maximum': 648, 'role': 'size', 'description': 'Maximum number of cells. The block order is the integer fourth root rounded down. Each surplus budget unit shifts the clue sampling origin by one row-major position.'},
    {'name': 'clue_fraction', 'type': 'number', 'default': 0.25, 'minimum': 0.125, 'maximum': 0.31, 'role': 'difficulty', 'description': 'Fraction of cells retained as clues, with the count rounded down.'}
]

DATA_FIELDS = {
    'block_order': 'Number of cells along one side of a square block. Its square is the number of rows, columns and symbols.',
    'clues': 'Unordered list of distinct [row, column, symbol] triples giving the pre-filled cells. All three coordinates are unitless one-based integers.',
    'penalty_weight': 'Energy charged once per unordered conflicting pair of selected placements, equal to 3 in generated puzzles.'
}

SOLUTION_FIELDS = {
    'cell_number_selected': 'Full binary placement array in row, column, symbol order. Entry [i-1][j-1][k-1] equals 1 exactly when symbol k is selected in cell (i,j), including fixed placements.'
}


def _name(i, j, k):
    return f'z_{i}_{j}_{k}'


def _neighbors(n, i, j, k):
    """Yield the placements that conflict with this placement, each exactly once."""
    axis = range(1, n * n + 1)
    for symbol in axis:
        if symbol != k:
            yield i, j, symbol
    for column in axis:
        if column != j:
            yield i, column, k
    for row in axis:
        if row != i:
            yield row, j, k
    first_row = i - (i - 1) % n
    first_column = j - (j - 1) % n
    for row in range(first_row, first_row + n):
        for column in range(first_column, first_column + n):
            if row != i and column != j:
                yield row, column, k


def _free(data):
    n = data['block_order']
    fixed = set()
    for i, j, k in data['clues']:
        fixed.add((i, j, k))
        fixed.update(_neighbors(n, i, j, k))
    axis = range(1, n * n + 1)
    for i in axis:
        for j in axis:
            for k in axis:
                if (i, j, k) not in fixed:
                    yield i, j, k


def _permuted_axis(rng, n):
    groups = rng.sample(range(n), n)
    return [group * n + offset for group in groups for offset in rng.sample(range(n), n)]


def generate_data(seed: int, profile: dict) -> dict:
    """Sample clues from a synthetic solution obtained by permuting a cyclic Sudoku grid."""
    rng = random.Random(seed)
    budget = int(profile['cell_budget'])
    n = isqrt(isqrt(budget))
    side = n * n
    cells = side * side
    clue_count = int(float(profile['clue_fraction']) * cells)
    rows = _permuted_axis(rng, n)
    columns = _permuted_axis(rng, n)
    symbols = rng.sample(range(1, side + 1), side)
    grid = [[symbols[(n * (r % n) + r // n + c) % side] for c in columns] for r in rows]

    # Shifting the sampling origin preserves the uniform distribution over clue subsets.
    origin = budget - cells
    sampled = rng.sample(range(cells), clue_count)
    clues = []
    for cell in sorted((origin + index) % cells for index in sampled):
        r, c = divmod(cell, side)
        clues.append([r + 1, c + 1, grid[r][c]])
    data = {'block_order': n, 'clues': clues, 'penalty_weight': 3}
    data['feasibility_witness'] = {
        _name(i, j, k): int(grid[i - 1][j - 1] == k) for i, j, k in _free(data)
    }
    return data


def _conflict_pairs(n, z):
    """Yield each unordered conflict between free placements in lexicographic order."""
    for u in z:
        for v in sorted(_neighbors(n, *u)):
            if u < v and v in z:
                yield u, v


def build_model(data: dict) -> Model:
    model = Model('Sudoku')
    z = {u: model.addVar(name=_name(*u), vtype='B', lb=0, ub=1) for u in _free(data)}
    conflicts = quicksum(z[u] * z[v] for u, v in _conflict_pairs(data['block_order'], z))
    energy = data['penalty_weight'] * conflicts - quicksum(z.values()) - len(data['clues'])
    set_nonlinear_objective(model, energy, 'minimize')
    return model


def solution_from_model(data, values) -> dict:
    side = data['block_order'] ** 2
    selected = [[[0] * side for j in range(side)] for i in range(side)]
    for i, j, k in data['clues']:
        selected[i - 1][j - 1][k - 1] = 1
    for i, j, k in _free(data):
        selected[i - 1][j - 1][k - 1] = int(round(values[_name(i, j, k)]))
    return {'cell_number_selected': selected}


def model_from_solution(data, solution) -> dict:
    selected = solution['cell_number_selected']
    return {_name(i, j, k): selected[i - 1][j - 1][k - 1] for i, j, k in _free(data)}
