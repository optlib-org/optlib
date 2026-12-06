import itertools
import math
import random
import pyscipopt


parameter_schema = [
    {'name': 'matrix_order', 'type': 'integer', 'default': 50, 'minimum': 8, 'maximum': 400, 'role': 'size', 'description': 'Number of candidate facilities and unit-demand clients. A setting of 100 reproduces the reference dimensions.'},
    {'name': 'open_percent', 'type': 'integer', 'default': 10, 'minimum': 5, 'maximum': 40, 'role': 'difficulty', 'description': 'Target opening percentage. Use the smallest integer budget of at least two facilities that meets this percentage. At n=100 the default opens 10 facilities.'}
]

DATA_FIELDS = {
    'matrix_order': 'Positive integer n counting both candidate facilities and unit-demand clients.',
    'p': 'Number of facilities to open, from 1 through matrix_order inclusive.',
    'service_costs': 'service_costs[i][j] is the finite nonnegative cost in cost units of serving the unit demand of client j from facility i. The outer list has n facility rows, each containing n client entries.'
}

SOLUTION_FIELDS = {
    'open_facilities': 'Binary vector in facility index order, with 1 for each open facility and 0 for each closed facility.'
}


def _periodic(mask, n, periods):
    full = (1 << n) - 1
    return any((((mask << d) & full) | (mask >> (n - d))) == mask for d in periods)


def _order_prefixes(order, start, stop, periods):
    n = len(order)
    mask = sum(1 << i for i in order[:start])
    for t in range(start, stop):
        extended = mask | (1 << order[t])
        if _periodic(extended, n, periods):
            order[t], order[t + 1] = order[t + 1], order[t]
            extended = mask | (1 << order[t])
            if _periodic(extended, n, periods):
                return False
        mask = extended
    return True


