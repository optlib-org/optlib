import math
import random
from pyscipopt import Model, quicksum
from pyscipopt.recipes.nonlinear import set_nonlinear_objective


parameter_schema = [
    {'name': 'actions', 'type': 'integer', 'default': 40, 'minimum': 2, 'maximum': 320, 'role': 'size', 'description': 'Number of pure strategies per player in the generated square game.'},
    {'name': 'game_class', 'type': 'string', 'default': 'CovariantGame-Zero', 'role': 'data', 'description': 'One of RandomGame, CovariantGame-Pos, CovariantGame-Zero, or CovariantGame-Rand.'}
]

DATA_FIELDS = {
    'm': 'Number of row-player pure strategies, labeled 1 through m.',
    'n': 'Number of column-player pure strategies, labeled 1 through n.',
    'row_payoffs': 'row_payoffs[i-1][j-1] is the row player payoff in row-player utility units when row i and column j are played.',
    'column_payoffs': 'column_payoffs[i-1][j-1] is the column player payoff in column-player utility units when row i and column j are played.',
    'game_class': 'Name of the payoff distribution selected for the whole game.',
    'rho': 'Dimensionless population correlation between the two payoffs at each outcome of a covariant game, or null for RandomGame.'
}

SOLUTION_FIELDS = {
    'x': 'List of m probabilities in row strategy order, with x[i-1] the probability of row i.',
    'y': 'List of n probabilities in column strategy order, with y[j-1] the probability of column j.',
    'alpha': 'Upper bound in row-player utility units on every pure row payoff against y, equal to the row player expected payoff at optimality.',
    'beta': 'Upper bound in column-player utility units on every pure column payoff against x, equal to the column player expected payoff at optimality.'
}


def generate_data(seed: int, profile: dict) -> dict:
    rng = random.Random(seed)
    actions = int(profile['actions'])
    game_class = profile['game_class']
    if game_class == 'RandomGame':
        rho = None
    elif game_class == 'CovariantGame-Pos':
        rho = 0.9
    elif game_class == 'CovariantGame-Zero':
        rho = 0.0
    elif game_class == 'CovariantGame-Rand':
        rho = 1.0 - 2.0 * rng.random()
    else:
        raise ValueError('Unknown game class')

    if rho is not None:
        noise_scale = math.sqrt((1.0 - rho) * (1.0 + rho))
    A = []
    B = []
    for i in range(actions):
        row_a = []
        row_b = []
        for j in range(actions):
            if rho is None:
                a = rng.uniform(-1.0, 1.0)
                b = rng.uniform(-1.0, 1.0)
            else:
                a = rng.gauss(0.0, 1.0)
                b = rho * a + noise_scale * rng.gauss(0.0, 1.0)
            row_a.append(a)
            row_b.append(b)
        A.append(row_a)
        B.append(row_b)

    data = {'m': actions, 'n': actions, 'row_payoffs': A, 'column_payoffs': B,
            'game_class': game_class, 'rho': rho}
    first_action = [1.0] + [0.0] * (actions - 1)
    data['feasibility_witness'] = model_from_solution(data, {
        'x': first_action, 'y': first_action,
        'alpha': max(row[0] for row in A), 'beta': max(B[0])
    })
    return data


def build_model(data: dict) -> Model:
    rows = range(data['m'])
    columns = range(data['n'])
    A = data['row_payoffs']
    B = data['column_payoffs']
    model = Model('BimatrixNash')
    x = [model.addVar(name=f'x_{i+1}', vtype='C', lb=0.0, ub=1.0) for i in rows]
    y = [model.addVar(name=f'y_{j+1}', vtype='C', lb=0.0, ub=1.0) for j in columns]
    alpha = model.addVar(name='alpha', vtype='C', lb=min(map(min, A)), ub=max(map(max, A)))
    beta = model.addVar(name='beta', vtype='C', lb=min(map(min, B)), ub=max(map(max, B)))

    model.addCons(quicksum(x) == 1.0, name='rowmass')
    model.addCons(quicksum(y) == 1.0, name='columnmass')
    for i in rows:
        payoff = quicksum(A[i][j] * y[j] for j in columns)
        model.addCons(payoff <= alpha, name=f'rowdeviation_{i+1}')
    for j in columns:
        payoff = quicksum(B[i][j] * x[i] for i in rows)
        model.addCons(payoff <= beta, name=f'columndeviation_{j+1}')

    joint_payoff = quicksum((A[i][j] + B[i][j]) * x[i] * y[j]
                           for i in rows for j in columns)
    set_nonlinear_objective(model, joint_payoff - alpha - beta, 'maximize')
    return model


def solution_from_model(data: dict, values: dict) -> dict:
    return {
        'x': [float(values[f'x_{i+1}']) for i in range(data['m'])],
        'y': [float(values[f'y_{j+1}']) for j in range(data['n'])],
        'alpha': float(values['alpha']), 'beta': float(values['beta'])
    }


def model_from_solution(data: dict, solution: dict) -> dict:
    values = {'alpha': float(solution['alpha']), 'beta': float(solution['beta'])}
    for i in range(data['m']):
        values[f'x_{i+1}'] = float(solution['x'][i])
    for j in range(data['n']):
        values[f'y_{j+1}'] = float(solution['y'][j])
    return values
