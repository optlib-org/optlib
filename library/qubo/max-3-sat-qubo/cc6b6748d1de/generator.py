import random
from pyscipopt import Model, quicksum
from pyscipopt.recipes.nonlinear import set_nonlinear_objective


parameter_schema = [
    {'name': 'num_variables', 'type': 'integer', 'default': 50, 'minimum': 3, 'maximum': 400, 'role': 'size', 'description': 'Number of Boolean variables in the formula.'}
]

DATA_FIELDS = {
    'num_variables': 'Count n of Boolean variables, indexed by j from 0 through n-1.',
    'num_clauses': 'Count m of three-literal clauses, indexed by k from 0 through m-1, counting repetitions.',
    'clauses': 'clauses[k][p] is the dimensionless literal ID at position p in clause k, for p in {0, 1, 2}. ID 2j denotes variable j and ID 2j+1 denotes its negation. Each clause contains three distinct variables.'
}

SOLUTION_FIELDS = {
    'literal_selected': 'Binary vector of length 2n in literal-ID order. Selecting entry 2j assigns variable j true and selecting entry 2j+1 assigns it false. At an optimum, a pair of zero bits permits either truth value.',
    'clause_auxiliary': 'Binary vector of length m in clause order. With t selected literals in clause k, a minimizing bit k is 0 for t below 2, either value for t equal to 2, and 1 for t equal to 3.'
}


def generate_data(seed: int, profile: dict) -> dict:
    rng = random.Random(seed)
    n = int(profile['num_variables'])
    m = (21 * n + 4) // 5
    clauses = []
    for _ in range(m):
        variables = rng.sample(range(n), 3)
        clauses.append([2 * j + rng.getrandbits(1) for j in variables])
    return {
        'num_variables': n,
        'num_clauses': m,
        'clauses': clauses,
        'feasibility_witness': {f'x_{i}': 0 for i in range(2 * n + m)}
    }


def build_model(data: dict) -> Model:
    n = data['num_variables']
    m = data['num_clauses']
    model = Model('Max3SAT')
    x = [model.addVar(name=f'x_{i}', vtype='B', lb=0, ub=1) for i in range(2 * n + m)]
    terms = [(m + 1) * x[2 * j] * x[2 * j + 1] for j in range(n)]
    for k, clause in enumerate(data['clauses']):
        u, v, w = [x[i] for i in clause]
        a = x[2 * n + k]
        terms.append(-u - v - w + 2 * a)
        terms.append(u * v + u * w + v * w)
        terms.append(-u * a - v * a - w * a)
    set_nonlinear_objective(model, quicksum(terms), 'minimize')
    return model


def solution_from_model(data: dict, values: dict) -> dict:
    split = 2 * data['num_variables']
    bits = [round(values[f'x_{i}']) for i in range(split + data['num_clauses'])]
    return {'literal_selected': bits[:split], 'clause_auxiliary': bits[split:]}


def model_from_solution(data: dict, solution: dict) -> dict:
    bits = solution['literal_selected'] + solution['clause_auxiliary']
    return {f'x_{i}': bit for i, bit in enumerate(bits)}
