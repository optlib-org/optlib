import bisect
import itertools
import random
import pyscipopt


parameter_schema = {
    'num_items': {'type': 'integer', 'minimum': 3, 'maximum': 160, 'default': 20},
    'strip_width': {'type': 'integer', 'minimum': 4, 'maximum': 192, 'default': 24},
}

DATA_FIELDS = {
    'num_items': 'Number of fixed-orientation rectangular items, equal to the length of item_dimensions.',
    'strip_width': 'Strip width in unit columns, numbered from 0 on the left through strip_width - 1 on the right.',
    'item_dimensions': 'item_dimensions[j] is [width, height] in length units for item j. Width counts consecutive unit-width slices, each of the stated height.',
}

SOLUTION_FIELDS = {
    'start_column': 'start_column[j] is the integer index of the leftmost column occupied by item j, counting from 0.',
    'makespan': 'Nonnegative scalar in height units bounding the total slice height in every column.',
}

HEIGHTS = [25, 43, 52, 58, 61, 65, 68, 69, 71, 72, 78, 80, 81, 84, 86, 88, 97]
HEIGHT_WEIGHTS = [60, 95, 120, 135, 300, 150, 220, 359, 363, 500, 368, 100, 250, 150, 310, 333, 173]


def generate_data(seed: int, profile: dict) -> dict:
    rng = random.Random(seed)
    n = int(profile['num_items'])
    W = int(profile['strip_width'])
    starts = [0] * n
    narrow = [(W + 4) // 5, (2 * W) // 5]
    wide = [(3 * W + 4) // 5, (4 * W) // 5]
    cumulative = list(itertools.accumulate(HEIGHT_WEIGHTS))
    dimensions = []
    for j in range(n):
        low, high = rng.choice([narrow, wide])
        width = rng.randint(low, high)
        ticket = rng.randrange(cumulative[-1])
        height = HEIGHTS[bisect.bisect_right(cumulative, ticket)]
        dimensions.append([width, height])
    data = {'num_items': n, 'strip_width': W, 'item_dimensions': dimensions}
    peak = sum(height for width, height in dimensions)
    data['feasibility_witness'] = model_from_solution(data, {'start_column': starts, 'makespan': peak})
    return data


def build_model(data: dict) -> pyscipopt.Model:
    model = pyscipopt.Model('bar_relaxation')
    W = data['strip_width']
    dimensions = data['item_dimensions']
    z = model.addVar(name='z', vtype='C', lb=0, ub=None)
    x = []
    for j, (width, height) in enumerate(dimensions):
        row = [model.addVar(name=f'x_{j}_{p}', vtype='B', lb=0, ub=1)
               for p in range(W - width + 1)]
        x.append(row)
        model.addCons(pyscipopt.quicksum(row) == 1, name=f'assignment_{j}')
    for q in range(W):
        terms = []
        for j, (width, height) in enumerate(dimensions):
            first = max(0, q - width + 1)
            last = min(q, W - width)
            terms.extend(height * x[j][p] for p in range(first, last + 1))
        if terms:
            model.addCons(pyscipopt.quicksum(terms) <= z, name=f'capacity_{q}')
    model.setObjective(z, 'minimize')
    return model


def solution_from_model(data: dict, values: dict) -> dict:
    W = data['strip_width']
    starts = [next(p for p in range(W - width + 1) if values[f'x_{j}_{p}'] > 0.5)
              for j, (width, height) in enumerate(data['item_dimensions'])]
    return {'start_column': starts, 'makespan': float(values['z'])}


def model_from_solution(data: dict, solution: dict) -> dict:
    W = data['strip_width']
    values = {'z': solution['makespan']}
    for j, (width, height) in enumerate(data['item_dimensions']):
        start = solution['start_column'][j]
        for p in range(W - width + 1):
            values[f'x_{j}_{p}'] = int(p == start)
    return values
