import math
import random
from collections import deque
from pyscipopt import Model, quicksum


DATA_FIELDS = {
    'county_count': 'Number of counties in the synthetic state, in counties.',
    'counties': 'County identifiers in representative-selection order, one identifier per county.',
    'county_edges': 'Sorted list of [a, b] county identifiers with a < b sharing a positive-length border, one pair per undirected adjacency.',
    'county_populations': 'Population in persons for each county, in counties order.',
    'district_count': 'Statewide number of districts in the selected chamber, in districts.',
    'min_district_population': 'Inclusive lower population bound, in persons per district.',
    'max_district_population': 'Inclusive upper population bound, in persons per district.',
    'reference_case': 'Name of the state and chamber supplying the district count and population scale.',
    'tracts': 'Row-major list of [row, column, county identifier, rural weight, population] for unit-square tracts. Coordinates are zero-based in cell widths, rural weight is unitless, and population is in persons.',
    'county_centers': 'Seed tract [row, column] for each county in counties order, in zero-based cell coordinates.',
    'metro_centers': 'Urban center tracts [row, column] in sampled order, in zero-based cell coordinates.'
}

SOLUTION_FIELDS = {
    'county_assignment': 'Binary matrix indexed by county position i then root position j. One assigns i to j, diagonal ones select roots, and entries with i < j are zero.',
    'cluster_district_counts': 'Allocated districts at each candidate root in counties order, positive for selected roots and zero elsewhere.'
}

REFERENCE_CASES = [
    ['Oregon congressional', 6, 702679, 709740],
    ['Oregon State House', 60, 67090, 74151],
    ['Texas State House', 150, 184589, 204018]
]


def _neighbors(t, width, size):
    if t % width > 0:
        yield t - 1
    if t % width < width - 1 and t + 1 < size:
        yield t + 1
    if t >= width:
        yield t - width
    if t + width < size:
        yield t + width


def _county_map(size, width, seeds):
    owner = [-1] * size
    queue = deque(seeds)
    for county, t in enumerate(seeds):
        owner[t] = county
    while queue:
        t = queue.popleft()
        for v in _neighbors(t, width, size):
            if owner[v] == -1:
                owner[v] = owner[t]
                queue.append(v)

    borders = [set() for _ in seeds]
    for t, county in enumerate(owner):
        for v in _neighbors(t, width, size):
            if county < owner[v]:
                borders[county].add(owner[v])
    edges = [[a, b] for a in range(len(seeds)) for b in sorted(borders[a])]
    return owner, edges


