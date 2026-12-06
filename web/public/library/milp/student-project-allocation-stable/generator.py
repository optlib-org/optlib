import heapq
import random
from pyscipopt import Model, quicksum


parameter_schema = [
    {'name': 'student_tens', 'type': 'integer', 'default': 10, 'minimum': 2, 'maximum': 250, 'role': 'size', 'description': 'Number of groups of ten students.'},
    {'name': 'list_setting', 'type': 'integer', 'default': 1, 'minimum': 1, 'maximum': 10, 'role': 'difficulty', 'description': 'One selects variable lengths from two through five. Larger values give the exact common length.'},
    {'name': 'lecturer_order', 'type': 'integer', 'default': 0, 'minimum': 0, 'maximum': 2, 'role': 'data', 'description': 'Zero selects random order, one ascending applicant count, and two descending applicant count.'}
]

DATA_FIELDS = {
    'num_students': 'Number of students in persons, with zero-based student IDs i.',
    'num_projects': 'Number of projects, with zero-based project IDs j.',
    'num_lecturers': 'Number of lecturers in persons, with zero-based lecturer IDs k.',
    'student_preferences': 'Entry [i][r] is the acceptable project ID at zero-based preference position r for student i, best first.',
    'lecturer_preferences': 'Entry [k][r] is the project ID at zero-based preference position r for lecturer k, best first. These nonempty portfolios partition the projects.',
    'project_capacities': 'Entry [j] is the capacity of project j in student places.',
    'lecturer_capacities': 'Entry [k] is the capacity of lecturer k in students supervised across all offered projects.'
}

SOLUTION_FIELDS = {
    'student_project_assignment': 'Binary entry [i][r] is one when student i receives the project at position r of their preference list. An all-zero row leaves the student unassigned.'
}


def _draw_unlisted(rng, count, listed):
    # Map a uniform rank among the remaining IDs to the corresponding project ID.
    project = rng.randrange(count - len(listed))
    for used in sorted(listed):
        if used > project:
            break
        project += 1
    return project


def generate_data(seed: int, profile: dict) -> dict:
    rng = random.Random(seed)
    tens = int(profile['student_tens'])
    setting = int(profile['list_setting'])
    order = int(profile['lecturer_order'])
    n, m, lecturers = 10 * tens, 5 * tens, 2 * tens

    ids = list(range(m))
    rng.shuffle(ids)
    portfolios = [[j] for j in ids[:lecturers]]
    for j in ids[lecturers:]:
        portfolios[rng.randrange(lecturers)].append(j)
    owner = [0] * m
    for k, projects in enumerate(portfolios):
        for j in projects:
            owner[j] = k

    capacity = [1] * m
    for _ in range(11 * tens - m):
        capacity[rng.randrange(m)] += 1
    supervision = []
    for projects in portfolios:
        places = [capacity[j] for j in projects]
        supervision.append(rng.randint(max(places), sum(places)))

    preferences = []
    applicants = [0] * m
    for _ in range(n):
        length = rng.randint(2, 5) if setting == 1 else setting
        first = rng.randrange(m)
        row = [first]
        portfolio = portfolios[owner[first]]
        for _ in range(1, length):
            nearby = [j for j in portfolio if j not in row]
            if nearby and rng.random() < 0.5:
                row.append(rng.choice(nearby))
            else:
                row.append(_draw_unlisted(rng, m, row))
        preferences.append(row)
        for j in row:
            applicants[j] += 1
    for projects in portfolios:
        rng.shuffle(projects)
        if order:
            projects.sort(key=lambda j: applicants[j], reverse=(order == 2))

    return {
        'num_students': n, 'num_projects': m, 'num_lecturers': lecturers,
        'student_preferences': preferences, 'lecturer_preferences': portfolios,
        'project_capacities': capacity, 'lecturer_capacities': supervision
    }


def _applicants(data):
    applicants = [[] for _ in range(data['num_projects'])]
    for i, row in enumerate(data['student_preferences']):
        for j in row:
            applicants[j].append(i)
    return applicants


def _shared_choices(i, row, applicants):
    # Each yielded position has at least one strictly worse acceptable project.
    for r, b in enumerate(row[:-1]):
        for h in applicants[b]:
            if h != i:
                yield r, b, h


def _binary(model, name):
    return model.addVar(name=name, vtype='B', lb=0, ub=1)


