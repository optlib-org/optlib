import bisect
import itertools
import math
import random
import pyscipopt


parameter_schema = [
    {'name': 'patterns', 'type': 'integer', 'default': 1372, 'minimum': 76, 'maximum': 10976, 'role': 'size', 'description': 'Number of distinct wheel patterns in the catalogue.'},
    {'name': 'extra_alternatives', 'type': 'integer', 'default': 0, 'minimum': -2, 'maximum': 4, 'role': 'difficulty', 'description': 'Additive change in many-pattern patch length, in cells, within the geometric limits of 3 and 19.'}
]

DATA_FIELDS = {
    'catalogue': 'catalogue[j-1][k] is the number of triangle subdivisions at cyclic spoke k of pattern ID j, in the least rotation or reflected rotation of its six counts.',
    'atlas': 'atlas[v][u] is the 1-based pattern ID installed at the hub of the cell with zero-based axial coordinates (u,v).',
    'cases': 'cases[i-1] gives the zero-based axial start u,v, the unit axial step du,dv and the length in cells of case i, including its start.'
}

SOLUTION_FIELDS = {
    'selected_patterns': 'List of distinct 1-based catalogue IDs selected to cover the cases. Its length is the objective value.'
}

DIRECTIONS = ((1, 0), (-1, 0), (0, 1), (0, -1), (1, -1), (-1, 1))
PROBABILITIES = (0, .05, .15, .25, .50, .75, .85, .95, .975, 1)
LENGTHS = (3, 3, 3.5, 5, 7, 9, 10, 13, 14, 19)


def _catalogue(rng, n):
    pool = []
    for first in range(8):
        for tail in itertools.product(range(first, 8), repeat=5):
            word = (first,) + tail
            reverse = word[::-1]
            if all(word <= seq[k:] + seq[:k] for seq in (word, reverse) for k in range(6)):
                pool.append(list(word))
    return rng.sample(pool, n)


def _atlas(rng, n, side):
    atlas = [[0] * side for _ in range(side)]
    occurrences = [[] for _ in range(n + 1)]
    boundary = 2 * side // 5
    for start, stop in ((0, boundary), (boundary, side)):
        ids = list(range(1, n + 1))
        rng.shuffle(ids)
        sites = [[] for _ in range(19)]
        for v in range(start, stop):
            for u in range(side):
                sites[(u + 2 * v) % 19].append(v * side + u)
        for residue, cells in enumerate(sites):
            ranked = ids[residue::19]
            rng.shuffle(cells)
            if start == 0:
                # The catalogue survey represents every local type at comparable frequency.
                copies, remainder = divmod(len(cells), len(ranked))
                installed = ranked * copies + rng.sample(ranked, remainder)
            else:
                # The recurrence survey includes many copies of its common neighborhoods.
                weights = [1 + 260 * (r / (len(ranked) - 1)) ** 15
                           for r in range(len(ranked))]
                installed = rng.choices(ranked, weights=weights, k=len(cells))
            for cell, j in zip(cells, installed):
                v, u = divmod(cell, side)
                atlas[v][u] = j
                occurrences[j].append(cell)
    return atlas, occurrences


def _many_length(rng, extra):
    p = rng.random()
    k = bisect.bisect_right(PROBABILITIES, p) - 1
    fraction = (p - PROBABILITIES[k]) / (PROBABILITIES[k + 1] - PROBABILITIES[k])
    base = round(LENGTHS[k] + fraction * (LENGTHS[k + 1] - LENGTHS[k]))
    return max(3, min(19, base + extra))


def _case(rng, atlas, cell, length):
    side = len(atlas)
    v, u = divmod(cell, side)
    directions = []
    for du, dv in DIRECTIONS:
        if 0 <= u + 18 * du < side and 0 <= v + 18 * dv < side:
            ids = {atlas[v + t * dv][u + t * du] for t in range(19)}
            if len(ids) == 19:
                directions.append((du, dv))
    du, dv = rng.choice(directions)
    return {'u': u, 'v': v, 'du': du, 'dv': dv, 'length': length}


def generate_data(seed: int, profile: dict) -> dict:
    n = int(profile['patterns'])
    extra = int(profile['extra_alternatives'])
    rng = random.Random(seed)
    witness = {f'x_{j}': 1 for j in range(1, n + 1)}
    catalogue = _catalogue(rng, n)
    side = max(39, 1 + math.isqrt(8 * n - 1))
    atlas, occurrences = _atlas(rng, n, side)
    cases = []
    for i in range(round(4542 * n / 1372)):
        cell = rng.choice(occurrences[i + 1]) if i < n else rng.randrange(side * side)
        cases.append(_case(rng, atlas, cell, _many_length(rng, extra)))
    for _ in range(round(285 * n / 1372)):
        cases.append(_case(rng, atlas, rng.randrange(side * side), 2))
    rarity_order = list(range(1, n + 1))
    rng.shuffle(rarity_order)
    rarity_order.sort(key=lambda j: len(occurrences[j]))
    for j in rng.sample(rarity_order[:n // 2], round(117 * n / 1372)):
        cases.append(_case(rng, atlas, rng.choice(occurrences[j]), 1))
    rng.shuffle(cases)
    return {'catalogue': catalogue, 'atlas': atlas, 'cases': cases, 'feasibility_witness': witness}


def build_model(data: dict) -> pyscipopt.Model:
    model = pyscipopt.Model('seymour')
    x = [model.addVar(name=f'x_{j}', vtype='B', lb=0, ub=1)
         for j in range(1, len(data['catalogue']) + 1)]
    model.setObjective(pyscipopt.quicksum(x), 'minimize')
    atlas = data['atlas']
    for i, case in enumerate(data['cases'], 1):
        u, v = case['u'], case['v']
        du, dv = case['du'], case['dv']
        ids = sorted({atlas[v + t * dv][u + t * du] for t in range(case['length'])})
        terms = [x[j - 1] for j in ids]
        if terms:
            family = {1: 'force', 2: 'pair'}.get(len(terms), 'cover')
            model.addCons(pyscipopt.quicksum(terms) >= 1, name=f'{family}_{i}')
    return model


def solution_from_model(data, values) -> dict:
    ids = range(1, len(data['catalogue']) + 1)
    return {'selected_patterns': [j for j in ids if values[f'x_{j}'] > .5]}


def model_from_solution(data, solution) -> dict:
    selected = set(solution['selected_patterns'])
    return {f'x_{j}': int(j in selected) for j in range(1, len(data['catalogue']) + 1)}