def _tract_populations(width, rural, metros, total):
    height = (len(rural) + width - 1) // width
    # A common integer scale makes equal fractional remainders tie exactly.
    bases = {1 + r*r + c*c for r in range(height) for c in range(width)}
    scale = math.lcm(*bases) ** 2
    urban = [[100 * scale // (1 + r*r + c*c)**2 for c in range(width)] for r in range(height)]
    weights = []
    for t, baseline in enumerate(rural):
        r, c = divmod(t, width)
        weights.append(baseline * scale + sum(urban[abs(r-a)][abs(c-b)] for a, b in metros))
    denominator = sum(weights)
    persons = []
    remainders = []
    for weight in weights:
        whole, remainder = divmod(total * weight, denominator)
        persons.append(whole)
        remainders.append(remainder)
    order = [t for _, t in sorted((-remainder, t) for t, remainder in enumerate(remainders))]
    for t in order[:total - sum(persons)]:
        persons[t] += 1
    return persons


def generate_data(seed: int, profile: dict) -> dict:
    rng = random.Random(seed)
    n = int(profile['county_count'])
    case = int(profile['case_id'])
    bp = int(profile['deviation_bp'])
    one_person = profile['one_person']
    label, k, ref_low, ref_high = REFERENCE_CASES[case]
    total = (k * (ref_low + ref_high) + 1) // 2
    witness = {f'x_{i}_{j}': int(j == 0) for i in range(n) for j in range(i + 1)}
    witness.update({f'y_{j}': k if j == 0 else 0 for j in range(n)})

    size = 16 * n
    width = math.isqrt(size - 1) + 1
    seeds = rng.sample(range(size), n)
    owner, edges = _county_map(size, width, seeds)
    centers = [list(divmod(t, width)) for t in seeds]
    metros = [list(divmod(t, width)) for t in rng.sample(range(size), (n + 29) // 30)]
    rural = [rng.randint(1, 4) for _ in range(size)]
    persons = _tract_populations(width, rural, metros, total)
    tracts = []
    populations = [0] * n
    for t, county in enumerate(owner):
        r, c = divmod(t, width)
        tracts.append([r, c, county, rural[t], persons[t]])
        populations[county] += persons[t]

    if case == 0 and one_person:
        lower = total // k
        upper = (total + k - 1) // k
    else:
        denominator = 10000 * k
        lower = ((10000 - bp) * total + denominator - 1) // denominator
        upper = (10000 + bp) * total // denominator
    return {
        'county_count': n, 'counties': list(range(n)), 'county_edges': edges,
        'county_populations': populations, 'district_count': k,
        'min_district_population': lower, 'max_district_population': upper,
        'reference_case': label, 'tracts': tracts, 'county_centers': centers,
        'metro_centers': metros, 'feasibility_witness': witness
    }


def build_model(data: dict) -> Model:
    n = data['county_count']
    k = data['district_count']
    p = data['county_populations']
    lower = data['min_district_population']
    upper = data['max_district_population']
    position = {county: i for i, county in enumerate(data['counties'])}
    edges = [[position[a], position[b]] for a, b in data['county_edges']]
    model = Model('CountyClusters')
    x = [[model.addVar(name=f'x_{i}_{j}', vtype='B', lb=0, ub=1) for j in range(i + 1)] for i in range(n)]
    y = [model.addVar(name=f'y_{j}', vtype='I', lb=0, ub=k) for j in range(n)]
    for i in range(n):
        model.addCons(quicksum(x[i]) == 1, name=f'assign_{i}')
    model.addCons(quicksum(y) == k, name='districts')
    for j in range(n):
        root = x[j][j]
        model.addCons(y[j] >= root, name=f'minimum_{j}')
        model.addCons(y[j] <= k * root, name=f'activation_{j}')
        population = quicksum(p[i] * x[i][j] for i in range(j, n))
        model.addCons(population >= lower * y[j], name=f'lowerpop_{j}')
        model.addCons(population <= upper * y[j], name=f'upperpop_{j}')
        for i in range(j + 1, n):
            model.addCons(x[i][j] <= root, name=f'membership_{i}_{j}')

        capacity = n - 1 - j
        incoming = [[] for _ in range(n)]
        outgoing = [[] for _ in range(n)]
        for a, b in edges:
            if a >= j and b >= j:
                for u, v in ((a, b), (b, a)):
                    flow = model.addVar(name=f'f_{u}_{v}_{j}', vtype='C', lb=0, ub=capacity)
                    outgoing[u].append(flow)
                    incoming[v].append(flow)
        for i in range(j, n):
            if outgoing[i]:
                sent = quicksum(outgoing[i])
                model.addCons(sent <= capacity * x[i][j], name=f'dispatch_{i}_{j}')
                if i > j:
                    model.addCons(quicksum(incoming[i]) - sent == x[i][j], name=f'balance_{i}_{j}')
            elif i > j:
                model.addCons(x[i][j] == 0, name=f'balance_{i}_{j}')
    model.setObjective(quicksum(x[j][j] for j in range(n)), 'maximize')
    return model


def solution_from_model(data: dict, values: dict) -> dict:
    n = data['county_count']
    assignment = [[round(values[f'x_{i}_{j}']) for j in range(i + 1)] + [0] * (n - i - 1) for i in range(n)]
    return {'county_assignment': assignment, 'cluster_district_counts': [round(values[f'y_{j}']) for j in range(n)]}


def model_from_solution(data: dict, solution: dict) -> dict:
    n = data['county_count']
    assignment = solution['county_assignment']
    counts = solution['cluster_district_counts']
    values = {f'x_{i}_{j}': assignment[i][j] for i in range(n) for j in range(i + 1)}
    values.update({f'y_{j}': counts[j] for j in range(n)})
    return values
