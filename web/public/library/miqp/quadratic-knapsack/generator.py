import math
import random

from pyscipopt import Model, quicksum
from pyscipopt.recipes.nonlinear import set_nonlinear_objective


parameter_schema = [
    {'name': 'num_items', 'type': 'integer', 'default': 80, 'minimum': 8, 'maximum': 640, 'role': 'size', 'description': 'Number of distinct items.'},
    {'name': 'density_class', 'type': 'integer', 'default': 3, 'minimum': 0, 'maximum': 4, 'role': 'data', 'description': 'Classes 0 through 4 target 25, 50, 75, 90 and 100 percent profitable pairs, respectively.'},
    {'name': 'capacity_fraction', 'type': 'number', 'default': 0.7476, 'minimum': 0.25, 'maximum': 0.9, 'role': 'difficulty', 'description': 'Fraction of total weight available as capacity, rounded down with a 50-unit minimum.'}
]

DATA_FIELDS = {
    'num_items': 'Number of distinct items, with identifiers 1 through n.',
    'weights': 'weights[i-1] is the integer weight of item i in knapsack weight units.',
    'capacity': 'Maximum total weight of selected items in knapsack weight units.',
    'linear_profits': 'linear_profits[i-1] is the individual profit of item i in profit units, with zero denoting an absent term.',
    'pair_profits': 'For 1 <= i < j <= n, pair_profits[i-1][j-i-1] is the full additional profit in profit units for selecting both items, with zero denoting an absent interaction.',
    'pair_density': 'Target fraction of all unordered item pairs with positive additional profit, on a scale from zero to one.'
}

SOLUTION_FIELDS = {
    'selected': 'Length-n binary vector in ascending item order, with selected[i-1] equal to 1 exactly when item i is in the knapsack.'
}


def generate_data(seed: int, profile: dict) -> dict:
    rng = random.Random(seed)
    n = int(profile['num_items'])
    density_class = int(profile['density_class'])
    fraction = float(profile['capacity_fraction'])
    percent = [25, 50, 75, 90, 100][density_class]
    witness = {f'x_{i}': 0 for i in range(1, n + 1)}

    light, heavy = rng.sample(range(n), 2)
    weights = [0] * n
    weights[light] = 2
    weights[heavy] = 50
    for i in range(n):
        if weights[i] == 0:
            weights[i] = rng.randint(2, 50)
    linear_profits = [rng.randint(1, 100) for i in range(n)]

    pair_count = n * (n - 1) // 2
    positive_count = (pair_count * percent + 50) // 100
    positive_positions = set(rng.sample(range(pair_count), positive_count))
    pair_profits = []
    row_start = 0
    for i in range(n - 1):
        row_end = row_start + n - i - 1
        row = [rng.randint(1, 100) if k in positive_positions else 0
               for k in range(row_start, row_end)]
        pair_profits.append(row)
        row_start = row_end

    return {
        'num_items': n,
        'weights': weights,
        'capacity': max(50, math.floor(fraction * sum(weights))),
        'linear_profits': linear_profits,
        'pair_profits': pair_profits,
        'pair_density': percent / 100,
        'feasibility_witness': witness
    }


def build_model(data: dict) -> Model:
    model = Model('qkp')
    n = data['num_items']
    x = [model.addVar(name=f'x_{i}', vtype='B', lb=0, ub=1)
         for i in range(1, n + 1)]
    weight = quicksum(w * var for w, var in zip(data['weights'], x))
    model.addCons(weight <= data['capacity'], name='capacity')

    individual = quicksum(p * var for p, var in zip(data['linear_profits'], x))
    pairs = quicksum(p * x[i] * x[j]
                     for i, row in enumerate(data['pair_profits'])
                     for j, p in enumerate(row, start=i + 1) if p != 0)
    set_nonlinear_objective(model, individual + pairs, 'maximize')
    return model


def solution_from_model(data: dict, values: dict) -> dict:
    return {'selected': [round(float(values[f'x_{i}']))
                         for i in range(1, data['num_items'] + 1)]}


def model_from_solution(data: dict, solution: dict) -> dict:
    return {f'x_{i}': solution['selected'][i - 1]
            for i in range(1, data['num_items'] + 1)}
