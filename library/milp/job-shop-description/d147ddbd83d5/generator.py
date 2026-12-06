import random
import pyscipopt


parameter_schema = [
    {'name': 'num_jobs', 'type': 'integer', 'default': 3, 'minimum': 2, 'maximum': 24, 'role': 'size', 'description': 'Number of jobs in the shop.'},
    {'name': 'num_machines', 'type': 'integer', 'default': 3, 'minimum': 2, 'maximum': 24, 'role': 'size', 'description': 'Number of processing stations in the shop.'},
]

DATA_FIELDS = {
    'num_machines': 'Number of machines, with dimensionless IDs from zero through num_machines minus one.',
    'jobs': 'jobs[j][k] is the operation ID at position k in job j. Both indices start at zero. Each job is nonempty and each operation belongs to exactly one job.',
    'operations': 'operations[a] is the record for zero-based operation ID a. machine_id identifies its designated machine and processing_time is its positive duration in common time units.',
}

SOLUTION_FIELDS = {
    'start_times': 'start_times[a] is the nonnegative start time of operation a in common time units.',
    'precedes_on_machine': 'Binary decisions in lexicographic order of pairs (a, b) with a < b on the same machine in different jobs. One means a finishes by the start of b, and zero means b finishes by the start of a.',
    'makespan': 'Upper bound on the completion time of every job in common time units, equal to the latest completion at optimum.',
}


def _machine_pairs(data):
    operations = data['operations']
    owner = [0] * len(operations)
    for j, job in enumerate(data['jobs']):
        for a in job:
            owner[a] = j
    by_machine = [[] for _ in range(data['num_machines'])]
    for a, op in enumerate(operations):
        by_machine[op['machine_id']].append(a)
    for a, op in enumerate(operations):
        for b in by_machine[op['machine_id']]:
            if a < b and owner[a] != owner[b]:
                yield a, b


def generate_data(seed: int, profile: dict) -> dict:
    num_jobs = int(profile['num_jobs'])
    num_machines = int(profile['num_machines'])
    rng = random.Random(seed)
    station_samples = [[2, 3], [2, 4, 4], [1, 2, 3]]
    pooled_samples = [1, 2, 2, 3, 4, 4]
    stations = range(num_machines)
    stations_per_face = min(3, num_machines)
    jobs = [[] for _ in range(num_jobs)]
    operations = []
    for j, job in enumerate(jobs):
        preparation = list(range(1, num_machines))
        rng.shuffle(preparation)
        if j % 3 != 2:
            preparation.insert(0, 0)
        for machine in preparation:
            samples = station_samples[machine] if machine < 3 else pooled_samples
            job.append(len(operations))
            operations.append({'machine_id': machine, 'processing_time': rng.choice(samples)})

        # Each workpiece has six faces machined successively on shared stations.
        for face in range(6):
            for machine in rng.sample(stations, stations_per_face):
                job.append(len(operations))
                operations.append({'machine_id': machine, 'processing_time': rng.randint(1, 20)})

    data = {'num_machines': num_machines, 'jobs': jobs, 'operations': operations}
    witness = {}
    elapsed = 0
    for a, op in enumerate(operations):
        witness[f's_{a}'] = elapsed
        elapsed += op['processing_time']
    for a, b in _machine_pairs(data):
        witness[f'y_{a}_{b}'] = 1
    witness['C'] = elapsed
    data['feasibility_witness'] = witness
    return data


def build_model(data: dict) -> pyscipopt.Model:
    model = pyscipopt.Model('jobshop')
    duration = [op['processing_time'] for op in data['operations']]
    horizon = sum(duration)
    start = [model.addVar(name=f's_{a}', vtype='C', lb=0, ub=horizon - p)
             for a, p in enumerate(duration)]
    makespan = model.addVar(name='C', vtype='C', lb=0, ub=horizon)
    for j, job in enumerate(data['jobs']):
        for k in range(len(job) - 1):
            a, b = job[k], job[k + 1]
            model.addCons(start[b] >= start[a] + duration[a], name=f'precedence_{j}_{k}')
        last = job[-1]
        model.addCons(makespan >= start[last] + duration[last], name=f'completion_{j}')
    for a, b in _machine_pairs(data):
        order = model.addVar(name=f'y_{a}_{b}', vtype='B', lb=0, ub=1)
        model.addCons(start[b] >= start[a] + duration[a] - horizon * (1 - order), name=f'forward_{a}_{b}')
        model.addCons(start[a] >= start[b] + duration[b] - horizon * order, name=f'reverse_{a}_{b}')
    model.setObjective(makespan, 'minimize')
    return model


def solution_from_model(data, values) -> dict:
    return {
        'start_times': [float(values[f's_{a}']) for a in range(len(data['operations']))],
        'precedes_on_machine': [int(round(values[f'y_{a}_{b}'])) for a, b in _machine_pairs(data)],
        'makespan': float(values['C']),
    }


def model_from_solution(data, solution) -> dict:
    values = {'C': solution['makespan']}
    for a in range(len(data['operations'])):
        values[f's_{a}'] = solution['start_times'][a]
    for i, (a, b) in enumerate(_machine_pairs(data)):
        values[f'y_{a}_{b}'] = solution['precedes_on_machine'][i]
    return values
