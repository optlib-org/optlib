import math
import random
import pyscipopt


parameter_schema = [
    {'name': 'num_jobs', 'type': 'integer', 'default': 30, 'minimum': 10, 'maximum': 240, 'role': 'size', 'description': 'Number of turnaround jobs.'},
    {'name': 'calendar', 'type': 'integer', 'default': 3, 'minimum': 1, 'maximum': 5, 'role': 'data', 'description': 'Trade calendar configuration C1 through C5.'}
]

DATA_FIELDS = {
    'num_jobs': 'Number of turnaround jobs, a dimensionless count.',
    'num_resources': 'Number of renewable worker trades, a dimensionless count.',
    'mode_counts': 'mode_counts[j] is the number of execution modes for job j.',
    'job_resources': 'job_resources[j] is the zero-based identifier of the trade used by job j in every mode.',
    'durations': 'durations[j][m] is the uninterrupted processing time of job j in mode m, in project time units.',
    'resource_units': 'resource_units[j][m] is the number of workers of the assigned trade required throughout job j in mode m.',
    'precedence_arcs': 'Each pair [i, j] identifies a predecessor job i and a successor job j, using zero-based job identifiers.',
    'availability_periods': 'availability_periods[k] lists the chronological [start, end] boundaries of full shifts for trade k in project time units.',
    'unit_costs': 'unit_costs[k] is the monetary cost of hiring one worker of trade k for the entire project.',
    'time_horizon': 'Fixed project completion deadline in time units from time zero, possibly half-integral.'
}

SOLUTION_FIELDS = {
    'start_times': 'start_times[j] is the integer start of job j in time units from the project origin.',
    'selected_modes': 'selected_modes[j] is the zero-based identifier of the mode selected for job j.',
    'resource_capacities': 'resource_capacities[k] is the integer number of workers hired for trade k throughout the project.'
}

# Each entry gives shift length, break length and the second trade's first shift start.
CALENDARS = [[60, 60, 0], [60, 20, 40], [60, 60, 60], [20, 5, 0], [20, 5, 10]]


def _precedences(rng, n, width, arc_count):
    arcs = [[j - width, j] for j in range(width, n)]
    # A shuffled chain identifier releases the next job of that chain.
    chain_order = [j % width for j in range(n)]
    rng.shuffle(chain_order)
    next_job = list(range(width))
    order = []
    for chain in chain_order:
        order.append(next_job[chain])
        next_job[chain] += width
    candidates = [[i, j] for pos, j in enumerate(order) for i in order[:pos] if j != i + width]
    arcs.extend(rng.sample(candidates, arc_count - len(arcs)))
    return sorted(arcs), order


def _earliest_schedule(data, order, mode, shift, period, offsets):
    n = data['num_jobs']
    release = [0] * n
    successors = [[] for j in range(n)]
    for i, j in data['precedence_arcs']:
        successors[i].append(j)
    starts = [0] * n
    makespan = 0
    for j in order:
        duration = data['durations'][j][mode]
        offset = offsets[data['job_resources'][j]]
        t = max(release[j], offset)
        opening = t - (t - offset) % period
        if t + duration > opening + shift:
            t = opening + period
        starts[j] = t
        finish = t + duration
        makespan = max(makespan, finish)
        for successor in successors[j]:
            release[successor] = max(release[successor], finish)
    return starts, makespan


def _placements(data, j):
    deadline = math.floor(data['time_horizon'])
    shifts = data['availability_periods'][data['job_resources'][j]]
    for m in range(data['mode_counts'][j]):
        duration = data['durations'][j][m]
        for opening, closing in shifts:
            last = min(closing, deadline) - duration
            for t in range(max(0, opening), last + 1):
                yield m, t


