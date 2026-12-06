import random
import pyscipopt


parameter_schema = [
    {'name': 'num_items', 'type': 'integer', 'minimum': 4, 'maximum': 500, 'default': 60, 'role': 'size', 'description': 'Number of candidate projects.'},
    {'name': 'num_resources', 'type': 'integer', 'minimum': 2, 'maximum': 50, 'default': 5, 'role': 'size', 'description': 'Number of specialist teams with separate budgets.'},
    {'name': 'instance_position', 'type': 'integer', 'minimum': 1, 'maximum': 30, 'default': 15, 'role': 'difficulty', 'description': 'One-based position within a group of 30 instances.'}
]

DATA_FIELDS = {
    'num_items': 'Number of candidate projects, indexed by j from zero.',
    'num_resources': 'Number of specialist teams, indexed by i from zero.',
    'profits': 'profits[j] is the profit earned by selecting project j, in common profit units.',
    'resource_consumptions': 'resource_consumptions[i][j] is the effort team i supplies to selected project j, in person-days.',
    'resource_capacities': 'resource_capacities[i] is the available effort of team i, in person-days.',
    'tightness_ratio': 'Dimensionless share of total requested effort assigned to each team before whole-day rounding, one scalar per instance.'
}

SOLUTION_FIELDS = {
    'selected': 'Binary list in project order, with selected[j] equal to 1 if project j is selected and 0 otherwise.'
}


def generate_data(seed: int, profile: dict) -> dict:
    rng = random.Random(seed)
    n = int(profile['num_items'])
    m = int(profile['num_resources'])
    position = int(profile['instance_position'])
    quarters = 1 + (position - 1) // 10
    witness = {f'x_{j}': 0 for j in range(n)}
    effort = [
        [rng.randint(30, 100) if i == j % m else rng.randint(5, 40) for j in range(n)]
        for i in range(m)
    ]
    profits = []
    for j in range(n):
        total = sum(row[j] for row in effort)
        profits.append(rng.randint((4 * total + 4) // 5, (6 * total) // 5))
    return {
        'num_items': n,
        'num_resources': m,
        'profits': profits,
        'resource_consumptions': effort,
        'resource_capacities': [quarters * sum(row) // 4 for row in effort],
        'tightness_ratio': quarters / 4,
        'feasibility_witness': witness
    }


def build_model(data: dict) -> pyscipopt.Model:
    model = pyscipopt.Model('knapsack')
    items = range(data['num_items'])
    x = [model.addVar(name=f'x_{j}', vtype='B', lb=0, ub=1) for j in items]
    for i in range(data['num_resources']):
        row = data['resource_consumptions'][i]
        used = pyscipopt.quicksum(row[j] * x[j] for j in items)
        model.addCons(used <= data['resource_capacities'][i], name=f'capacity_{i}')
    profit = pyscipopt.quicksum(data['profits'][j] * x[j] for j in items)
    model.setObjective(profit, 'maximize')
    return model


def solution_from_model(data: dict, values: dict) -> dict:
    return {'selected': [int(round(values[f'x_{j}'])) for j in range(data['num_items'])]}


def model_from_solution(data: dict, solution: dict) -> dict:
    return {f'x_{j}': solution['selected'][j] for j in range(data['num_items'])}
