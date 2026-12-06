import math
from pyscipopt import Model, quicksum
from pyscipopt.recipes.nonlinear import set_nonlinear_objective


parameter_schema = [
    {'name': 'n', 'type': 'integer', 'default': 80000, 'minimum': 1, 'maximum': 80000, 'role': 'size', 'description': 'Number of consecutive difference windows.'},
    {'name': 'k', 'type': 'integer', 'default': 2, 'minimum': 1, 'maximum': 6, 'role': 'other', 'description': 'Order of the forward difference.'},
]

DATA_FIELDS = {
    'n': 'Number of consecutive difference windows, with start indices 1 through n.',
    'k': 'Positive integer difference order, with k+1 consecutive samples per window.',
    'ti': 'ti[i-1] is the dimensionless coordinate of sample i on the uniform grid from 0 to 1, for i from 1 through n+k.',
    'ci': 'ci[i-1] is the dimensionless observed LISWET1 response at sample i, in the same order as ti.',
}

SOLUTION_FIELDS = {
    'fitted_values': 'fitted_values[i-1] is the dimensionless real fitted response at sample i, in the same order as ci.',
}


def generate_data(seed: int, profile: dict) -> dict:
    n = int(profile['n'])
    k = int(profile['k'])
    m = n + k
    ti = [p / (m - 1) for p in range(m)]
    ci = [math.sqrt(t) + 0.1 * math.sin(i) for i, t in enumerate(ti, start=1)]
    return {
        'n': n,
        'k': k,
        'ti': ti,
        'ci': ci,
        'feasibility_witness': {f'x_{i}': 0.0 for i in range(1, m + 1)},
    }


def build_model(data: dict) -> Model:
    n = data['n']
    k = data['k']
    model = Model('LISWET1')
    x = [model.addVar(name=f'x_{i}', vtype='C', lb=None, ub=None)
         for i in range(1, n + k + 1)]
    coefficients = [(-1) ** (k - r) * math.comb(k, r) for r in range(k + 1)]
    for j in range(1, n + 1):
        difference = quicksum(a * x[j - 1 + r] for r, a in enumerate(coefficients))
        model.addCons(difference >= 0, name=f'convexity_{j}')
    objective = 0.5 * quicksum((fit - obs) ** 2 for fit, obs in zip(x, data['ci']))
    set_nonlinear_objective(model, objective, 'minimize')
    return model


def solution_from_model(data: dict, values: dict) -> dict:
    m = data['n'] + data['k']
    return {'fitted_values': [float(values[f'x_{i}']) for i in range(1, m + 1)]}


def model_from_solution(data: dict, solution: dict) -> dict:
    m = data['n'] + data['k']
    fits = solution['fitted_values']
    return {f'x_{i}': float(fits[i - 1]) for i in range(1, m + 1)}