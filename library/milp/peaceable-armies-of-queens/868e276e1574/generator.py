from pyscipopt import Model, quicksum


DATA_FIELDS = {
    'n': 'Board side length in squares. Row and column coordinates each run from 1 through n.'
}

SOLUTION_FIELDS = {
    'black_queen': 'Binary board indexed by row then column. Entry [i-1][j-1] is 1 exactly when square (i,j) holds a black queen.',
    'white_queen': 'Binary board indexed by row then column. Entry [i-1][j-1] is 1 exactly when square (i,j) holds a white queen.',
    'army_size': 'Nonnegative integer number of queens in each army.'
}


def generate_data(seed: int, profile: dict) -> dict:
    n = int(profile['n'])
    witness = {'tot': 0}
    for i in range(1, n + 1):
        for j in range(1, n + 1):
            witness[f'b_{i}_{j}'] = 0
            witness[f'w_{i}_{j}'] = 0
    return {'n': n, 'feasibility_witness': witness}


def build_model(data: dict) -> Model:
    n = data['n']
    axis = range(1, n + 1)
    model = Model('queens')
    b = {}
    w = {}
    for i in axis:
        for j in axis:
            b[i, j] = model.addVar(name=f'b_{i}_{j}', vtype='B', lb=0, ub=1)
            w[i, j] = model.addVar(name=f'w_{i}_{j}', vtype='B', lb=0, ub=1)
    tot = model.addVar(name='tot', vtype='I', lb=0, ub=n * n // 2)

    directions = [(-1, -1), (-1, 0), (-1, 1), (0, -1), (0, 1), (1, -1), (1, 0), (1, 1)]
    for i in axis:
        for j in axis:
            model.addCons(b[i, j] + w[i, j] <= 1, name=f'peace_{i}_{j}_{i}_{j}')
            for di, dj in directions:
                k, l = i + di, j + dj
                while 1 <= k <= n and 1 <= l <= n:
                    model.addCons(b[i, j] + w[k, l] <= 1, name=f'peace_{i}_{j}_{k}_{l}')
                    k, l = k + di, l + dj

    model.addCons(quicksum(b.values()) == tot, name='blackcount')
    model.addCons(quicksum(w.values()) == tot, name='whitecount')
    model.setObjective(tot, sense='maximize')
    return model


def solution_from_model(data: dict, values: dict) -> dict:
    axis = range(1, data['n'] + 1)
    return {
        'black_queen': [[round(values[f'b_{i}_{j}']) for j in axis] for i in axis],
        'white_queen': [[round(values[f'w_{i}_{j}']) for j in axis] for i in axis],
        'army_size': round(values['tot'])
    }


def model_from_solution(data: dict, solution: dict) -> dict:
    axis = range(1, data['n'] + 1)
    values = {'tot': solution['army_size']}
    for i in axis:
        for j in axis:
            values[f'b_{i}_{j}'] = solution['black_queen'][i - 1][j - 1]
            values[f'w_{i}_{j}'] = solution['white_queen'][i - 1][j - 1]
    return values