def build_model(data: dict) -> Model:
    n, m = data['num_students'], data['num_projects']
    preferences = data['student_preferences']
    portfolios = data['lecturer_preferences']
    capacity, supervision = data['project_capacities'], data['lecturer_capacities']
    applicants = _applicants(data)
    model = Model('MAXSPAP')
    x = [{j: _binary(model, f'x_{i}_{j}') for j in row} for i, row in enumerate(preferences)]
    alpha = [_binary(model, f'alpha_{j}') for j in range(m)]
    delta = [_binary(model, f'delta_{k}') for k in range(data['num_lecturers'])]
    v = [model.addVar(name=f'v_{i}', vtype='I', lb=1, ub=n) for i in range(n)]

    for i, row in enumerate(x):
        terms = list(row.values())
        if terms:
            model.addCons(quicksum(terms) <= 1, name=f'assignment_{i}')
    load = []
    for j, students in enumerate(applicants):
        terms = [x[i][j] for i in students]
        total = quicksum(terms) if terms else 0
        load.append(total)
        if terms:
            model.addCons(total <= capacity[j], name=f'project_capacity_{j}')
        model.addCons(capacity[j] * alpha[j] >= capacity[j] - total, name=f'project_vacancy_{j}')

    owner, rank, eta = [0] * m, [0] * m, [None] * m
    for k, projects in enumerate(portfolios):
        limit = supervision[k]
        prefix_load = 0
        for r, j in enumerate(projects):
            owner[j], rank[j] = k, r
            prefix_load = prefix_load + load[j]
            eta[j] = _binary(model, f'eta_{j}_{k}')
            model.addCons(limit * eta[j] >= limit - prefix_load, name=f'ranked_capacity_{j}_{k}')
        if any(applicants[j] for j in projects):
            model.addCons(prefix_load <= limit, name=f'lecturer_capacity_{k}')
        model.addCons(limit * delta[k] >= limit - prefix_load, name=f'lecturer_vacancy_{k}')

    for i, row in enumerate(preferences):
        for r, j in enumerate(row):
            k = owner[j]
            same = [q for q in row if owner[q] == k]
            worse = [x[i][q] for q in same if rank[q] > rank[j]]
            gamma = quicksum(worse) if worse else 0
            beta = quicksum(x[i][q] for q in same)
            theta = 1 - quicksum(x[i][q] for q in row[:r + 1])
            model.addCons(theta + alpha[j] + gamma <= 2, name=f'internal_transfer_{i}_{j}')
            outside = theta + alpha[j] + 1 - beta
            model.addCons(outside + delta[k] <= 3, name=f'external_admission_{i}_{j}')
            model.addCons(outside + eta[j] <= 3, name=f'external_replacement_{i}_{j}')

        arcs = {}
        for r, b, h in _shared_choices(i, row, applicants):
            if h not in arcs:
                arcs[h] = _binary(model, f'e_{i}_{h}')
                model.addCons(v[i] + 1 <= v[h] + n * (1 - arcs[h]), name=f'precedence_{i}_{h}')
            for a in row[r + 1:]:
                model.addCons(arcs[h] + 1 >= x[i][a] + x[h][b], name=f'envy_{i}_{h}_{a}_{b}')

    model.setObjective(quicksum(var for row in x for var in row.values()), 'maximize')
    return model


def solution_from_model(data, values) -> dict:
    assignment = [[int(values[f'x_{i}_{j}'] > 0.5) for j in row]
                  for i, row in enumerate(data['student_preferences'])]
    return {'student_project_assignment': assignment}


def model_from_solution(data, solution) -> dict:
    preferences = data['student_preferences']
    n = data['num_students']
    assignment = solution['student_project_assignment']
    values = {}
    chosen = [None] * n
    better = [set() for _ in range(n)]
    load = [0] * data['num_projects']
    for i, row in enumerate(preferences):
        for r, j in enumerate(row):
            bit = int(assignment[i][r])
            values[f'x_{i}_{j}'] = bit
            if bit:
                chosen[i] = j
                better[i] = set(row[:r])
                load[j] += bit

    for j, cap in enumerate(data['project_capacities']):
        values[f'alpha_{j}'] = int(load[j] < cap)
    for k, projects in enumerate(data['lecturer_preferences']):
        cap = data['lecturer_capacities'][k]
        prefix_load = 0
        for j in projects:
            prefix_load += load[j]
            values[f'eta_{j}_{k}'] = int(prefix_load < cap)
        values[f'delta_{k}'] = int(prefix_load < cap)

    applicants = _applicants(data)
    outgoing = [[] for _ in range(n)]
    indegree = [0] * n
    for i, row in enumerate(preferences):
        seen = set()
        for _, _, h in _shared_choices(i, row, applicants):
            if h in seen:
                continue
            seen.add(h)
            envy = chosen[h] in better[i]
            values[f'e_{i}_{h}'] = int(envy)
            if envy:
                outgoing[i].append(h)
                indegree[h] += 1

    ready = [i for i in range(n) if indegree[i] == 0]
    heapq.heapify(ready)
    labels = [n] * n
    position = 1
    while ready:
        i = heapq.heappop(ready)
        labels[i] = position
        position += 1
        for h in outgoing[i]:
            indegree[h] -= 1
            if indegree[h] == 0:
                heapq.heappush(ready, h)
    for i, label in enumerate(labels):
        values[f'v_{i}'] = label
    return values
