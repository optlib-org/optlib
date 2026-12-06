import random
from pyscipopt import Model, quicksum
from pyscipopt.recipes.nonlinear import set_nonlinear_objective


parameter_schema = [
    {'name': 'n', 'type': 'integer', 'default': 20, 'minimum': 2, 'maximum': 600, 'role': 'size', 'description': 'Number of input entries.'},
    {'name': 'b', 'type': 'integer', 'default': 16, 'minimum': 1, 'maximum': 16, 'role': 'difficulty', 'description': 'Exponent of the inclusive upper sampling endpoint.'},
]

DATA_FIELDS = {
    'n': 'Dimensionless integer count of input entries.',
    'b': 'Dimensionless integer precision parameter with inclusive sampling endpoint 2**b and hardness ratio b/n.',
    'numbers': 'numbers[i] is the dimensionless positive integer at zero-based position i in draw order. Equal values at distinct positions are separate entries.',
}

SOLUTION_FIELDS = {
    'in_first_set': 'Binary vector in input order with 1 assigning the entry to the first set and 0 assigning it to the second set.',
}


def generate_data(seed: int, profile: dict) -> dict:
    n = int(profile['n'])
    b = int(profile['b'])
    rng = random.Random(seed)
    upper = 2**b
    numbers = [rng.randint(1, upper) for _ in range(n)]
    witness = {f'x_{i}': i % 2 for i in range(1, n + 1)}
    return {'n': n, 'b': b, 'numbers': numbers, 'feasibility_witness': witness}


def build_model(data: dict) -> Model:
    model = Model('partition')
    total = sum(data['numbers'])
    difference = model.addVar(name='difference', vtype='C', lb=-total, ub=total)
    contributions = []
    products = []
    for i, a in enumerate(data['numbers'], 1):
        x = model.addVar(name=f'x_{i}', vtype='B', lb=0, ub=1)
        first = model.addVar(name=f'first_{i}', vtype='C', lb=0, ub=a)
        second = model.addVar(name=f'second_{i}', vtype='C', lb=0, ub=a)
        model.addCons(first == a * x, name=f'assign_{i}')
        model.addCons(first + second == a, name=f'split_{i}')
        contributions.append(first - second)
        products.append(first * second)
    model.addCons(difference == quicksum(contributions), name='balance')

    # Adding 4*a_i**2*x_i*(1-x_i) cancels each diagonal square in the expansion.
    objective = difference * difference + 4 * quicksum(products)
    set_nonlinear_objective(model, objective, 'minimize')
    return model


def solution_from_model(data: dict, values: dict) -> dict:
    bits = [int(round(values[f'x_{i}'])) for i in range(1, data['n'] + 1)]
    return {'in_first_set': bits}


def model_from_solution(data: dict, solution: dict) -> dict:
    values = {}
    difference = 0
    for i, (a, bit) in enumerate(zip(data['numbers'], solution['in_first_set']), 1):
        first = a * bit
        second = a - first
        values[f'x_{i}'] = bit
        values[f'first_{i}'] = first
        values[f'second_{i}'] = second
        difference += first - second
    values['difference'] = difference
    return values
