import math
import random
from pyscipopt import Model, quicksum
from pyscipopt.recipes.nonlinear import set_nonlinear_objective


parameter_schema = [
    {'name': 'num_assignment_groups', 'type': 'integer', 'default': 16, 'minimum': 4, 'maximum': 128, 'role': 'size', 'description': 'Number of retained duplex circuits.'},
    {'name': 'tightening_probability', 'type': 'number', 'default': 0.55, 'minimum': 0, 'maximum': 1, 'role': 'difficulty', 'description': 'Probability of increasing a retained interference threshold by 64 frequency units.'}
]

# Synthetic reconstruction. Each row is a complete domain in frequency units.
DOMAIN_CATALOG = [
    [16, 30, 44, 58, 72, 86, 100, 114, 128, 142,
     254, 268, 282, 296, 310, 324, 338, 352, 366, 380,
     414, 428, 442, 456, 470, 484, 498, 512, 526, 540,
     652, 666, 680, 694, 708, 722, 736, 750, 764, 778],
    [44, 58, 72, 86, 100, 114, 128, 142, 156, 170,
     282, 296, 310, 324, 338, 352, 366, 380, 394, 408,
     442, 456, 470, 484, 498, 512, 526, 540, 554, 568,
     680, 694, 708, 722, 736, 750, 764, 778, 792, 806]
]

DATA_FIELDS = {
    'num_assignment_groups': 'Number of retained physical duplex circuits, in groups.',
    'link_ids': 'Original directed-link identifiers in increasing order.',
    'assignment_groups': 'Row g gives the original link IDs of the representative and reverse directions of retained circuit g, in that order.',
    'frequency_domains': 'Entry str(i) lists the distinct allowed frequencies for directed link i in increasing order, in integer frequency units.',
    'duplex_separations': 'Entry g gives the mandatory absolute frequency difference between the two directions of circuit g, in frequency units.',
    'constraint_endpoints': 'Row r gives the two original directed-link IDs compared by weighted rule r.',
    'constraint_operators': 'Entry r is the comparison > or = between the absolute endpoint frequency difference and the deviation for rule r.',
    'constraint_deviations': 'Entry r is the comparison threshold for weighted rule r, in integer frequency units.',
    'interference_costs': 'Entry r is the cost of violating weighted rule r once, in objective cost units.',
    'link_sites': 'Entry str(i) gives the transmitting and receiving relay-site IDs of directed link i, in that order.',
    'service_classes': 'Entry g is the integer service priority of retained circuit g, from 0 through 3 with 3 highest.'
}

SOLUTION_FIELDS = {
    'frequency_selected': 'Binary entry [g][a] selects entry a of the increasing representative domain of circuit g and its unique matching reverse frequency.'
}


def _name(g, a):
    return f'x_{g}_{a}'


def _partners(domain, reverse_domain, separation):
    available = set(reverse_domain)
    matches = []
    for f in domain:
        partner, = [v for v in (f - separation, f + separation) if v in available]
        matches.append(partner)
    return matches


def _connected(block, neighbors):
    root = min(block)
    seen = {root}
    stack = [root]
    while stack:
        u = stack.pop()
        for v in neighbors[u]:
            if v in block and v not in seen:
                seen.add(v)
                stack.append(v)
    return len(seen) == len(block)


def _extract(n, records, rng):
    circuits = set(range(2 * n))
    neighbors = [set() for _ in range(2 * n)]
    edges = []
    for i, j, deviation, cost in records:
        u, v = (i - 1) // 2, (j - 1) // 2
        neighbors[u].add(v)
        neighbors[v].add(u)
        edges.append([u, v, cost])

    def cut(block):
        return sum(cost for u, v, cost in edges if (u in block) != (v in block))

    block = set(range(n))
    best = block
    score = best_score = cut(block)
    steps = 20 * n
    for step in range(steps):
        u = rng.choice(sorted(block))
        v = rng.choice(sorted(circuits - block))
        candidate = (block - {u}) | {v}
        if not _connected(candidate, neighbors) or not _connected(circuits - candidate, neighbors):
            continue
        new_score = cut(candidate)
        temperature = 1000.0 ** (1.0 - step / (steps - 1))
        if new_score <= score or rng.random() < math.exp((score - new_score) / temperature):
            block, score = candidate, new_score
            if score < best_score:
                best, best_score = block, score
    return sorted(best if 0 in best else circuits - best)


