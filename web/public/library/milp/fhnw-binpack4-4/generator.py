import random
from itertools import groupby
from pyscipopt import Model, quicksum


parameter_schema = [
    {'name': 'boxes_count', 'type': 'integer', 'default': 12, 'minimum': 2, 'maximum': 96, 'role': 'size', 'description': 'Number of mandatory boxes in the load.'}
]

DATA_FIELDS = {
    'n': 'Number of mandatory boxes, indexed from 0 through n-1.',
    'container': 'container[a] is the interior dimension in common length units on axis a, in length, width, height order.',
    'boxes': 'boxes[i] gives the short horizontal side, long horizontal side and upright height of box i in container length units. Equal triples are interchangeable.'
}

SOLUTION_FIELDS = {
    'positions': 'positions[i][a] is the lower corner coordinate of box i on axis a in container length units, in length, width, height order.',
    'rotated': 'rotated[i] is 0 when the short side of box i follows the length axis and 1 when its long side follows that axis.'
}


def _pinwheel_load(rng, n):
    # Opposite arms carry the same stock. The central opening accommodates a shorter carton.
    stations = [[110, 400, 1, 0, 0], [144, 250, 0, 400, 0],
                [110, 400, 1, 144, 250], [144, 250, 0, 0, 110],
                [110, 250, 1, 144, 110]]
    pairs = [[0, 2], [1, 3]]
    rng.shuffle(pairs)
    for pair in pairs:
        rng.shuffle(pair)
    dispatch = pairs[0] + [4] + pairs[1]
    base, remainder = divmod(n, 5)
    counts = [base] * 5
    for station in dispatch[:remainder]:
        counts[station] += 1
    height = max(150, 36 * max(counts)) + rng.randint(0, 18)
    clearances = [rng.randint(0, 3) for _ in range(3)]
    stock = [0, 1, 0, 1, 2]
    records = []
    for q, count in enumerate(counts):
        if count == 0:
            continue
        short, long, turn, x, y = stations[q]
        usual = min((height - clearances[stock[q]]) // count, height - 67)
        heights = [usual] * count
        if q == 4 and count >= 2:
            # Two center cartons share their combined height in different proportions.
            allowance = min(12, usual - 30, height - 67 - usual)
            transfer = rng.randint(0, allowance)
            heights[0] -= transfer
            heights[-1] += transfer
            rng.shuffle(heights)
        z = 0
        for carton_height in heights:
            records.append([[short, long, carton_height], [x, y, z], turn])
            z += carton_height
    return [560, 360, height], records


def _stacked_load(rng, n):
    # Five 110 by 400 stacks share one strip. A 400 by 110 stack occupies the adjacent strip.
    base, remainder = divmod(n, 6)
    extra = rng.sample(range(6), remainder)
    records = []
    container_height = 0
    for q in range(6):
        count = base + int(q in extra)
        turn = int(q == 5)
        x, y = (0, 400) if turn else (110*q, 0)
        # Reserve 30 units per carton before allocating any 3-unit height increments.
        tall_left = (480 - 30*count) // 3
        z = 0
        for _ in range(count):
            tall = int(tall_left > 0 and rng.randrange(8) != 0)
            height = 30 + 3*tall
            records.append([[110, 400, height], [x, y, z], turn])
            z += height
            tall_left -= tall
        container_height = max(container_height, z)
    return [560, 510, container_height], records


def generate_data(seed: int, profile: dict) -> dict:
    rng = random.Random(seed)
    n = int(profile['boxes_count'])
    if n <= 56:
        container, records = _pinwheel_load(rng, n)
    else:
        container, records = _stacked_load(rng, n)
    rng.shuffle(records)
    data = {'n': n, 'container': container, 'boxes': [record[0] for record in records]}
    packing = {'positions': [record[1] for record in records],
               'rotated': [record[2] for record in records]}
    data['feasibility_witness'] = model_from_solution(data, packing)
    return data


def build_model(data: dict) -> Model:
    model = Model('packing')
    n = data['n']
    items = range(n)
    axes = range(3)
    dims = data['container']
    boxes = data['boxes']
    r = [model.addVar(name=f'r_{i}', vtype='B', lb=0, ub=1) for i in items]
    p = []
    for i in items:
        short, long, height = boxes[i]
        minimum_extent = [short, short, height]
        p.append([model.addVar(name=f'p_{i}_{a}', vtype='C', lb=0,
                               ub=dims[a] - minimum_extent[a]) for a in axes])
    b = {}
    for i in items:
        short, long, height = boxes[i]
        delta = [long - short, short - long]
        for a in range(2):
            model.addCons(p[i][a] + delta[a]*r[i] <= dims[a] - boxes[i][a],
                          name=f'containment_{i}_{a}')
        for j in items:
            if i == j:
                continue
            for a in axes:
                release = model.addVar(name=f'b_{i}_{j}_{a}', vtype='B', lb=0, ub=1)
                b[i, j, a] = release
                lhs = p[j][a] - p[i][a] + dims[a]*release
                if a < 2:
                    lhs = lhs - delta[a]*r[i]
                model.addCons(lhs >= boxes[i][a], name=f'separation_{i}_{j}_{a}')
    for i in items:
        for j in range(i + 1, n):
            model.addCons(quicksum(b[i, j, a] + b[j, i, a] for a in axes) <= 5,
                          name=f'disjunction_{i}_{j}')
            if boxes[i] == boxes[j]:
                model.addCons(r[i] - r[j] <= 0, name=f'precedence_{i}_{j}')
    model.setObjective(0, 'minimize')
    return model


def solution_from_model(data, values) -> dict:
    items = range(data['n'])
    return {'positions': [[float(values[f'p_{i}_{a}']) for a in range(3)] for i in items],
            'rotated': [int(round(values[f'r_{i}'])) for i in items]}


def model_from_solution(data, solution) -> dict:
    items = range(data['n'])
    boxes = data['boxes']
    positions = solution['positions']
    rotated = solution['rotated']
    source = list(items)
    by_shape = sorted(items, key=lambda i: boxes[i])
    for _, members in groupby(by_shape, key=lambda i: boxes[i]):
        indices = list(members)
        for i, original in zip(indices, sorted(indices, key=lambda j: rotated[j])):
            source[i] = original
    values = {}
    for i in items:
        original = source[i]
        turn = int(rotated[original])
        values[f'r_{i}'] = turn
        short, long, height = boxes[i]
        extent = [long, short, height] if turn else [short, long, height]
        for a in range(3):
            lower = positions[original][a]
            values[f'p_{i}_{a}'] = lower
            upper = lower + extent[a]
            for j in items:
                if i != j:
                    values[f'b_{i}_{j}_{a}'] = int(upper > positions[source[j]][a])
    return values
