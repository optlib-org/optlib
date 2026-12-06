import math
import random

from pyscipopt import Model, quicksum
from pyscipopt.recipes.nonlinear import set_nonlinear_objective


parameter_schema = [
    {'name': 'n', 'type': 'integer', 'default': 1024, 'minimum': 1, 'maximum': 10000, 'role': 'size', 'description': 'Number of items sharing the resource balance.'},
    {'name': 'fill_fraction', 'type': 'number', 'default': 0.5, 'minimum': 0.05, 'maximum': 0.95, 'role': 'difficulty', 'description': 'Required fraction of total weighted capacity.'},
]

DATA_FIELDS = {
    'n': 'Number of items, counted from 1 through n.',
    'weights': 'weights[i-1] is the resource units per quantity unit of item i.',
    'linear_costs': 'linear_costs[i-1] is the linear cost per quantity unit of item i.',
    'curvatures': 'curvatures[i-1] is the magnitude of the negative second derivative of item i cost, in cost units per squared quantity unit.',
    'lower_bounds': 'lower_bounds[i-1] is the minimum quantity of item i, in quantity units.',
    'upper_bounds': 'upper_bounds[i-1] is the maximum quantity of item i, in quantity units.',
    'rhs': 'Required total weighted quantity across all items, in resource units.',
}

SOLUTION_FIELDS = {
    'quantities': 'quantities[i-1] is the continuous quantity chosen for item i, in quantity units.',
}


def _x_name(position):
    return f'x_{position + 1}'


def generate_data(seed: int, profile: dict) -> dict:
    n = int(profile['n'])
    fill = float(profile['fill_fraction'])
    rng = random.Random(seed)
    lower = [0.0] * n
    upper = [1.0] * n
    witness = {
        _x_name(j): lower[j] + fill * (upper[j] - lower[j])
        for j in range(n)
    }
    weights = [rng.uniform(1.0, 2.0) for j in range(n)]
    return {
        'n': n,
        'weights': weights,
        'linear_costs': [rng.uniform(0.95, 1.05) for j in range(n)],
        'curvatures': [rng.uniform(1.9, 2.1) for j in range(n)],
        'lower_bounds': lower,
        'upper_bounds': upper,
        'rhs': math.fsum(weights[j] * witness[_x_name(j)] for j in range(n)),
        'feasibility_witness': witness,
    }


def build_model(data: dict) -> Model:
    model = Model('concave_knapsack')
    positions = range(data['n'])
    x = [
        model.addVar(name=_x_name(j), vtype='C',
                     lb=data['lower_bounds'][j], ub=data['upper_bounds'][j])
        for j in positions
    ]
    model.addCons(quicksum(data['weights'][j] * x[j] for j in positions) == data['rhs'], name='balance')
    cost = quicksum(
        data['linear_costs'][j] * x[j] - 0.5 * data['curvatures'][j] * x[j] * x[j]
        for j in positions
    )
    set_nonlinear_objective(model, cost, 'minimize')
    return model


def solution_from_model(data: dict, values: dict) -> dict:
    return {'quantities': [float(values[_x_name(j)]) for j in range(data['n'])]}


def model_from_solution(data: dict, solution: dict) -> dict:
    return {_x_name(j): float(solution['quantities'][j]) for j in range(data['n'])}
