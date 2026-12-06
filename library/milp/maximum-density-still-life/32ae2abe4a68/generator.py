from pyscipopt import Model, quicksum


parameter_schema = [
    {'name': 'n', 'type': 'integer', 'default': 8, 'minimum': 1, 'maximum': 64, 'role': 'size', 'description': 'Side length of the square in cells.'}
]

DATA_FIELDS = {
    'n': 'Side length of the square in cells. Interior rows and columns are indexed from 1 through n.'
}

SOLUTION_FIELDS = {
    'cell_alive': 'cell_alive[i][j] is the binary state at row i and column j, each indexed from 0 through n+1 including the dead ring. A value of 1 means alive.'
}


def _neighbours(width, i, j):
    for r in range(max(0, i - 1), min(width, i + 2)):
        for c in range(max(0, j - 1), min(width, j + 2)):
            if r != i or c != j:
                yield r, c


def generate_data(seed: int, profile: dict) -> dict:
    n = int(profile['n'])
    board = range(n + 2)
    witness = {}
    for i in board:
        for j in board:
            witness[f'x_{i}_{j}'] = 0
            witness[f'h_{i}_{j}'] = 0
    return {'n': n, 'feasibility_witness': witness}


def build_model(data: dict) -> Model:
    n = data['n']
    width = n + 2
    board = range(width)
    model = Model('still_life')
    x = [[model.addVar(name=f'x_{i}_{j}', vtype='B', lb=0,
                       ub=int(1 <= i <= n and 1 <= j <= n))
          for j in board] for i in board]
    h = [[model.addVar(name=f'h_{i}_{j}', vtype='B', lb=0, ub=1)
          for j in board] for i in board]
    for i in board:
        for j in board:
            count = quicksum(x[r][c] for r, c in _neighbours(width, i, j))
            alive = x[i][j]
            high = h[i][j]
            model.addCons(alive + high <= 1, name=f'exclusion_{i}_{j}')
            model.addCons(count >= 2 * alive + 4 * high, name=f'minimum_{i}_{j}')
            model.addCons(count <= 2 + alive + 6 * high, name=f'maximum_{i}_{j}')
    interior = range(1, n + 1)
    model.setObjective(quicksum(x[i][j] for i in interior for j in interior), 'maximize')
    return model


def solution_from_model(data, values) -> dict:
    board = range(data['n'] + 2)
    return {'cell_alive': [[int(round(values[f'x_{i}_{j}'])) for j in board] for i in board]}


def model_from_solution(data, solution) -> dict:
    width = data['n'] + 2
    cells = solution['cell_alive']
    values = {}
    for i in range(width):
        for j in range(width):
            count = sum(cells[r][c] for r, c in _neighbours(width, i, j))
            values[f'x_{i}_{j}'] = int(cells[i][j])
            values[f'h_{i}_{j}'] = int(count >= 4)
    return values
