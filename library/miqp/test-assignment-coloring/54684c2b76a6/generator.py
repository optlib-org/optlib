import math
import random
from bisect import bisect_left
from pyscipopt import Model, quicksum
from pyscipopt.recipes.nonlinear import set_nonlinear_objective


parameter_schema = [
    {'name': 'num_desks', 'type': 'integer', 'default': 79, 'minimum': 4, 'maximum': 632, 'role': 'size', 'description': 'Number of available classroom desks.'},
    {'name': 'num_variants', 'type': 'integer', 'default': 3, 'minimum': 1, 'maximum': 24, 'role': 'size', 'description': 'Number of real exam variants.'},
    {'name': 'attendance_fraction', 'type': 'number', 'default': 1.0, 'minimum': 0.0, 'maximum': 1.0, 'role': 'difficulty', 'description': 'Fraction of desks occupied, rounded to the nearest desk with ties upward.'},
]

DATA_FIELDS = {
    'num_desks': 'Number D of available desks, identified by integers 1 through D.',
    'num_variants': 'Number k of real exam variants, identified by integers 1 through k. Option 0 means empty.',
    'num_students': 'Number N of students attending this exam, from 0 through D inclusive.',
    'desk_positions': 'Entry [d-1] gives the [column, row] coordinates of desk d in grid-spacing units.',
    'desk_edges': 'Entry [e] gives the desk identifiers [i, j] of a nearby pair with i < j. Pairs occur once in lexicographic order.',
    'proximity_weights': 'Entry [e] gives the positive dimensionless proximity score of desk_edges[e].',
    'variant_questions': 'Entry [v-1] gives the three question identifiers on variant v in exam order. Equal identifiers denote the same question.',
    'variant_similarities': 'Entry [a-1][b-1] gives the positive dimensionless similarity of real variants a and b, including self-similarity.',
}

SOLUTION_FIELDS = {
    'desk_option': 'Binary entry [d-1][v] is 1 when desk d receives option v. Option 0 leaves it empty and options 1 through k seat one student with that variant.',
}


def _section(count, width, rng):
    positions = []
    for start in range(0, count, width):
        offset = 5 * rng.randrange(2)
        row = start // width
        for col in range(min(width, count - start)):
            positions.append([10 * col + 5 * (col // 4) + offset, 18 * row])
    return positions


def _proximity(squared_tenths):
    knots = [100, 225, 324, 400, 424]
    scores = [1.0, 0.85, 0.8, 0.5, 0.3]
    right = bisect_left(knots, squared_tenths)
    if squared_tenths == knots[right]:
        return scores[right]
    left = right - 1
    lower = math.sqrt(knots[left])
    fraction = (math.sqrt(squared_tenths) - lower) / (math.sqrt(knots[right]) - lower)
    return scores[left] + fraction * (scores[right] - scores[left])


def generate_data(seed: int, profile: dict) -> dict:
    rng = random.Random(seed)
    desks = int(profile['num_desks'])
    variants = int(profile['num_variants'])
    students = math.floor(desks * float(profile['attendance_fraction']) + 0.5)

    option = [0] * desks
    for index in rng.sample(range(desks), students):
        option[index] = rng.randint(1, variants)
    witness = {f'x_{d}_{v}': int(selected == v)
               for d, selected in enumerate(option, 1) for v in range(variants + 1)}

    side_count = max(1, (26 * desks + 79) // 158)
    main_count = desks - side_count
    main = _section(main_count, math.ceil(math.sqrt(main_count)), rng)
    side = _section(side_count, min(13, side_count), rng)
    shift = max(x for x, y in main) + 30 - min(x for x, y in side)
    tenths = main + [[x + shift, y] for x, y in side]
    positions = [[x / 10, y / 10] for x, y in tenths]
    edges = []
    weights = []
    for i, (xi, yi) in enumerate(tenths):
        for j in range(i + 1, desks):
            xj, yj = tenths[j]
            squared = (xi - xj) ** 2 + (yi - yj) ** 2
            if squared <= 424:
                edges.append([i + 1, j + 1])
                weights.append(_proximity(squared))

    questions = []
    for v in range(1, variants + 1):
        middle_owner = v - 2 if v % 3 == 0 else v
        questions.append([1, 2 * middle_owner, 2 * v + 1])
    similarities = [[(100 * len(set(a).intersection(b)) // 3) / 100 for b in questions]
                    for a in questions]
    return {'num_desks': desks, 'num_variants': variants, 'num_students': students,
            'desk_positions': positions, 'desk_edges': edges, 'proximity_weights': weights,
            'variant_questions': questions, 'variant_similarities': similarities,
            'feasibility_witness': witness}


def build_model(data: dict) -> Model:
    model = Model('test_assignment')
    desks = data['num_desks']
    variants = data['num_variants']
    x = []
    for d in range(1, desks + 1):
        row = [model.addVar(name=f'x_{d}_{v}', vtype='B', lb=0, ub=1)
               for v in range(variants + 1)]
        x.append(row)
        model.addCons(quicksum(row) == 1, name=f'choice_{d}')
    model.addCons(quicksum(row[0] for row in x) == desks - data['num_students'], name='attendance')

    similarity = data['variant_similarities']
    real = range(1, variants + 1)
    objective = quicksum(weight * similarity[a-1][b-1] * x[i-1][a] * x[j-1][b]
                         for (i, j), weight in zip(data['desk_edges'], data['proximity_weights'])
                         for a in real for b in real)
    set_nonlinear_objective(model, objective, 'minimize')
    return model


def solution_from_model(data, values) -> dict:
    return {'desk_option': [[round(values[f'x_{d}_{v}']) for v in range(data['num_variants'] + 1)]
                            for d in range(1, data['num_desks'] + 1)]}


def model_from_solution(data, solution) -> dict:
    return {f'x_{d}_{v}': solution['desk_option'][d-1][v]
            for d in range(1, data['num_desks'] + 1) for v in range(data['num_variants'] + 1)}
