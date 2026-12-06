import random
import pyscipopt


DATA_FIELDS = {
    'num_boats': 'Number of boats in the fleet, each with one indivisible crew. Boat index b denotes published boat number b+1 for the published fleet.',
    'num_periods': 'Number of successive half-hour periods, indexed chronologically from zero.',
    'boat_capacities': 'boat_capacities[b] is the maximum number of people aboard boat b when hosting, in ascending boat order.',
    'crew_sizes': 'crew_sizes[b] is the number of people in the crew of boat b, in ascending boat order.'
}

SOLUTION_FIELDS = {
    'is_host': 'is_host[b] is 1 if boat b hosts throughout the party and 0 if its crew visits other boats.',
    'guest_visits': 'guest_visits[g][j][t] is 1 if the entire crew of boat g visits boat j in half-hour period t and 0 otherwise. All three indices start at zero.'
}

CAPACITIES = [6, 8, 12, 12, 12, 12, 12, 10, 10, 10, 10, 10, 8, 8, 8, 12, 8, 8, 8, 8, 8, 8, 7, 7, 7, 7, 7, 7, 6, 6, 6, 6, 6, 6, 6, 6, 6, 6, 9, 0, 0, 0]
CREWS = [2, 2, 2, 2, 4, 4, 4, 1, 2, 2, 2, 3, 4, 2, 3, 6, 2, 2, 4, 2, 4, 5, 4, 4, 2, 2, 4, 5, 2, 4, 2, 2, 2, 2, 2, 2, 4, 5, 7, 2, 3, 4]


def _destinations(data):
    crews = data['crew_sizes']
    caps = data['boat_capacities']
    return [[j for j, cap in enumerate(caps) if j != g and size + crews[j] <= cap]
            for g, size in enumerate(crews)]


def _encode(data, hosts, visit):
    n = data['num_boats']
    periods = range(data['num_periods'])
    values = {f'h_{g}': int(hosts[g]) for g in range(n)}
    codes = [[(n + g + 1) * int(hosts[g]) for t in periods] for g in range(n)]
    for g, destinations in enumerate(_destinations(data)):
        for j in destinations:
            for t in periods:
                assigned = int(visit(g, j, t))
                values[f'x_{g}_{j}_{t}'] = assigned
                codes[g][t] += (j + 1) * assigned
    for g in range(n):
        for k in range(g + 1, n):
            for t in periods:
                delta = codes[g][t] - codes[k][t]
                values[f'm_{g}_{k}_{t}'] = int(delta == 0)
                values[f's_{g}_{k}_{t}'] = int(delta > 0)
    return values


def generate_data(seed: int, profile: dict) -> dict:
    n = int(profile['num_boats'])
    rounds = int(profile['num_periods'])
    published = n == 42
    hosts = [int(not published or g < 39) for g in range(n)]
    if published:
        capacities = CAPACITIES.copy()
        crews = CREWS.copy()
    else:
        rng = random.Random(seed)
        large_count = max(1, (5 * n + 19) // 39)
        large = list(range(2, 7))
        other = [b for b in range(39) if b not in large]
        rows = [rng.choice(large) for _ in range(large_count)]
        rows.extend(rng.choice(other) for _ in range(n - large_count))
        rng.shuffle(rows)
        capacities = [CAPACITIES[b] for b in rows]
        crews = [CREWS[b] for b in rows]
    data = {'num_boats': n, 'num_periods': rounds,
            'boat_capacities': capacities, 'crew_sizes': crews}

    def witness_visit(g, j, t):
        return hosts[g] == 0 and j == 2 + (t + g - 39) % 8

    data['feasibility_witness'] = _encode(data, hosts, witness_visit)
    return data


def build_model(data: dict) -> pyscipopt.Model:
    model = pyscipopt.Model('ProgressiveParty')
    qsum = pyscipopt.quicksum
    n = data['num_boats']
    periods = range(data['num_periods'])
    caps = data['boat_capacities']
    crews = data['crew_sizes']
    h = [model.addVar(name=f'h_{b}', vtype='B', lb=0, ub=int(caps[b] >= crews[b]))
         for b in range(n)]
    d = [[model.addVar(name=f'd_{g}_{t}', vtype='C', lb=1, ub=2 * n)
          for t in periods] for g in range(n)]
    loads = [[[] for t in periods] for j in range(n)]
    for g, destinations in enumerate(_destinations(data)):
        assignments = [[h[g]] for t in periods]
        codes = [[(n + g + 1) * h[g]] for t in periods]
        for j in destinations:
            visits = []
            for t in periods:
                x = model.addVar(name=f'x_{g}_{j}_{t}', vtype='B', lb=0, ub=1)
                model.addCons(x <= h[j], name=f'link_{g}_{j}_{t}')
                visits.append(x)
                assignments[t].append(x)
                codes[t].append((j + 1) * x)
                loads[j][t].append(crews[g] * x)
            model.addCons(qsum(visits) <= 1, name=f'revisit_{g}_{j}')
        for t in periods:
            model.addCons(qsum(assignments[t]) == 1, name=f'assignment_{g}_{t}')
            model.addCons(d[g][t] == qsum(codes[t]), name=f'destination_{g}_{t}')
    for j in range(n):
        for t in periods:
            terms = loads[j][t]
            if terms:
                model.addCons(qsum(terms) <= (caps[j] - crews[j]) * h[j],
                              name=f'capacity_{j}_{t}')
    span = 2 * n - 1
    for g in range(n):
        for k in range(g + 1, n):
            meetings = []
            for t in periods:
                idx = f'{g}_{k}_{t}'
                m = model.addVar(name=f'm_{idx}', vtype='B', lb=0, ub=1)
                s = model.addVar(name=f's_{idx}', vtype='B', lb=0, ub=1)
                delta = d[g][t] - d[k][t]
                model.addCons(s + m <= 1, name=f'comparison_{idx}')
                model.addCons(delta >= s - span * (1 - s - m), name=f'lower_{idx}')
                model.addCons(delta <= span * s - (1 - s - m), name=f'upper_{idx}')
                meetings.append(m)
            model.addCons(qsum(meetings) <= 1, name=f'meeting_{g}_{k}')
    model.setObjective(qsum(h), 'minimize')
    return model


def solution_from_model(data, values) -> dict:
    n = data['num_boats']
    periods = range(data['num_periods'])
    hosts = [int(round(values[f'h_{b}'])) for b in range(n)]
    visits = [[[0 for t in periods] for j in range(n)] for g in range(n)]
    for g, destinations in enumerate(_destinations(data)):
        for j in destinations:
            for t in periods:
                visits[g][j][t] = int(round(values[f'x_{g}_{j}_{t}']))
    return {'is_host': hosts, 'guest_visits': visits}


def model_from_solution(data, solution) -> dict:
    visits = solution['guest_visits']
    return _encode(data, solution['is_host'], lambda g, j, t: visits[g][j][t])
