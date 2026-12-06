import random
from itertools import combinations
from math import comb, fsum
from pyscipopt import Model, quicksum
from pyscipopt.recipes.nonlinear import set_nonlinear_objective


parameter_schema = [{'name': 'num_facilities', 'type': 'integer', 'default': 20, 'minimum': 6, 'maximum': 160, 'role': 'size', 'description': 'Number of departments in the row.'}]

DATA_FIELDS = {
    'num_facilities': 'Number of departments, with facility IDs from 1 through n.',
    'facility_lengths': 'Entry i-1 is the positive integer length of facility i in common distance units.',
    'traffic_intensities': 'Transfers per planning period in either direction, one weight per unordered pair (i,j) in lexicographic order with i<j.',
    'production_cells': 'Entry i-1 is the one-based production cell ID of facility i.',
    'product_plans': 'In product ID order, each record gives scope (cell or plant), cell (one-based ID, or 0 for plant), operations (three distinct facility IDs in visit order), and batches (batch count per planning period).'
}

SOLUTION_FIELDS = {
    'precedes': 'Binary decisions in lexicographic order of facility pairs (i,j) with i<j, equal to 1 when i is left of j and 0 when j is left of i.'
}


def _xname(i, j):
    return f'x_{i}_{j}'


def _pair_index(n, a, b):
    i, j = sorted((a, b))
    return (i - 1) * (2 * n - i) // 2 + j - i - 1


def _plan_count(n, groups):
    pairs = comb(n, 2)
    plant_probability = 1 / pairs
    within = [comb(len(group), 2) for group in groups]
    # Each class has a pair count and the probability one plan visits a given pair.
    classes = [(pairs - sum(within), plant_probability)]
    for group, count in zip(groups, within):
        classes.append((count, plant_probability + len(group) / (n * count)))

    # At 2*pairs draws the expected missed fraction is at most exp(-2).
    low, high = 1, 2 * pairs
    while low < high:
        mid = (low + high) // 2
        missed = fsum(count * (1 - probability) ** mid for count, probability in classes)
        if 190 * missed <= 49 * pairs:
            high = mid
        else:
            low = mid + 1
    return low


def generate_data(seed: int, profile: dict) -> dict:
    n = int(profile['num_facilities'])
    ids = range(1, n + 1)
    witness = {_xname(i, j): 1 for i, j in combinations(ids, 2)}
    rng = random.Random(seed)
    lengths = [rng.randint(2, 12) for i in ids]
    g = max(1, n // 4)
    cells = [1 + (i - 1) % g for i in ids]
    groups = [list(range(cell, n + 1, g)) for cell in range(1, g + 1)]
    plans = []
    for _ in range(_plan_count(n, groups)):
        cell = 0 if rng.randrange(2) == 0 else rng.choice(cells)
        population = groups[cell - 1] if cell else ids
        plans.append({'scope': 'cell' if cell else 'plant', 'cell': cell,
                      'operations': rng.sample(population, 3), 'batches': rng.randint(1, 6)})

    traffic = [0] * comb(n, 2)
    for plan in plans:
        a, b, c = plan['operations']
        traffic[_pair_index(n, a, b)] += plan['batches']
        traffic[_pair_index(n, b, c)] += plan['batches']
    return {'num_facilities': n, 'facility_lengths': lengths, 'traffic_intensities': traffic,
            'production_cells': cells, 'product_plans': plans, 'feasibility_witness': witness}


def build_model(data: dict) -> Model:
    model = Model('SRFLP')
    ids = range(1, data['num_facilities'] + 1)
    lengths = data['facility_lengths']
    before = {}
    for i, j in combinations(ids, 2):
        x = model.addVar(name=_xname(i, j), vtype='B', lb=0, ub=1)
        before[i, j] = x
        before[j, i] = 1 - x
    for i, j, k in combinations(ids, 3):
        row = before[i, j] + before[j, k] - before[i, k]
        model.addCons(row >= 0, name=f'translower_{i}_{j}_{k}')
        model.addCons(row <= 1, name=f'transupper_{i}_{j}_{k}')

    def distance(i, j):
        endpoints = (lengths[i - 1] + lengths[j - 1]) / 2
        return endpoints + quicksum(
            lengths[k - 1] * (before[i, k] * before[k, j] + before[j, k] * before[k, i])
            for k in ids if k != i and k != j)

    objective = quicksum(weight * distance(i, j) for (i, j), weight in
                         zip(combinations(ids, 2), data['traffic_intensities']) if weight)
    set_nonlinear_objective(model, objective, 'minimize')
    return model


def solution_from_model(data, values) -> dict:
    pairs = combinations(range(1, data['num_facilities'] + 1), 2)
    return {'precedes': [values[_xname(i, j)] for i, j in pairs]}


def model_from_solution(data, solution) -> dict:
    pairs = combinations(range(1, data['num_facilities'] + 1), 2)
    return {_xname(i, j): solution['precedes'][p] for p, (i, j) in enumerate(pairs)}
