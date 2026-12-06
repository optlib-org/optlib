import itertools
import math
import random
import pyscipopt


parameter_schema = [
    {'name': 'n_elements', 'type': 'integer', 'default': 80, 'minimum': 12, 'maximum': 640, 'role': 'size', 'description': 'Number of elements in the universe.'},
    {'name': 'sets_per_element', 'type': 'integer', 'default': 5, 'minimum': 3, 'maximum': 12, 'role': 'difficulty', 'description': 'Number of distinct proposals sampled at each anchor.'},
    {'name': 'required_share', 'type': 'number', 'default': 0.4, 'minimum': 0.1, 'maximum': 0.8, 'role': 'difficulty', 'description': 'Fraction of available coverage required at each element, rounded up to a whole set.'}
]

DATA_FIELDS = {
    'n_elements': 'Number of elements, with IDs from 0 through n_elements - 1.',
    'n_sets': 'Number of retained candidate sets, with IDs from 0 through n_sets - 1 in order of first occurrence.',
    'candidate_sets': 'candidate_sets[j] lists the distinct element IDs in candidate j in increasing order. Each member receives one unit of coverage when j is selected.',
    'set_costs': 'set_costs[j] is the cost in common cost units of selecting candidate j once.',
    'coverage_requirements': 'coverage_requirements[i] is the minimum number of distinct selected candidates that must contain element i.',
    'locations': 'locations[i] gives the integer east and north coordinates of element i, in that order, in grid units.',
    'workloads': 'workloads[i] is the service workload of element i in work units.'
}

SOLUTION_FIELDS = {
    'selected_sets': 'selected_sets[j] is 1 if candidate j is selected and 0 otherwise, in set ID order.'
}


def generate_data(seed: int, profile: dict) -> dict:
    rng = random.Random(seed)
    n = int(profile['n_elements'])
    proposals_per_anchor = int(profile['sets_per_element'])
    share = float(profile['required_share'])
    districts = (n + 15) // 16
    columns = math.ceil(math.sqrt(districts))
    locations = []
    workloads = []
    for i in range(n):
        row, column = divmod(i // 16, columns)
        east = 20 * column + rng.randint(-12, 12)
        north = 20 * row + rng.randint(-12, 12)
        locations.append([east, north])
        workloads.append(rng.randint(1, 6))

    candidate_sets = []
    seen = set()
    for i, (east, north) in enumerate(locations):
        others = (j for j in range(n) if j != i)
        ranked = sorted(others, key=lambda j: ((locations[j][0] - east) ** 2 + (locations[j][1] - north) ** 2, j))
        neighbors = sorted(ranked[:8])
        proposals = [group for k in (2, 3, 4) for group in itertools.combinations(neighbors, k)]
        for group in rng.sample(proposals, proposals_per_anchor):
            members = sorted([i, *group])
            key = tuple(members)
            if key not in seen:
                seen.add(key)
                candidate_sets.append(members)

    witness = {f'x_{j}': 1 for j in range(len(candidate_sets))}
    coverage = [0] * n
    set_costs = []
    for j, members in enumerate(candidate_sets):
        east_coords = [locations[i][0] for i in members]
        north_coords = [locations[i][1] for i in members]
        span = max(east_coords) - min(east_coords) + max(north_coords) - min(north_coords)
        set_costs.append(10 + sum(workloads[i] for i in members) + span)
        for i in members:
            coverage[i] += witness[f'x_{j}']

    return {
        'n_elements': n,
        'n_sets': len(candidate_sets),
        'candidate_sets': candidate_sets,
        'set_costs': set_costs,
        'coverage_requirements': [math.ceil(share * d) for d in coverage],
        'locations': locations,
        'workloads': workloads,
        'feasibility_witness': witness
    }


def build_model(data: dict) -> pyscipopt.Model:
    model = pyscipopt.Model('weighted_set_multicover')
    x = [model.addVar(name=f'x_{j}', vtype='B', lb=0, ub=1) for j in range(data['n_sets'])]
    rows = [[] for _ in range(data['n_elements'])]
    for j, members in enumerate(data['candidate_sets']):
        for i in members:
            rows[i].append(x[j])
    for i, terms in enumerate(rows):
        if terms:
            model.addCons(pyscipopt.quicksum(terms) >= data['coverage_requirements'][i], name=f'cover_{i}')
    model.setObjective(pyscipopt.quicksum(cost * x[j] for j, cost in enumerate(data['set_costs'])), 'minimize')
    return model


def solution_from_model(data: dict, values: dict) -> dict:
    return {'selected_sets': [int(round(values[f'x_{j}'])) for j in range(data['n_sets'])]}


def model_from_solution(data: dict, solution: dict) -> dict:
    selected = solution['selected_sets']
    return {f'x_{j}': selected[j] for j in range(data['n_sets'])}