def generate_data(seed: int, profile: dict) -> dict:
    rng = random.Random(seed)
    n = int(profile['num_jobs'])
    calendar = int(profile['calendar'])
    width = 5 if n <= 30 else max(5, (n + 8) // 9)
    arc_count = rng.choice([70, 100]) if n == 50 else 2 * n
    arcs, order = _precedences(rng, n, width, arc_count)
    trades = [0] * n
    for first in range(0, n, width):
        level = list(range(first, min(first + width, n)))
        rng.shuffle(level)
        split = len(level) // 2
        if len(level) % 2:
            split += rng.randrange(2)
        for j in level[split:]:
            trades[j] = 1
    data = {
        'num_jobs': n, 'num_resources': 2, 'mode_counts': [3] * n,
        'job_resources': trades, 'precedence_arcs': arcs,
        'durations': [sorted(rng.sample(range(5, 13), 3), reverse=True) for j in range(n)],
        'resource_units': [[1, 2, 3] for j in range(n)], 'unit_costs': [51, 100]
    }
    shift, gap, offset = CALENDARS[calendar - 1]
    period = shift + gap
    offsets = [0, offset]
    starts, fast = _earliest_schedule(data, order, 2, shift, period, offsets)
    _, slow = _earliest_schedule(data, order, 0, shift, period, offsets)
    horizon = (fast + slow) / 2
    data['time_horizon'] = horizon
    data['availability_periods'] = [
        [[a, a + shift] for a in range(first, math.ceil(horizon), period)] for first in offsets
    ]
    demand = [[0] * fast for k in offsets]
    for j, t in enumerate(starts):
        for u in range(t, t + data['durations'][j][2]):
            demand[trades[j]][u] += data['resource_units'][j][2]
    schedule = {'start_times': starts, 'selected_modes': [2] * n,
                'resource_capacities': [max(row) for row in demand]}
    data['feasibility_witness'] = model_from_solution(data, schedule)
    return data


def build_model(data: dict) -> pyscipopt.Model:
    model = pyscipopt.Model('turnaround')
    total = pyscipopt.quicksum
    jobs = range(data['num_jobs'])
    trades = range(data['num_resources'])
    deadline = math.floor(data['time_horizon'])
    upper = [0 for k in trades]
    for j in jobs:
        upper[data['job_resources'][j]] += max(data['resource_units'][j])
    cap = [model.addVar(name=f'cap_{k}', vtype='I', lb=0, ub=upper[k]) for k in trades]
    s = [model.addVar(name=f's_{j}', vtype='I', lb=0, ub=deadline) for j in jobs]
    f = [model.addVar(name=f'f_{j}', vtype='I', lb=0, ub=deadline) for j in jobs]
    occupancy = [[[] for u in range(deadline)] for k in trades]
    for j in jobs:
        k = data['job_resources'][j]
        choices, starts, finishes = [], [], []
        for m, t in _placements(data, j):
            x = model.addVar(name=f'x_{j}_{m}_{t}', vtype='B', lb=0, ub=1)
            end = t + data['durations'][j][m]
            choices.append(x)
            starts.append(t * x)
            finishes.append(end * x)
            crew = data['resource_units'][j][m] * x
            for u in range(t, end):
                occupancy[k][u].append(crew)
        if choices:
            model.addCons(total(choices) == 1, name=f'assignment_{j}')
            model.addCons(s[j] == total(starts), name=f'start_{j}')
            model.addCons(f[j] == total(finishes), name=f'finish_{j}')
        else:
            model.addCons(s[j] <= -1, name=f'assignment_{j}')
    for i, j in data['precedence_arcs']:
        model.addCons(f[i] <= s[j], name=f'precedence_{i}_{j}')
    for k in trades:
        for u, terms in enumerate(occupancy[k]):
            if terms:
                model.addCons(total(terms) <= cap[k], name=f'capacity_{k}_{u}')
    model.setObjective(total(data['unit_costs'][k] * cap[k] for k in trades), 'minimize')
    return model


def solution_from_model(data, values) -> dict:
    starts, modes = [], []
    for j in range(data['num_jobs']):
        m, t = next((m, t) for m, t in _placements(data, j) if values[f'x_{j}_{m}_{t}'] > 0.5)
        starts.append(t)
        modes.append(m)
    return {'start_times': starts, 'selected_modes': modes,
            'resource_capacities': [int(round(values[f'cap_{k}'])) for k in range(data['num_resources'])]}


def model_from_solution(data, solution) -> dict:
    values = {f'cap_{k}': c for k, c in enumerate(solution['resource_capacities'])}
    for j in range(data['num_jobs']):
        start = solution['start_times'][j]
        mode = solution['selected_modes'][j]
        values[f's_{j}'] = start
        values[f'f_{j}'] = start + data['durations'][j][mode]
        for m, t in _placements(data, j):
            values[f'x_{j}_{m}_{t}'] = int(m == mode and t == start)
    return values