def generate_data(seed: int, profile: dict) -> dict:
    rng = random.Random(seed)
    n = int(profile['num_assignment_groups'])
    probability = float(profile['tightening_probability'])
    total = 2 * n
    separation = 238

    # The lower frequency uniquely identifies a duplex pair across both records.
    lower = []
    for domain in DOMAIN_CATALOG:
        partners = _partners(domain, domain, separation)
        lower.append([f for f, h in zip(domain, partners) if f < h])
    shared = sorted(set(lower[0]).intersection(lower[1]))
    slots = [shared + [f for f in row if f not in shared] for row in lower]
    order = list(range(len(slots[0])))
    rng.shuffle(order)

    sites, planted, domains = {}, {}, {}
    for t in range(total):
        row = t % len(DOMAIN_CATALOG)
        # Shared pairs occupy identical positions. Different positions have disjoint endpoints.
        low = slots[row][order[t % len(order)]]
        pair = [low, low + separation]
        direction = rng.randrange(2)
        i, j = str(2 * t + 1), str(2 * t + 2)
        planted[i], planted[j] = pair[direction], pair[1 - direction]
        domains[i] = DOMAIN_CATALOG[row].copy()
        domains[j] = DOMAIN_CATALOG[row].copy()
        site = t // 4
        sites[i], sites[j] = [site, site + 1], [site + 1, site]

    classes = [rng.randrange(4) for _ in range(total)]
    records = []
    for t in range(total):
        for u in range(t + 1, min(total, 4 * (t // 4 + 2))):
            cost = 10 ** min(classes[t], classes[u])
            for d in range(2):
                for e in range(2):
                    protected = u == t + 1 and d == 0 and e == 0
                    if not protected and rng.random() >= 0.70:
                        continue
                    i, j = 2 * t + 1 + d, 2 * u + 1 + e
                    distance = abs(planted[str(i)] - planted[str(j)])
                    deviation = 3 * distance // 4
                    if rng.random() < probability:
                        deviation += 64
                    records.append([i, j, deviation, cost])

    kept = _extract(n, records, rng)
    groups = [[2 * t + 1, 2 * t + 2] for t in kept]
    links = [i for group in groups for i in group]
    members = set(links)
    induced = [r for r in records if r[0] in members and r[1] in members]
    witness = {}
    for g, (rep, rev) in enumerate(groups):
        for a, f in enumerate(domains[str(rep)]):
            witness[_name(g, a)] = int(f == planted[str(rep)])
    return {
        'num_assignment_groups': n,
        'link_ids': links,
        'assignment_groups': groups,
        'frequency_domains': {str(i): domains[str(i)] for i in links},
        'duplex_separations': [separation for _ in kept],
        'constraint_endpoints': [r[:2] for r in induced],
        'constraint_operators': ['>' for _ in induced],
        'constraint_deviations': [r[2] for r in induced],
        'interference_costs': [r[3] for r in induced],
        'link_sites': {str(i): sites[str(i)] for i in links},
        'service_classes': [classes[t] for t in kept],
        'feasibility_witness': witness
    }


def _failed(distance, operator, deviation):
    return distance <= deviation if operator == '>' else distance != deviation


def build_model(data: dict) -> Model:
    model = Model('duplex')
    domains = data['frequency_domains']
    frequencies, start = {}, {}
    variables = []
    for g, (rep, rev) in enumerate(data['assignment_groups']):
        i, j = str(rep), str(rev)
        start[i] = start[j] = len(variables)
        frequencies[i] = domains[i]
        frequencies[j] = _partners(domains[i], domains[j], data['duplex_separations'][g])
        choices = [model.addVar(name=_name(g, a), vtype='B', lb=0, ub=1) for a in range(len(domains[i]))]
        model.addCons(quicksum(choices) == 1, name=f'assign_{g}')
        variables.extend(choices)

    linear = [0] * len(variables)
    quadratic = [{} for _ in variables]
    for r, (left, right) in enumerate(data['constraint_endpoints']):
        i, j = str(left), str(right)
        if start[i] > start[j]:
            i, j = j, i
        operator = data['constraint_operators'][r]
        deviation = data['constraint_deviations'][r]
        cost = data['interference_costs'][r]
        if start[i] == start[j]:
            for a, (f, h) in enumerate(zip(frequencies[i], frequencies[j])):
                if _failed(abs(f - h), operator, deviation):
                    linear[start[i] + a] += cost
        else:
            for a, f in enumerate(frequencies[i]):
                row = quadratic[start[i] + a]
                for k, h in enumerate(frequencies[j], start[j]):
                    if _failed(abs(f - h), operator, deviation):
                        row[k] = row.get(k, 0) + cost

    unary = quicksum(w * variables[k] for k, w in enumerate(linear) if w)
    pairwise = quicksum(w * variables[k] * variables[m] for k, row in enumerate(quadratic) for m, w in row.items())
    set_nonlinear_objective(model, unary + pairwise, 'minimize')
    return model


def solution_from_model(data, values) -> dict:
    selected = []
    for g, (rep, rev) in enumerate(data['assignment_groups']):
        choices = range(len(data['frequency_domains'][str(rep)]))
        selected.append([int(values[_name(g, a)] > 0.5) for a in choices])
    return {'frequency_selected': selected}


def model_from_solution(data, solution) -> dict:
    values = {}
    for g, (rep, rev) in enumerate(data['assignment_groups']):
        for a in range(len(data['frequency_domains'][str(rep)])):
            values[_name(g, a)] = solution['frequency_selected'][g][a]
    return values
