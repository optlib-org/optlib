import random
import pyscipopt


DATA_FIELDS = {
    'num_tests': 'Number of tests, with IDs 1 through num_tests.',
    'num_machines': 'Number of machines, with IDs 1 through num_machines.',
    'num_resources': 'Number of global resources, with IDs 1 through num_resources.',
    'test_durations': 'Entry i-1 is the uninterrupted duration of test i in scheduling time units.',
    'eligible_machines': 'Entry i-1 lists distinct machine IDs eligible for test i. An empty list permits every machine.',
    'required_resources': 'Entry i-1 lists distinct resource IDs held simultaneously throughout test i. An empty list requests none.',
    'resource_capacities': 'Entry r-1 is the maximum number of tests simultaneously holding resource r, equal to one.'
}

SOLUTION_FIELDS = {
    'machine_assignment': 'Entry [i-1][m-1] is 1 if test i runs on machine m and 0 otherwise.',
    'start_times': 'Entry i-1 is the nonnegative start time of test i in scheduling time units.',
    'precedes': 'Bits in lexicographic order of test pairs i < j sharing an eligible machine or requested resource. For a required separation, 1 orders i first and 0 orders j first. Either bit is valid otherwise.',
    'makespan': 'Elapsed scheduling time from the earliest test start to the latest test finish.'
}


def _eligible(data):
    machines = list(range(1, data['num_machines'] + 1))
    return [row or machines for row in data['eligible_machines']]


def _pairs(data, eligible):
    boards = [set(row) for row in eligible]
    resources = [set(row) for row in data['required_resources']]
    for a in range(len(boards)):
        for b in range(a + 1, len(boards)):
            shared_board = not boards[a].isdisjoint(boards[b])
            shared_resource = not resources[a].isdisjoint(resources[b])
            if shared_board or shared_resource:
                yield a + 1, b + 1, shared_board, shared_resource


