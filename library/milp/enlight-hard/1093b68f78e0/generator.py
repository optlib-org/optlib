import pyscipopt


parameter_schema = {
    'board_size': {'type': 'integer', 'minimum': 1, 'maximum': 48, 'default': 36}
}

DATA_FIELDS = {
    'board_size': 'Number of bulbs per side of the square board.',
    'initial_states': 'initial_states[i][j] is the initial bit of the bulb at zero-based row i from the top and column j from the left, with 1 for on and 0 for off.'
}

SOLUTION_FIELDS = {
    'pressed': 'pressed[i][j] is the number of presses at zero-based row i from the top and column j from the left, either 0 or 1.'
}


def _neighbors(n, i, j):
    for r, c in ((i, j), (i - 1, j), (i + 1, j), (i, j - 1), (i, j + 1)):
        if 0 <= r < n and 0 <= c < n:
            yield r, c


def _chase(states, first_row, unit):
    # XOR works on both single bits and masks representing affine functions.
    n = len(states)
    above = [0] * n
    rows = [first_row]
    for state in states:
        current = rows[-1]
        padded = [0] + current + [0]
        below = [(unit * state[j]) ^ above[j] ^ current[j] ^ padded[j] ^ padded[j + 2]
                 for j in range(n)]
        rows.append(below)
        above = current
    # The extra row is the bottom residual. Every entry must be zero.
    return rows


def _first_presses(states):
    n = len(states)
    constant = 1 << n
    equations = _chase(states, [1 << j for j in range(n)], constant)[-1]
    pivots = []
    for j in range(n):
        bit = 1 << j
        rank = len(pivots)
        pivot = next((r for r in range(rank, n) if equations[r] & bit), None)
        if pivot is None:
            continue
        equations[rank], equations[pivot] = equations[pivot], equations[rank]
        for r in range(n):
            if r != rank and equations[r] & bit:
                equations[r] ^= equations[rank]
        pivots.append(j)
    if constant in equations:
        return None
    first = [0] * n
    for r, j in enumerate(pivots):
        first[j] = equations[r] >> n
    return first


def generate_data(seed: int, profile: dict) -> dict:
    n = int(profile['board_size'])
    states = [[0] * n for i in range(n)]
    states[0][0] = 1
    data = {'board_size': n, 'initial_states': states}
    first = _first_presses(states)
    if first is not None:
        pressed = _chase(states, first, 1)[:-1]
        data['feasibility_witness'] = model_from_solution(data, {'pressed': pressed})
    return data


def build_model(data: dict) -> pyscipopt.Model:
    n = data['board_size']
    states = data['initial_states']
    model = pyscipopt.Model('EnLight')
    x = [[model.addVar(name=f'x_{i}_{j}', vtype='B', lb=0, ub=1)
          for j in range(n)] for i in range(n)]
    for i in range(n):
        for j in range(n):
            k = model.addVar(name=f'k_{i}_{j}', vtype='I', lb=0, ub=3)
            terms = [x[r][c] for r, c in _neighbors(n, i, j)]
            model.addCons(pyscipopt.quicksum(terms) - 2 * k == -states[i][j],
                          name=f'parity_{i}_{j}')
    model.setObjective(pyscipopt.quicksum(v for row in x for v in row), 'minimize')
    return model


def solution_from_model(data, values) -> dict:
    n = data['board_size']
    return {'pressed': [[int(round(values[f'x_{i}_{j}'])) for j in range(n)]
                        for i in range(n)]}


def model_from_solution(data, solution) -> dict:
    n = data['board_size']
    pressed = solution['pressed']
    values = {}
    for i in range(n):
        for j in range(n):
            toggles = sum(pressed[r][c] for r, c in _neighbors(n, i, j))
            values[f'x_{i}_{j}'] = pressed[i][j]
            values[f'k_{i}_{j}'] = (data['initial_states'][i][j] + toggles) // 2
    return values
