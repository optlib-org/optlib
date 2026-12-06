import random
from pyscipopt import Model, quicksum
from pyscipopt.recipes.nonlinear import set_nonlinear_objective


DATA_FIELDS = {
    'n': 'Number of decision coordinates, a dimensionless integer count.',
    'quadratic_coefficients': 'Symmetric indefinite matrix Q in objective units, with entry [i][j] indexed by coordinate row i and column j in x order.',
    'linear_coefficients': 'Vector c in objective units, with entry [i] the linear coefficient of coordinate x_i.'
}

SOLUTION_FIELDS = {
    'x': 'List of n dimensionless continuous decision values in [0, 1], with entry [i] giving coordinate x_i.'
}


def generate_data(seed: int, profile: dict) -> dict:
    rng = random.Random(seed)
    n = int(profile['n'])
    density = float(profile['density'])
    witness = {f'x_{i}': 0.0 for i in range(n)}
    c = [rng.randint(-50, 50) for i in range(n)]
    q = [[0] * n for i in range(n)]
    for i in range(n):
        for j in range(i + 1, n):
            if rng.random() < density:
                value = rng.randint(1, 50) * rng.choice([-1, 1])
                q[i][j] = q[j][i] = value

    for i in range(n):
        q[i][i] = rng.randint(1, 50) * rng.choice([-1, 1])
    positive_count = sum(q[i][i] > 0 for i in range(n))
    if positive_count in (0, n):
        i = rng.randrange(n)
        q[i][i] = -q[i][i]

    return {
        'n': n,
        'quadratic_coefficients': q,
        'linear_coefficients': c,
        'feasibility_witness': witness
    }


def build_model(data: dict) -> Model:
    n = data['n']
    q = data['quadratic_coefficients']
    c = data['linear_coefficients']
    model = Model('BoxQP')
    x = [model.addVar(name=f'x_{i}', vtype='C', lb=0.0, ub=1.0) for i in range(n)]
    coordinate_terms = quicksum(c[i] * x[i] + 0.5 * q[i][i] * x[i] * x[i] for i in range(n))
    interactions = quicksum(
        q[i][j] * x[i] * x[j]
        for i in range(n) for j in range(i + 1, n) if q[i][j] != 0
    )
    set_nonlinear_objective(model, coordinate_terms + interactions, 'maximize')
    return model


def solution_from_model(data: dict, values: dict) -> dict:
    return {'x': [float(values[f'x_{i}']) for i in range(data['n'])]}


def model_from_solution(data: dict, solution: dict) -> dict:
    return {f'x_{i}': float(solution['x'][i]) for i in range(data['n'])}