def generate_data(seed: int, profile: dict) -> dict:
    rng = random.Random(seed)
    n = int(profile['num_tests'])
    m = int(profile['num_machines'])
    r = int(profile['num_resources'])
    durations = [rng.randint(1, 800) for _ in range(n)]
    restricted = set(rng.sample(range(n), (4 * n + 5) // 10))
    eligibility = []
    requests = []
    for a in range(n):
        boards = []
        if a in restricted:
            count = 1 if rng.randrange(11) < 8 else 3
            boards = sorted(rng.sample(range(1, m + 1), count))
        eligibility.append(boards)
        resources = []
        if rng.randrange(10) < 3:
            count = min(r, rng.choice([1, 1, 1, 1, 1, 1, 2, 3]))
            resources = sorted(rng.sample(range(1, r + 1), count))
        requests.append(resources)
    data = {
        'num_tests': n, 'num_machines': m, 'num_resources': r,
        'test_durations': durations, 'eligible_machines': eligibility,
        'required_resources': requests, 'resource_capacities': [1] * r
    }
    eligible = _eligible(data)
    witness = {}
    time = 0
    for i, boards in enumerate(eligible, 1):
        assigned = min(boards)
        for board in boards:
            witness[f'x_{i}_{board}'] = int(board == assigned)
        witness[f'g_{i}'] = assigned
        witness[f's_{i}'] = time
        witness[f'first_{i}'] = int(i == 1)
        witness[f'last_{i}'] = int(i == n)
        time += durations[i - 1]
    witness['span'] = time
    for i, j, shared_board, _ in _pairs(data, eligible):
        witness[f'y_{i}_{j}'] = 1
        if shared_board:
            witness[f'd_{i}_{j}_0'] = 0
            witness[f'd_{i}_{j}_1'] = 0
    data['feasibility_witness'] = witness
    return data


def build_model(data: dict) -> pyscipopt.Model:
    model = pyscipopt.Model('TestScheduling')
    qsum = pyscipopt.quicksum
    eligible = _eligible(data)
    durations = data['test_durations']
    horizon = sum(durations)
    machines = data['num_machines']
    s, g, first, last = {}, {}, {}, {}
    span = model.addVar(name='span', vtype='C', lb=0, ub=horizon)
    for i, boards in enumerate(eligible, 1):
        p = durations[i - 1]
        x = {m: model.addVar(name=f'x_{i}_{m}', vtype='B', lb=0, ub=1) for m in boards}
        s[i] = model.addVar(name=f's_{i}', vtype='C', lb=0, ub=horizon - p)
        g[i] = model.addVar(name=f'g_{i}', vtype='C', lb=1, ub=machines)
        first[i] = model.addVar(name=f'first_{i}', vtype='B', lb=0, ub=1)
        last[i] = model.addVar(name=f'last_{i}', vtype='B', lb=0, ub=1)
        model.addCons(qsum(x.values()) == 1, name=f'assign_{i}')
        model.addCons(g[i] == qsum(m * x[m] for m in boards), name=f'machine_{i}')
        model.addCons(s[i] <= (horizon - p) * (1 - first[i]), name=f'origin_{i}')
        model.addCons(s[i] + p <= span, name=f'finish_{i}')
        model.addCons(span <= s[i] + p + horizon * (1 - last[i]), name=f'attain_{i}')
    model.addCons(qsum(first.values()) == 1, name='pickfirst')
    model.addCons(qsum(last.values()) == 1, name='picklast')
    for i, j, shared_board, shared_resource in _pairs(data, eligible):
        y = model.addVar(name=f'y_{i}_{j}', vtype='B', lb=0, ub=1)
        bypass = 0
        if shared_board:
            certificates = []
            for k, (a, b) in enumerate(((i, j), (j, i))):
                d = model.addVar(name=f'd_{i}_{j}_{k}', vtype='B', lb=0, ub=int(not shared_resource))
                model.addCons(g[a] + 1 <= g[b] + machines * (1 - d), name=f'distinct_{i}_{j}_{k}')
                certificates.append(d)
            bypass = qsum(certificates)
        model.addCons(s[i] + durations[i - 1] <= s[j] + horizon * (1 - y + bypass), name=f'sequence_{i}_{j}_0')
        model.addCons(s[j] + durations[j - 1] <= s[i] + horizon * (y + bypass), name=f'sequence_{i}_{j}_1')
    model.setObjective(span, 'minimize')
    return model


def solution_from_model(data, values) -> dict:
    eligible = _eligible(data)
    machines = range(1, data['num_machines'] + 1)
    assignment = []
    starts = []
    for i, boards in enumerate(eligible, 1):
        allowed = set(boards)
        assignment.append([int(round(values[f'x_{i}_{m}'])) if m in allowed else 0 for m in machines])
        starts.append(float(values[f's_{i}']))
    return {
        'machine_assignment': assignment,
        'start_times': starts,
        'precedes': [int(round(values[f'y_{i}_{j}'])) for i, j, _, _ in _pairs(data, eligible)],
        'makespan': float(values['span'])
    }


def model_from_solution(data, solution) -> dict:
    eligible = _eligible(data)
    origin = min(solution['start_times'])
    starts = [t - origin for t in solution['start_times']]
    finishes = [t + p for t, p in zip(starts, data['test_durations'])]
    first = starts.index(0) + 1
    last = finishes.index(max(finishes)) + 1
    values = {'span': solution['makespan']}
    assigned = []
    for i, boards in enumerate(eligible, 1):
        row = solution['machine_assignment'][i - 1]
        board = row.index(1) + 1
        assigned.append(board)
        for m in boards:
            values[f'x_{i}_{m}'] = int(row[m - 1])
        values[f'g_{i}'] = board
        values[f's_{i}'] = starts[i - 1]
        values[f'first_{i}'] = int(i == first)
        values[f'last_{i}'] = int(i == last)
    for h, (i, j, shared_board, shared_resource) in enumerate(_pairs(data, eligible)):
        values[f'y_{i}_{j}'] = int(solution['precedes'][h])
        if shared_board:
            a, b = assigned[i - 1], assigned[j - 1]
            values[f'd_{i}_{j}_0'] = int(not shared_resource and a < b)
            values[f'd_{i}_{j}_1'] = int(not shared_resource and b < a)
    return values
