import random
import pyscipopt


parameter_schema = [
    {'name': 'num_jobs', 'type': 'integer', 'default': 20, 'minimum': 2, 'maximum': 250, 'role': 'size', 'description': 'Number of independent jobs on the machine.'},
    {'name': 'pi1', 'type': 'number', 'default': 0.5, 'minimum': 0, 'maximum': 1.5, 'role': 'difficulty', 'description': 'Release window width as a fraction of total processing time.'},
    {'name': 'pi2', 'type': 'number', 'default': 0.25, 'minimum': 0, 'maximum': 1, 'role': 'difficulty', 'description': 'Maximum due-date slack as a fraction of total processing time.'}
]

DATA_FIELDS = {
    'num_jobs': 'Number of independent jobs, measured in jobs.',
    'jobs': 'jobs[j] is the integer identifier j at position j, from zero through num_jobs minus one, in the common job order.',
    'processing_times': 'processing_times[j] is the uninterrupted duration of job j in time units.',
    'release_dates': 'release_dates[j] is the earliest start of job j in time units from the common origin.',
    'due_dates': 'due_dates[j] is the latest completion of job j that incurs zero tardiness, in time units from the common origin.',
    'weights': 'weights[j] is the penalty for late completion of job j in objective units per time unit of tardiness.'
}

SOLUTION_FIELDS = {
    'start_times': 'start_times[j] is the real-valued start of job j in time units from the common origin, in job index order.'
}


def solution_from_model(data, values) -> dict:
    return {'start_times': [float(values[f's_{j}']) for j in data['jobs']]}


def model_from_solution(data, solution) -> dict:
    starts = solution['start_times']
    values = {}
    for j in data['jobs']:
        start = float(starts[j])
        delay = start + data['processing_times'][j] - data['due_dates'][j]
        values[f's_{j}'] = start
        values[f't_{j}'] = max(0.0, delay)
        values[f'late_{j}'] = int(delay > 0.0)
        for i in range(j):
            values[f'before_{i}_{j}'] = int(starts[i] < start)
    return values


def generate_data(seed: int, profile: dict) -> dict:
    n = int(profile['num_jobs'])
    pi1 = float(profile['pi1'])
    pi2 = float(profile['pi2'])
    jobs = list(range(n))
    rng = random.Random(seed)
    p = [rng.randint(1, 10) for j in jobs]
    total = sum(p)
    r = [rng.uniform(0.0, pi1 * total) for j in jobs]
    d = [r[j] + p[j] + rng.uniform(0.0, pi2 * total) for j in jobs]
    data = {
        'num_jobs': n,
        'jobs': jobs,
        'processing_times': p,
        'release_dates': r,
        'due_dates': d,
        'weights': [rng.randint(1, 10) for j in jobs]
    }
    starts = []
    available = 0.0
    for j in jobs:
        start = max(r[j], available)
        starts.append(start)
        available = start + p[j]
    data['feasibility_witness'] = model_from_solution(data, {'start_times': starts})
    return data


def build_model(data: dict) -> pyscipopt.Model:
    model = pyscipopt.Model('WeightedTardiness')
    jobs = data['jobs']
    p = data['processing_times']
    r = data['release_dates']
    d = data['due_dates']
    horizon = max(r) + sum(p)
    starts = []
    costs = []
    for j in jobs:
        start = model.addVar(name=f's_{j}', vtype='C', lb=r[j], ub=horizon - p[j])
        starts.append(start)
        max_tardy = max(0.0, horizon - d[j])
        max_early = max(0.0, d[j] - (r[j] + p[j]))
        tardy = model.addVar(name=f't_{j}', vtype='C', lb=0.0, ub=max_tardy)
        late = model.addVar(name=f'late_{j}', vtype='B', lb=0, ub=1)
        delay = start + p[j] - d[j]
        model.addCons(tardy >= delay, name=f'delay_{j}')
        model.addCons(tardy <= max_tardy * late, name=f'ontime_{j}')
        model.addCons(tardy <= delay + max_early * (1 - late), name=f'penalty_{j}')
        costs.append(data['weights'][j] * tardy)
        for i in range(j):
            before = model.addVar(name=f'before_{i}_{j}', vtype='B', lb=0, ub=1)
            model.addCons(starts[i] + p[i] <= start + (horizon - r[j]) * (1 - before), name=f'forward_{i}_{j}')
            model.addCons(start + p[j] <= starts[i] + (horizon - r[i]) * before, name=f'reverse_{i}_{j}')
    model.setObjective(pyscipopt.quicksum(costs), 'minimize')
    return model
