import random
import pyscipopt


parameter_schema = [
    {'name': 'num_jobs', 'type': 'integer', 'default': 50, 'minimum': 4, 'maximum': 400, 'role': 'size', 'description': 'Number of jobs on the single machine.'}
]

DATA_FIELDS = {
    'num_jobs': 'Number of jobs, labeled 1 through num_jobs.',
    'time_horizon': 'Scheduling horizon T in time units, with integer time points 0 through T.',
    'machine_capacity': 'Simultaneous processing capacity of the single machine, in capacity units.',
    'release_dates': 'Earliest start in time units for job j at position j-1.',
    'due_dates': 'Latest completion in time units for job j at position j-1.',
    'job_window_widths': 'Execution window width in time units for job j at position j-1, equal to its due date minus its release date.',
    'job_durations': 'Uninterrupted processing time in time units for job j at position j-1.',
    'job_sizes': 'Capacity units occupied throughout execution by job j at position j-1.',
    'job_weights': 'Cost per time unit of release-to-start delay for job j at position j-1.'
}

SOLUTION_FIELDS = {
    'start_times': 'Selected integer start time in time units for job j at position j-1.'
}


def _legal_starts(data, i):
    return range(data['release_dates'][i], data['due_dates'][i] - data['job_durations'][i] + 1)


def model_from_solution(data, solution) -> dict:
    starts = solution['start_times']
    return {f'x_{i+1}_{t}': int(t == starts[i])
            for i in range(data['num_jobs']) for t in _legal_starts(data, i)}


def solution_from_model(data, values) -> dict:
    starts = [next(t for t in _legal_starts(data, i) if values[f'x_{i+1}_{t}'] > 0.5)
              for i in range(data['num_jobs'])]
    return {'start_times': starts}


def generate_data(seed: int, profile: dict) -> dict:
    rng = random.Random(seed)
    n = int(profile['num_jobs'])
    horizon = 200
    scale = (n + 49) // 50
    capacity = 25 * scale
    pair_limit = capacity * (20 // scale) // 100
    lanes = 5 * scale
    positions = rng.sample(range(10 * lanes), n)
    slots = [[] for _ in range(5 * lanes)]
    for i, position in enumerate(positions):
        slots[position // 2].append(i)

    widths = [0] * n
    sizes = [0] * n
    durations = [0] * n
    reserve_starts = [0] * n
    for lane in range(lanes):
        a = rng.randrange(61)
        k = rng.randrange(61)
        h = (k + 30) % 61
        lane_widths = [20 + a, 80 - a, 20 + k, 20 + h, 20 + (90 - k - h)]
        rng.shuffle(lane_widths)
        elapsed = 0
        for slot, width in enumerate(lane_widths):
            jobs = slots[5 * lane + slot]
            if not jobs:
                continue
            share = rng.randint(0, pair_limit)
            for i in jobs:
                widths[i] = width
                sizes[i] = share if positions[i] % 2 == 0 else pair_limit - share
                durations[i] = rng.randint((width + 4) // 5, 3 * width // 4)
                reserve_starts[i] = elapsed
            elapsed += max(durations[i] for i in jobs)

    order = list(range(n))
    rng.shuffle(order)
    arrivals = [0] * n
    if n > 30 * scale:
        split = (n + 1) // 2
        first_wave_work = sum(sizes[i] * durations[i] for i in order[:split])
        second_arrival = 3 * first_wave_work // (4 * capacity)
        for i in order[split:]:
            arrivals[i] = second_arrival

    # Within each arrival wave, dispatch jobs with the least scheduling slack first.
    order.sort(key=lambda i: (arrivals[i], widths[i] - durations[i]))
    starts = [0] * n
    load = [0] * horizon
    for i in order:
        run = 0
        for t in range(arrivals[i], horizon):
            run = run + 1 if load[t] + sizes[i] <= capacity else 0
            if run == durations[i]:
                starts[i] = t + 1 - run
                for period in range(starts[i], t + 1):
                    load[period] += sizes[i]
                break
        else:
            starts = reserve_starts
            break

    release = []
    for i, u in enumerate(starts):
        first = max(0, u + durations[i] - widths[i])
        last = min(u, horizon - widths[i])
        release.append(min(last, max(first, arrivals[i])))
    data = {
        'num_jobs': n, 'time_horizon': horizon, 'machine_capacity': capacity,
        'release_dates': release, 'due_dates': [r + w for r, w in zip(release, widths)],
        'job_window_widths': widths, 'job_durations': durations,
        'job_sizes': sizes, 'job_weights': [1] * n
    }
    data['feasibility_witness'] = model_from_solution(data, {'start_times': starts})
    return data


def build_model(data: dict) -> pyscipopt.Model:
    model = pyscipopt.Model('csched')
    horizon = data['time_horizon']
    capacity = data['machine_capacity']
    z = [model.addVar(name=f'z_{t}', vtype='C', lb=0, ub=capacity) for t in range(horizon + 1)]
    events = [[] for _ in z]
    costs = []
    for i in range(data['num_jobs']):
        j = i + 1
        times = _legal_starts(data, i)
        release = times.start
        latest = times.stop - 1
        duration = data['job_durations'][i]
        size = data['job_sizes'][i]
        s = model.addVar(name=f's_{j}', vtype='C', lb=release, ub=latest)
        delay = model.addVar(name=f'delay_{j}', vtype='C', lb=0, ub=latest - release)
        choices = []
        for t in times:
            x = model.addVar(name=f'x_{j}_{t}', vtype='B', lb=0, ub=1)
            choices.append(x)
            if size:
                events[t].append(size * x)
                events[t + duration].append((-size) * x)
        model.addCons(pyscipopt.quicksum(choices) == 1, name=f'choose_{j}')
        model.addCons(s == pyscipopt.quicksum(t * x for t, x in zip(times, choices)), name=f'start_{j}')
        model.addCons(delay >= s - release, name=f'charge_{j}')
        costs.append(data['job_weights'][i] * delay)

    for t, terms in enumerate(events):
        change = pyscipopt.quicksum(terms) if terms else 0
        if t == 0:
            model.addCons(z[0] == change, name='initial')
        else:
            model.addCons(z[t] - z[t-1] == change, name=f'balance_{t}')
    model.setObjective(pyscipopt.quicksum(costs), 'minimize')
    return model
