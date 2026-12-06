import random
from pyscipopt import Model, quicksum
from pyscipopt.recipes.nonlinear import set_nonlinear_objective


parameter_schema = {
    'num_periods': {'type': 'integer', 'minimum': 2, 'maximum': 96, 'default': 12},
    'prerequisite_probability': {'type': 'number', 'minimum': 0.0, 'maximum': 0.5, 'default': 0.2},
}

DATA_FIELDS = {
    'num_courses': 'Number of courses, with course IDs from 1 through num_courses.',
    'num_periods': 'Number of academic periods, with chronological IDs from 1 through num_periods.',
    'course_credits': 'Entry [i-1] is the integer workload of course i in credits.',
    'prerequisites': 'Each entry [a, b] gives the ID of a prerequisite course a followed by the ID of its dependent course b.',
    'min_courses_per_period': 'Minimum number of courses required in each academic period.',
    'max_courses_per_period': 'Maximum number of courses allowed in each academic period.',
    'min_load_per_period': 'Minimum academic load required in each period, in credits.',
    'max_load_per_period': 'Maximum academic load allowed in each period, in credits.',
    'preliminary_periods': 'Entry [i-1] is the sampled preliminary period ID for course i before witness construction.',
}

SOLUTION_FIELDS = {
    'course_assignment': 'Binary matrix with entry [i-1][j-1] equal to 1 exactly when course i is taught in period j.',
}


def _x_name(i, j):
    return f'x_{i}_{j}'


def generate_data(seed: int, profile: dict) -> dict:
    rng = random.Random(seed)
    m = int(profile['num_periods'])
    p = float(profile['prerequisite_probability'])
    n = 5 * m
    credits = [rng.randint(1, 5) for _ in range(n)]
    preliminary = [rng.randint(1, m) for _ in range(n)]
    buckets = [[] for _ in range(m)]
    for i, period in enumerate(preliminary, 1):
        buckets[period - 1].append(i)
    prerequisites = [
        [a, b]
        for t in range(m - 1)
        for a in buckets[t]
        for b in buckets[t + 1]
        if rng.random() < p
    ]

    groups = [group for group in buckets if group]
    while len(groups) < m:
        k = max(range(len(groups)), key=lambda index: len(groups[index]))
        group = groups[k]
        half = len(group) // 2
        groups[k:k + 1] = [group[:half], group[half:]]

    counts = [len(group) for group in groups]
    loads = [sum(credits[i - 1] for i in group) for group in groups]
    witness = {}
    for j, group in enumerate(groups, 1):
        witness[f'load_{j}'] = loads[j - 1]
        for i in group:
            for period in range(1, m + 1):
                witness[_x_name(i, period)] = int(period == j)
    return {
        'num_courses': n,
        'num_periods': m,
        'course_credits': credits,
        'prerequisites': prerequisites,
        'min_courses_per_period': min(2, min(counts)),
        'max_courses_per_period': max(10, max(counts)),
        'min_load_per_period': min(10, min(loads)),
        'max_load_per_period': max(24, max(loads)),
        'preliminary_periods': preliminary,
        'feasibility_witness': witness,
    }


def build_model(data: dict) -> Model:
    model = Model('Curriculum')
    n = data['num_courses']
    m = data['num_periods']
    credits = data['course_credits']
    x = [
        [model.addVar(name=_x_name(i, j), vtype='B', lb=0, ub=1)
         for j in range(1, m + 1)]
        for i in range(1, n + 1)
    ]
    load = [
        model.addVar(name=f'load_{j}', vtype='C', lb=data['min_load_per_period'],
                     ub=data['max_load_per_period'])
        for j in range(1, m + 1)
    ]
    for i, row in enumerate(x, 1):
        model.addCons(quicksum(row) == 1, name=f'assignment_{i}')
    for a, b in data['prerequisites']:
        model.addCons(x[b - 1][0] <= 0, name=f'precedence_{a}_{b}_1')
        for j in range(2, m + 1):
            earlier = x[a - 1][:j - 1]
            model.addCons(x[b - 1][j - 1] <= quicksum(earlier), name=f'precedence_{a}_{b}_{j}')
    for j, period_load in enumerate(load, 1):
        column = [row[j - 1] for row in x]
        count = quicksum(column)
        model.addCons(count >= data['min_courses_per_period'], name=f'countmin_{j}')
        model.addCons(count <= data['max_courses_per_period'], name=f'countmax_{j}')
        model.addCons(period_load == quicksum(w * v for w, v in zip(credits, column)),
                      name=f'accounting_{j}')
    total = sum(credits)
    deviations = [m * period_load - total for period_load in load]
    objective = quicksum(d * d for d in deviations)
    set_nonlinear_objective(model, objective, 'minimize')
    return model


def solution_from_model(data: dict, values: dict) -> dict:
    return {'course_assignment': [
        [int(round(values[_x_name(i, j)])) for j in range(1, data['num_periods'] + 1)]
        for i in range(1, data['num_courses'] + 1)
    ]}


def model_from_solution(data: dict, solution: dict) -> dict:
    matrix = solution['course_assignment']
    values = {_x_name(i, j): value for i, row in enumerate(matrix, 1)
              for j, value in enumerate(row, 1)}
    for j in range(1, data['num_periods'] + 1):
        values[f'load_{j}'] = sum(w * row[j - 1] for w, row in zip(data['course_credits'], matrix))
    return values
