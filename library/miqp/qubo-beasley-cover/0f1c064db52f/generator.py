import random
from bisect import bisect_right
from pyscipopt import Model, quicksum
from pyscipopt.recipes.nonlinear import set_nonlinear_objective


parameter_schema = [
    {'name': 'num_variables', 'type': 'integer', 'default': 250, 'minimum': 20, 'maximum': 2000, 'role': 'size', 'description': 'Number of selectable indices.'}
]

DATA_FIELDS = {
    'num_variables': 'Count n of selectable indices, labeled 1 through n.',
    'quadratic_coefficients': 'Unique [i, j, value] triples sorted by (i, j), with 1 <= i <= j <= n. Each value is a nonzero even integer in [-200, 200] giving Q[i,j] and Q[j,i] in objective units per ordered pair. Omitted entries are zero.'
}

SOLUTION_FIELDS = {
    'selected': 'Length-n binary list in increasing index order. At position i-1, the entry is 1 exactly when index i is selected.'
}


def generate_data(seed: int, profile: dict) -> dict:
    n = int(profile['num_variables'])
    witness = {f'x_{i}': int(i == 1) for i in range(1, n + 1)}
    rng = random.Random(seed)
    pair_count = n * (n - 1) // 2
    diagonal_count = (20 * n + 125) // 250
    upper_count = (3114 * pair_count + 31125 // 2) // 31125
    diagonals = rng.sample(range(1, n + 1), diagonal_count)
    ranks = rng.sample(range(pair_count), upper_count)

    # starts[i-1] is the first zero-based rank in strict-upper row i.
    starts = [0]
    for i in range(1, n):
        starts.append(starts[-1] + n - i)

    triples = []
    for i in diagonals:
        value = 2 * rng.randint(-100, 100)
        if value != 0:
            triples.append([i, i, value])
    for rank in ranks:
        i = bisect_right(starts, rank)
        j = i + 1 + (rank - starts[i - 1])
        value = 2 * rng.randint(-100, 100)
        if value != 0:
            triples.append([i, j, value])
    triples.sort()
    return {'num_variables': n, 'quadratic_coefficients': triples, 'feasibility_witness': witness}


def build_model(data: dict) -> Model:
    model = Model('BeasleyBQP')
    x = [model.addVar(name=f'x_{i}', vtype='B', lb=0, ub=1)
         for i in range(1, data['num_variables'] + 1)]
    model.addCons(quicksum(x) >= 1, name='nonempty')
    objective = quicksum(
        (value if i == j else 2 * value) * x[i - 1] * x[j - 1]
        for i, j, value in data['quadratic_coefficients']
    )
    set_nonlinear_objective(model, objective, 'maximize')
    return model


def solution_from_model(data, values) -> dict:
    return {'selected': [int(round(values[f'x_{i}'])) for i in range(1, data['num_variables'] + 1)]}


def model_from_solution(data, solution) -> dict:
    return {f'x_{i}': solution['selected'][i - 1] for i in range(1, data['num_variables'] + 1)}