def _cyclic_costs(sites, p, rng):
    n = len(sites)
    h = n - p
    k = (n + p - 1) // p
    if math.comb(n - 1, p - 1) * p * k > 16000000:
        return None
    order = list(range(n))
    rng.shuffle(order)
    periods = [d for d in range(1, n // 2 + 1) if n % d == 0]
    if not _order_prefixes(order, 0, k, periods):
        return None
    weights = [rng.randint(1, 7) for _ in range(k)]
    weights[-1] += 4 * k
    # Each mask contains the client shifts reached by a site at this rank.
    masks = [0] * n
    coverage = []
    for offset in order[:k]:
        masks = [mask | (1 << ((i - offset) % n)) for i, mask in enumerate(masks)]
        coverage.append(masks)
    best_score = -1
    best_count = 0
    best = []
    for rest in itertools.combinations(range(1, n), p - 1):
        score = 0
        for weight, row in zip(weights, coverage):
            served = row[0]
            for i in rest:
                served = served | row[i]
            score += weight * served.bit_count()
        if score > best_score:
            best_score = score
            best_count = 0
            best = [0, *rest]
        if score == best_score:
            best_count += 1
    # Exactly p translates of an aperiodic opening set contain site zero.
    if best_count != p or _periodic(sum(1 << i for i in best), n, periods):
        return None
    top = set(order[:k])
    for j in range(n):
        tail = [(i - j) % n for i in best]
        if top.isdisjoint(tail):
            break
    else:
        return None
    tail_set = set(tail)
    order = order[:k] + [i for i in order[k:] if i not in tail_set] + tail
    if not _order_prefixes(order, k, h - 1, periods):
        return None
    if not _order_prefixes(order, h, n - 1, periods):
        return None
    clients = list(range(n))
    rng.shuffle(clients)
    slopes = [rng.randint(1, 3) for _ in range(n)]
    ranks = [0] * n
    for rank, i in enumerate(order, 1):
        ranks[i] = rank
    minimum_rank = [min(ranks[(i + d) % n] for i in tail) for d in range(n)]
    totals = [sum(slopes[j] * minimum_rank[(t - j) % n] for j in range(n)) for t in range(n)]
    peak = max(totals)
    extra = [0] * n
    for t in range(1, n):
        extra[t] = extra[t - 1] + ((peak + 1) * weights[t - 1] if t <= k else 0)
    costs = [[0] * n for _ in range(n)]
    for j, client in enumerate(clients):
        for t, offset in enumerate(order):
            balance = peak - totals[j] if t >= h else 0
            costs[sites[(j + offset) % n]][client] = slopes[j] * (t + 1) + extra[t] + balance
    return costs


def _ring_without(ring, omitted):
    pos = ring.index(omitted)
    return ring[pos + 1:] + ring[:pos]


def _exchange_costs(sites, p, rng):
    n = len(sites)
    h = n - p
    base, outside = sites[:p], sites[p:]
    a, b = base[0], outside[0]
    swaps = [[None, None]] + [[a, v] for v in outside] + [[i, b] for i in base[1:]]
    left_ring, right_ring = outside + [a], base + [b]
    clients = list(range(n))
    rng.shuffle(left_ring)
    rng.shuffle(right_ring)
    rng.shuffle(clients)
    costs = [[0] * n for _ in range(n)]
    first = [0] * n
    jump = 5 * n * n + 1
    for t, (removed, added) in enumerate(swaps):
        j = clients[t]
        if removed is None or removed == a:
            left = _ring_without(left_ring, a if removed is None else added)
        else:
            left = [removed] + rng.sample(outside[1:], h - 1)
        if added is None or added == b:
            right = _ring_without(right_ring, b if added is None else removed)
        else:
            right = [added] + rng.sample(base[1:], p - 1)
        first[j] = left[0]
        for rank, i in enumerate(left + right[::-1], 1):
            costs[i][j] = rank + (jump if t < 2 and rank > h else 0)
    # Removing one base facility leaves either the cheapest or the second cheapest.
    totals = [0] * n
    for j in range(n):
        ranked = sorted(base, key=lambda i: costs[i][j])
        best, backup = costs[ranked[0]][j], costs[ranked[1]][j]
        totals[0] += best
        for t in range(1, n):
            removed, added = swaps[t]
            remaining = backup if removed == ranked[0] else best
            totals[t] += min(remaining, costs[added][j])
    shifts = [0] * n
    for t in range(1, n):
        removed, added = swaps[t]
        if removed == a:
            shifts[added] = totals[t] - totals[0]
        else:
            shifts[removed] = totals[1] - totals[t]
    offset = min(shifts)
    for j, i in enumerate(first):
        for v in range(n):
            if v != i:
                costs[v][j] += shifts[i] - offset
    return costs


def generate_data(seed: int, profile: dict) -> dict:
    rng = random.Random(seed)
    n = int(profile['matrix_order'])
    percent = int(profile['open_percent'])
    # Distinct protected prefixes of length n-1 would make every singleton optimal.
    p = max(2, (n * percent + 99) // 100)
    sites = list(range(n))
    rng.shuffle(sites)
    opened = set(sites[:p])
    witness = {f'y_{i}': int(i not in opened) for i in range(n)}
    costs = _cyclic_costs(sites, p, rng)
    if costs is None:
        costs = _exchange_costs(sites, p, rng)
    return {'matrix_order': n, 'p': p, 'service_costs': costs, 'feasibility_witness': witness}


def _client_order(costs, j):
    return sorted(range(len(costs)), key=lambda i: (costs[i][j], i))


def build_model(data: dict) -> pyscipopt.Model:
    n = data['matrix_order']
    h = n - data['p']
    costs = data['service_costs']
    model = pyscipopt.Model('pmedian')
    y = [model.addVar(name=f'y_{i}', vtype='B', lb=0, ub=1) for i in range(n)]
    model.addCons(pyscipopt.quicksum(y) == h, name='cardinality')
    objective = []
    for j in range(n):
        order = _client_order(costs, j)
        objective.append(costs[order[0]][j])
        prefix = y[order[0]]
        for k in range(1, h + 1):
            i = order[k - 1]
            if k >= 2:
                z = model.addVar(name=f'z_{j}_{k}', vtype='C', lb=0, ub=1)
                model.addCons(prefix + y[i] - z <= 1, name=f'closure_{j}_{k}')
                model.addCons(z <= prefix, name=f'prefix_{j}_{k}')
                model.addCons(z <= y[i], name=f'site_{j}_{k}')
                prefix = z
            objective.append((costs[order[k]][j] - costs[i][j]) * prefix)
    model.setObjective(pyscipopt.quicksum(objective), 'minimize')
    return model


def solution_from_model(data, values) -> dict:
    return {'open_facilities': [1 - round(values[f'y_{i}']) for i in range(data['matrix_order'])]}


def model_from_solution(data, solution) -> dict:
    n = data['matrix_order']
    h = n - data['p']
    closed = [1 - int(value) for value in solution['open_facilities']]
    values = {f'y_{i}': closed[i] for i in range(n)}
    for j in range(n):
        order = _client_order(data['service_costs'], j)
        prefix = closed[order[0]]
        for k in range(2, h + 1):
            prefix = prefix * closed[order[k - 1]]
            values[f'z_{j}_{k}'] = prefix
    return values
