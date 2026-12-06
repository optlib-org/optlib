import random
from itertools import combinations
from pyscipopt import Model, quicksum
from pyscipopt.recipes.nonlinear import set_nonlinear_objective


parameter_schema = [
    {'name': 'num_elements', 'type': 'integer', 'default': 96, 'minimum': 1, 'maximum': 768, 'role': 'size', 'description': 'Number of ground-set elements.'},
    {'name': 'num_subsets', 'type': 'integer', 'default': 192, 'minimum': 2, 'maximum': 1536, 'role': 'size', 'description': 'Number of labeled candidate subsets.'},
    {'name': 'membership_intensity', 'type': 'number', 'default': 4, 'minimum': 1, 'maximum': 8, 'role': 'difficulty', 'description': 'Intensity a giving membership probability a/(m+a) for m elements.'},
]

DATA_FIELDS = {
    'num_elements': 'Ground-set size m in elements, labeled 1 through m.',
    'num_subsets': 'Candidate count n in subsets, labeled 1 through n.',
    'incidence': 'Sparse dimensionless binary matrix. Row i-1 lists in increasing order all subset labels j containing element i. Unlisted entries are zero.',
    'subset_weights': 'Position j-1 gives the value earned for selecting subset j, in weight units.',
}

SOLUTION_FIELDS = {
    'selected_subsets': 'Length-n binary vector in subset-label order. Position j-1 is 1 if subset j is selected and 0 otherwise.',
}


def generate_data(seed: int, profile: dict) -> dict:
    rng = random.Random(seed)
    m = int(profile['num_elements'])
    n = int(profile['num_subsets'])
    intensity = float(profile['membership_intensity'])
    probability = intensity / (m + intensity)
    labels = range(1, n + 1)
    witness = {f'x_{j}': 0 for j in labels}
    incidence = [[j for j in labels if rng.random() < probability] for _ in range(m)]
    return {
        'num_elements': m,
        'num_subsets': n,
        'incidence': incidence,
        'subset_weights': [rng.randint(1, 10) for _ in labels],
        'feasibility_witness': witness,
    }


def build_model(data: dict) -> Model:
    model = Model('SetPacking')
    labels = range(1, data['num_subsets'] + 1)
    x = {j: model.addVar(name=f'x_{j}', vtype='B', lb=0, ub=1) for j in labels}
    weights = data['subset_weights']
    penalty = 1 + max(0, max(weights))
    conflicts = set()
    for row in data['incidence']:
        conflicts.update(combinations(row, 2))
    reward = quicksum(weights[j - 1] * x[j] * x[j] for j in labels)
    cost = quicksum(penalty * x[j] * x[k] for j, k in sorted(conflicts))
    set_nonlinear_objective(model, reward - cost, 'maximize')
    return model


def solution_from_model(data: dict, values: dict) -> dict:
    labels = range(1, data['num_subsets'] + 1)
    return {'selected_subsets': [int(round(values[f'x_{j}'])) for j in labels]}


def model_from_solution(data: dict, solution: dict) -> dict:
    selected = solution['selected_subsets']
    return {f'x_{j}': selected[j - 1] for j in range(1, data['num_subsets'] + 1)}
