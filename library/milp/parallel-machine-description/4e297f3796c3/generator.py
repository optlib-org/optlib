import math
import random
from pyscipopt import Model, quicksum


parameter_schema = [
    {'name': 'num_jobs', 'type': 'integer', 'default': 8, 'minimum': 1, 'maximum': 64, 'role': 'size', 'description': 'Number of production jobs.'},
    {'name': 'num_machines', 'type': 'integer', 'default': 2, 'minimum': 1, 'maximum': 16, 'role': 'size', 'description': 'Number of available machines.'}
]

DATA_FIELDS = {
    'num_jobs': 'Count of jobs, numbered from zero through num_jobs - 1.',
    'num_machines': 'Count of machines, numbered from zero through num_machines - 1.',
    'processing_times': 'processing_times[m][j] is the duration in time units of processing job j on machine m.',
    'setup_times': 'setup_times[m][i][j] is the changeover duration in time units from job i to job j on machine m. Diagonal entries are unused zeros.',
    'job_weights': 'job_weights[j] is the dimensionless priority weight of job j.',
    'job_attributes': 'job_attributes[j] gives the material class (0, 1 or 2), quantity in pieces and residue in cleaning units for job j.',
    'machine_attributes': 'machine_attributes[m] gives rates[f] in pieces per time unit, cleaning_rate in cleaning units per time unit and tooling_times[f] in time units for material class f.'
}

SOLUTION_FIELDS = {
    'job_sequences': 'job_sequences[m][position] is the zero-based job ID at that position on machine m, in processing order. An empty list denotes an unused machine.'
}


def _arcs(n):
    for i in range(n + 1):
        for j in range(n):
            if i != j:
                yield i, j


def _arc_name(m, i, j):
    return f'x_{m}_{i}_{j}'


def _duration(data, m, i, j):
    setup = 0 if i == data['num_jobs'] else data['setup_times'][m][i][j]
    return setup + data['processing_times'][m][j]


def generate_data(seed: int, profile: dict) -> dict:
    rng = random.Random(seed)
    n = int(profile['num_jobs'])
    b = int(profile['num_machines'])
    sequences = [[] for _ in range(b)]
    chosen = rng.randrange(b)
    sequences[chosen] = rng.sample(range(n), n)

    jobs = []
    weights = []
    for _ in range(n):
        jobs.append({'material': rng.randrange(3), 'quantity': rng.randint(20, 100), 'residue': rng.randint(1, 12)})
        weights.append(rng.randint(1, 10))

    machines = []
    processing = []
    setups = []
    for _ in range(b):
        machine = {
            'rates': [rng.randint(1, 6) for _ in range(3)],
            'cleaning_rate': rng.randint(1, 4),
            'tooling_times': [rng.randint(2, 15) for _ in range(3)]
        }
        machines.append(machine)
        processing.append([math.ceil(job['quantity'] / machine['rates'][job['material']]) for job in jobs])
        changeovers = []
        for i, previous in enumerate(jobs):
            cleaning = math.ceil(previous['residue'] / machine['cleaning_rate'])
            row = []
            for j, following in enumerate(jobs):
                material = following['material']
                tooling = machine['tooling_times'][material] if previous['material'] != material else 0
                row.append(0 if i == j else cleaning + tooling)
            changeovers.append(row)
        setups.append(changeovers)

    data = {
        'num_jobs': n, 'num_machines': b, 'processing_times': processing,
        'setup_times': setups, 'job_weights': weights,
        'job_attributes': jobs, 'machine_attributes': machines
    }
    data['feasibility_witness'] = model_from_solution(data, {'job_sequences': sequences})
    return data


def build_model(data: dict) -> Model:
    model = Model('scheduling')
    n = data['num_jobs']
    jobs = range(n)
    machines = range(data['num_machines'])
    predecessors = range(n + 1)
    horizon = max(
        sum(max(_duration(data, m, i, j) for i in predecessors if i != j) for j in jobs)
        for m in machines
    )
    x = {(m, i, j): model.addVar(name=_arc_name(m, i, j), vtype='B', lb=0, ub=1)
         for m in machines for i, j in _arcs(n)}
    c = [model.addVar(name=f'c_{j}', vtype='C', lb=0, ub=horizon) for j in jobs]
    c.append(0)  # The dummy predecessor's clock starts at zero.

    for j in jobs:
        incoming = [x[m, i, j] for m in machines for i in predecessors if i != j]
        model.addCons(quicksum(incoming) == 1, name=f'assign_{j}')
    for m in machines:
        model.addCons(quicksum(x[m, n, j] for j in jobs) <= 1, name=f'first_{m}')
        for j in jobs:
            outgoing = [x[m, j, k] for k in jobs if k != j]
            if outgoing:
                incoming = [x[m, i, j] for i in predecessors if i != j]
                model.addCons(quicksum(outgoing) <= quicksum(incoming), name=f'continuity_{m}_{j}')

    for i, j in _arcs(n):
        selected = quicksum(x[m, i, j] for m in machines)
        elapsed = quicksum(_duration(data, m, i, j) * x[m, i, j] for m in machines)
        allowance = horizon * (1 - selected)
        model.addCons(c[j] - c[i] >= elapsed - allowance, name=f'earliest_{i}_{j}')
        model.addCons(c[j] - c[i] <= elapsed + allowance, name=f'latest_{i}_{j}')
    model.setObjective(quicksum(data['job_weights'][j] * c[j] for j in jobs), 'minimize')
    return model


def solution_from_model(data: dict, values: dict) -> dict:
    n = data['num_jobs']
    sequences = []
    for m in range(data['num_machines']):
        successor = {i: j for i, j in _arcs(n) if values[_arc_name(m, i, j)] > 0.5}
        sequence = []
        i = n
        while i in successor:
            i = successor.pop(i)
            sequence.append(i)
        sequences.append(sequence)
    return {'job_sequences': sequences}


def model_from_solution(data: dict, solution: dict) -> dict:
    n = data['num_jobs']
    b = data['num_machines']
    sequences = solution['job_sequences']
    if len(sequences) != b or sorted(j for seq in sequences for j in seq) != list(range(n)):
        raise ValueError('Expected one sequence per machine and exactly one occurrence of every job.')
    values = {_arc_name(m, i, j): 0 for m in range(b) for i, j in _arcs(n)}
    for m, sequence in enumerate(sequences):
        i = n
        clock = 0
        for j in sequence:
            values[_arc_name(m, i, j)] = 1
            clock = clock + _duration(data, m, i, j)
            values[f'c_{j}'] = clock
            i = j
    return values
