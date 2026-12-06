import math
import random
from pyscipopt import Model, quicksum
from pyscipopt.recipes.nonlinear import set_nonlinear_objective


parameter_schema = [
    {'name': 'num_variables', 'type': 'integer', 'default': 256, 'minimum': 2, 'maximum': 2048, 'role': 'size', 'description': 'Number of Boolean variables available for clause sampling.'},
    {'name': 'clause_density', 'type': 'number', 'default': 4, 'minimum': 0.5, 'maximum': 8, 'role': 'difficulty', 'description': 'Requested number of clause occurrences per variable before rounding the total down.'},
]

DATA_FIELDS = {
    'num_variables': 'Count n of Boolean variables with identifiers 1 through n, including variables absent from the formula.',
    'num_clauses': 'Count m of clause occurrences in draw order, including repetitions.',
    'clauses': 'List of m signed identifier pairs in draw order. Position r-1 holds occurrence r, with its two distinct identifiers in increasing absolute order. A positive sign denotes the variable and a negative sign denotes its negation.',
}

SOLUTION_FIELDS = {
    'truth_assignment': 'Length-n list of binary truth values. Position i-1 holds 1 if variable i is true and 0 if it is false.',
}


def generate_data(seed: int, profile: dict) -> dict:
    n = int(profile['num_variables'])
    m = math.floor(n * profile['clause_density'])
    rng = random.Random(seed)
    identifiers = range(1, n + 1)
    witness = {f'x_{i}': 0 for i in identifiers}
    clauses = []
    for _ in range(m):
        pair = sorted(rng.sample(identifiers, 2))
        clauses.append([-i if rng.getrandbits(1) else i for i in pair])
    return {
        'num_variables': n,
        'num_clauses': m,
        'clauses': clauses,
        'feasibility_witness': witness,
    }


def build_model(data: dict) -> Model:
    model = Model('Max2SAT')
    n = data['num_variables']
    x = [model.addVar(name=f'x_{i}', vtype='B', lb=0, ub=1)
         for i in range(1, n + 1)]
    constant = 0
    diagonal = [0] * n
    pairs = [{} for _ in range(n)]
    for clause in data['clauses']:
        a, b = sorted(clause, key=abs)
        i, j = abs(a) - 1, abs(b) - 1
        # A literal's false indicator is offset + slope * x.
        offset_a, offset_b = int(a > 0), int(b > 0)
        slope_a, slope_b = 1 - 2 * offset_a, 1 - 2 * offset_b
        constant += offset_a * offset_b
        diagonal[i] += slope_a * offset_b
        diagonal[j] += offset_a * slope_b
        pairs[i][j] = pairs[i].get(j, 0) + slope_a * slope_b

    # Binary squares carry the unary coefficients on the QUBO diagonal.
    terms = [weight * x[i] * x[i] for i, weight in enumerate(diagonal) if weight]
    terms.extend(weight * x[i] * x[j] for i, row in enumerate(pairs)
                 for j, weight in row.items() if weight)
    if not terms:
        # A balanced formula can have constant cost. The recipe needs a
        # quadratic expression, and this term is zero at both truth values.
        v = x[abs(data['clauses'][0][0]) - 1]
        terms.append(v * (1 - v))
    set_nonlinear_objective(model, constant + quicksum(terms), 'minimize')
    return model


def solution_from_model(data: dict, values: dict) -> dict:
    assignment = [int(round(values[f'x_{i}']))
                  for i in range(1, data['num_variables'] + 1)]
    return {'truth_assignment': assignment}


def model_from_solution(data: dict, solution: dict) -> dict:
    return {f'x_{i}': solution['truth_assignment'][i - 1]
            for i in range(1, data['num_variables'] + 1)}
