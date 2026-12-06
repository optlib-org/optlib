from math import prod
from itertools import combinations
from pyscipopt import Model, quicksum


parameter_schema = [{'name': 'n', 'type': 'integer', 'default': 14, 'minimum': 1, 'maximum': 80, 'role': 'size', 'description': 'Container length in unit-cube sides. There are n+1 available cubes.'}]

DATA_FIELDS = {
    'box_count': 'Number of individually available boxes, labeled 1 through box_count.',
    'container_dimensions': 'Interior side lengths in length units, in container axis order X, Y, Z.',
    'box_dimensions': 'Side lengths in length units, by box in label order and then by local axis 1, 2, 3.',
    'box_values': 'Value earned per packed box in label order, measured in cubic length units for Pigeon.',
    'allowed_rotations': 'Binary permissions by box in label order and then by orientation 123, 132, 213, 231, 312, 321. Each triple gives the local axes assigned to X, Y, Z.'
}

SOLUTION_FIELDS = {
    'packed': 'Binary entries in box label order, equal to one for each loaded box.',
    'orientation': 'Orientation in box label order, numbered 1 through 6 in permission-column order for loaded boxes and null for unloaded boxes.',
    'lower_corner': 'Lower corners in box label order, each given in length units in X, Y, Z order for a loaded box and null for an unloaded box.'
}

PERM = ((0, 1, 2), (0, 2, 1), (1, 0, 2), (1, 2, 0), (2, 0, 1), (2, 1, 0))


def _name(family, *indices):
    return family + ''.join(f'_{index + 1}' for index in indices)


def generate_data(seed: int, profile: dict) -> dict:
    n = int(profile['n'])
    count = n + 1
    witness = {
        'packed': [1] + [0] * n,
        'orientation': [1] + [None] * n,
        'lower_corner': [[0, 0, 0]] + [None] * n
    }
    sides = [[1, 1, 1] for i in range(count)]
    data = {
        'box_count': count,
        'container_dimensions': [1.1, 1.1, n],
        'box_dimensions': sides,
        'box_values': [prod(row) for row in sides],
        'allowed_rotations': [[1] * 6 for i in range(count)]
    }
    data['feasibility_witness'] = model_from_solution(data, witness)
    return data


def build_model(data: dict) -> Model:
    model = Model('Pigeon')
    boxes = range(data['box_count'])
    axes = range(3)
    rotations = range(6)
    D = data['container_dimensions']
    sides = data['box_dimensions']
    allowed = data['allowed_rotations']
    p = {i: model.addVar(name=_name('p', i), vtype='B', lb=0, ub=1) for i in boxes}
    o = {(i, r): model.addVar(name=_name('o', i, r), vtype='B', lb=0, ub=allowed[i][r])
         for i in boxes for r in rotations}
    x = {(i, h): model.addVar(name=_name('x', i, h), vtype='C', lb=0, ub=D[h])
         for i in boxes for h in axes}
    b = {(i, j, h): model.addVar(name=_name('b', i, j, h), vtype='B', lb=0, ub=1)
         for i in boxes for j in boxes if i != j for h in axes}

    shortest = [min(row) for row in sides]
    for i in boxes:
        largest_min_side = max(shortest[j] for j in boxes if j != i)
        t = next(j for j in boxes if j != i and shortest[j] == largest_min_side)
        model.addCons(quicksum(o[i, r] for r in rotations) == p[i], name=_name('orientation', i))
        for h in axes:
            extent = quicksum(sides[i][PERM[r][h]] * o[i, r] for r in rotations)
            upper = x[i, h] + extent
            model.addCons(x[i, h] >= shortest[t] * b[t, i, h], name=_name('clearance', i, h))
            model.addCons(upper + shortest[t] * b[i, t, h] <= D[h] * p[i], name=_name('contain', i, h))
            for j in boxes:
                if j != i:
                    model.addCons(upper - x[j, h] <= D[h] * (p[i] - b[i, j, h]),
                                  name=_name('precedence', i, j, h))

    for i, j in combinations(boxes, 2):
        certificates = quicksum(b[i, j, h] + b[j, i, h] for h in axes)
        for k in (i, j):
            model.addCons(certificates <= p[k], name=_name('link', i, j, k))
        model.addCons(certificates >= p[i] + p[j] - 1, name=_name('separate', i, j))
    model.addCons(quicksum(prod(sides[i]) * p[i] for i in boxes) <= prod(D), name='volume')
    model.setObjective(quicksum(data['box_values'][i] * p[i] for i in boxes), 'maximize')
    return model


def solution_from_model(data, values) -> dict:
    packed = []
    orientation = []
    lower_corner = []
    for i in range(data['box_count']):
        loaded = int(values[_name('p', i)] > 0.5)
        packed.append(loaded)
        if loaded:
            orientation.append(next(r + 1 for r in range(6) if values[_name('o', i, r)] > 0.5))
            lower_corner.append([float(values[_name('x', i, h)]) for h in range(3)])
        else:
            orientation.append(None)
            lower_corner.append(None)
    return {'packed': packed, 'orientation': orientation, 'lower_corner': lower_corner}


def model_from_solution(data, solution) -> dict:
    boxes = range(data['box_count'])
    packed = solution['packed']
    orientation = solution['orientation']
    corner = solution['lower_corner']
    sides = data['box_dimensions']
    values = {}
    upper = []
    for i in boxes:
        values[_name('p', i)] = int(packed[i])
        for r in range(6):
            values[_name('o', i, r)] = int(bool(packed[i]) and orientation[i] == r + 1)
        for h in range(3):
            values[_name('x', i, h)] = corner[i][h] if packed[i] else 0
        if packed[i]:
            perm = PERM[orientation[i] - 1]
            upper.append([corner[i][h] + sides[i][perm[h]] for h in range(3)])
        else:
            upper.append(None)

    for i, j in combinations(boxes, 2):
        choices = [(a, c, h) for h in range(3) for a, c in ((i, j), (j, i))]
        chosen = None
        if packed[i] and packed[j]:
            chosen = next(((a, c, h) for a, c, h in choices if upper[a][h] <= corner[c][h]), None)
        for choice in choices:
            values[_name('b', *choice)] = int(choice == chosen)
    return values
