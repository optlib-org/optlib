import heapq
import random
import pyscipopt


parameter_schema = [
    {'name': 'num_periods', 'type': 'integer', 'default': 24, 'minimum': 1, 'maximum': 192, 'role': 'size', 'description': 'Number of consecutive service hours.'},
    {'name': 'headway_slack', 'type': 'integer', 'default': 12, 'minimum': 0, 'maximum': 20, 'role': 'difficulty', 'description': 'Minutes by which the minimum headway falls below the nominal 20-minute gap.'}
]

DATA_FIELDS = {
    'stations': 'Terminus identifiers in order A, B.',
    'directions': 'directions[d] gives the origin and destination identifiers, in that order, for service A to B (d=0) or B to A (d=1).',
    'num_periods': 'Number of consecutive service periods, indexed from zero.',
    'period_minutes': 'Duration of each service period in minutes. Period p begins at minute p times this duration.',
    'trips_per_period': 'Required number of departures from each terminus in each period.',
    'min_headway_minutes': 'Minimum gap in minutes between consecutive departures from the same terminus.',
    'max_headway_minutes': 'Maximum gap in minutes between consecutive departures from the same terminus.',
    'running_times_minutes': 'running_times_minutes[d] is the time in minutes from departure in direction d until the vehicle is ready at its destination, including turnaround.'
}

SOLUTION_FIELDS = {
    'departure_times': 'departure_times[d][i-1] is the integer minute of departure i in direction d, measured from the start of service.',
    'vehicle_assignment': 'vehicle_assignment[d][i-1] is the vehicle label for departure i in direction d. Labels range from 1 through twice the number of departures per direction.'
}


def _offsets(data, i):
    f = data['trips_per_period']
    j = (i - 1) % f
    gap = data['min_headway_minutes']
    return range(j * gap, data['period_minutes'] - (f - 1 - j) * gap)


def _xname(d, i, k):
    return f'x_{d}_{i}_{k}'


def _events(times):
    return sorted((minute, d, a) for d, row in enumerate(times) for a, minute in enumerate(row))


def generate_data(seed: int, profile: dict) -> dict:
    rng = random.Random(seed)
    n = int(profile['num_periods'])
    h = int(profile['headway_slack'])
    stations = ['A', 'B']
    directions = [[stations[d], stations[1 - d]] for d in range(2)]
    period = 60
    f = 3
    m = n * f
    spacing = period // f
    duration = period - rng.randint(1, 10)
    times = [[a * spacing for a in range(m)] for d in range(2)]
    labels = [[d * m + a + 1 for a in range(m)] for d in range(2)]
    data = {
        'stations': stations, 'directions': directions, 'num_periods': n,
        'period_minutes': period, 'trips_per_period': f,
        'min_headway_minutes': spacing - h,
        'max_headway_minutes': rng.randint(spacing + h, spacing + 2 * h),
        'running_times_minutes': [duration, duration]
    }
    data['feasibility_witness'] = model_from_solution(data, {'departure_times': times, 'vehicle_assignment': labels})
    return data


def _cumulative(data, rows, minute):
    if minute < 0:
        return 0
    p, offset = divmod(minute, data['period_minutes'])
    f = data['trips_per_period']
    terms = [var for row in rows[p * f:(p + 1) * f] for k, var in row.items() if k <= offset]
    return p * f + pyscipopt.quicksum(terms) if terms else p * f


def build_model(data: dict) -> pyscipopt.Model:
    model = pyscipopt.Model('triptimetable')
    period = data['period_minutes']
    f = data['trips_per_period']
    m = data['num_periods'] * f
    horizon = data['num_periods'] * period
    fleet = [model.addVar(name=f'fleet_{d}', vtype='I', lb=0, ub=m) for d in range(2)]
    x = [[], []]
    for d in range(2):
        times = []
        for i in range(1, m + 1):
            row = {k: model.addVar(name=_xname(d, i, k), vtype='B', lb=0, ub=1) for k in _offsets(data, i)}
            x[d].append(row)
            model.addCons(pyscipopt.quicksum(row.values()) == 1, name=f'departure_{d}_{i}')
            start = ((i - 1) // f) * period
            times.append(start + pyscipopt.quicksum(k * var for k, var in row.items()))
        for i in range(1, m):
            gap = times[i] - times[i - 1]
            model.addCons(gap >= data['min_headway_minutes'], name=f'mingap_{d}_{i}')
            model.addCons(gap <= data['max_headway_minutes'], name=f'maxgap_{d}_{i}')
    for d in range(2):
        duration = data['running_times_minutes'][1 - d]
        for s in range(horizon):
            departed = _cumulative(data, x[d], s)
            arrived = _cumulative(data, x[1 - d], s - duration)
            model.addCons(fleet[d] + arrived >= departed, name=f'availability_{d}_{s}')
    model.setObjective(pyscipopt.quicksum(fleet), 'minimize')
    return model


def model_from_solution(data: dict, solution: dict) -> dict:
    times = solution['departure_times']
    labels = solution['vehicle_assignment']
    period = data['period_minutes']
    f = data['trips_per_period']
    values = {}
    seen = set()
    fleet = [0, 0]
    for minute, d, a in _events(times):
        label = labels[d][a]
        if label not in seen:
            fleet[d] += 1
            seen.add(label)
        offset = minute - (a // f) * period
        for k in _offsets(data, a + 1):
            values[_xname(d, a + 1, k)] = int(k == offset)
    for d in range(2):
        values[f'fleet_{d}'] = fleet[d]
    return values


def solution_from_model(data: dict, values: dict) -> dict:
    period = data['period_minutes']
    f = data['trips_per_period']
    m = data['num_periods'] * f
    times = [[], []]
    for d in range(2):
        for i in range(1, m + 1):
            offset = next(k for k in _offsets(data, i) if values[_xname(d, i, k)] > 0.5)
            times[d].append(((i - 1) // f) * period + offset)
    fleet = [int(round(values[f'fleet_{d}'])) for d in range(2)]
    first_label = [1, 1 + fleet[0]]
    labels = [[0] * m for d in range(2)]
    incoming = [[], []]
    ready = [[], []]
    for minute, d, a in _events(times):
        while incoming[d] and incoming[d][0][0] <= minute:
            _, label = heapq.heappop(incoming[d])
            heapq.heappush(ready[d], label)
        if a < fleet[d]:
            label = first_label[d] + a
        else:
            label = heapq.heappop(ready[d])
        labels[d][a] = label
        arrival = minute + data['running_times_minutes'][d]
        heapq.heappush(incoming[1 - d], (arrival, label))
    return {'departure_times': times, 'vehicle_assignment': labels}
