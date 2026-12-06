import math
import random
from collections import deque

OBJECTIVE_SENSE = 'minimize'


def _sequence(value):
    return isinstance(value, (list, tuple))


def _at(values, index):
    if _sequence(values) and 0 <= index < len(values):
        return values[index]
    return None


def _integer(value):
    return type(value) is int or (type(value) is float and value.is_integer())


def _number(value):
    return type(value) is int or (type(value) is float and math.isfinite(value))


def _graph(n, arcs):
    successors = [[] for _ in range(n)]
    indegree = [0] * n
    if not _sequence(arcs):
        return successors, [], ['Precedence graph is missing its list of ordered job pairs.']
    problems = []
    for index, arc in enumerate(arcs):
        if not (_sequence(arc) and len(arc) == 2 and all(_integer(j) and 0 <= j < n for j in arc)):
            problems.append(f'arc {index} is not an ordered pair of project jobs')
            continue
        i, j = map(int, arc)
        successors[i].append(j)
        indegree[j] += 1
    ready = deque(j for j in range(n) if indegree[j] == 0)
    order = []
    while ready:
        i = ready.popleft()
        order.append(i)
        for j in successors[i]:
            indegree[j] -= 1
            if indegree[j] == 0:
                ready.append(j)
    if len(order) != n:
        problems.append('the ordered pairs contain a directed cycle')
    errors = ['Precedence graph is invalid because ' + ' and '.join(problems) + '.'] if problems else []
    return successors, order, errors


def check_objects(data):
    errors = []
    n = data.get('num_jobs')
    r = data.get('num_resources')
    for name, size in [('num_jobs', n), ('num_resources', r)]:
        if not _integer(size) or size < 0:
            errors.append(f'{name} must specify a nonnegative integer object count.')
    if errors:
        return errors
    n, r = int(n), int(r)
    for name, size in [('job_resources', n), ('mode_counts', n), ('durations', n), ('resource_units', n), ('availability_periods', r)]:
        values = data.get(name)
        if _sequence(values) and len(values) > size:
            errors.append(f'{name} contains entries beyond the declared object count {size}.')
    for j in range(n):
        resource = _at(data.get('job_resources'), j)
        if not _integer(resource) or not 0 <= resource < r:
            errors.append(f'Job {j} lacks a single fixed resource identifier in the project.')
        count = _at(data.get('mode_counts'), j)
        if not _integer(count) or count < 0:
            errors.append(f'Job {j} lacks a valid mode count identifying its modes.')
            continue
        count = int(count)
        durations = _at(data.get('durations'), j)
        demands = _at(data.get('resource_units'), j)
        for name, row in [('durations', durations), ('resource_units', demands)]:
            if _sequence(row) and len(row) > count:
                errors.append(f'Job {j} has {name} entries for undeclared modes.')
        known = []
        for m in range(count):
            duration = _at(durations, m)
            demand = _at(demands, m)
            if not (_number(duration) and duration > 0 and _number(demand) and demand > 0):
                errors.append(f'Job {j} mode {m} lacks a valid positive processing duration or resource demand.')
            else:
                known.append((m, demand, duration))
        for m, units, duration in known:
            for other, other_units, other_duration in known:
                if units > other_units and duration >= other_duration:
                    errors.append(f'Job {j} mode {m} uses more units than mode {other} without a shorter duration.')
                    break
    errors.extend(_graph(n, data.get('precedence_arcs'))[2])
    for k in range(r):
        shifts = _at(data.get('availability_periods'), k)
        if not _sequence(shifts):
            errors.append(f'Resource calendar {k} lacks its shift boundaries.')
            continue
        problems = []
        previous_end = None
        for s, shift in enumerate(shifts):
            if not (_sequence(shift) and len(shift) == 2 and all(_number(t) for t in shift)):
                problems.append(f'shift {s} lacks two finite boundaries')
                previous_end = None
                continue
            opening, closing = shift
            if opening >= closing:
                problems.append(f'shift {s} must start before it ends')
            if previous_end is not None and opening <= previous_end:
                problems.append(f'shift {s} must start after shift {s - 1} ends')
            previous_end = closing
        if problems:
            errors.append(f'Resource calendar {k} is invalid because ' + ' and '.join(problems) + '.')
    return errors


def _decisions(solution, field, size, errors):
    values = solution.get(field)
    if not _sequence(values) or len(values) != size:
        errors.append(f'{field} must contain exactly {size} entries.')
    return [_at(values, i) for i in range(size)]


def _record(events, start, finish, demand):
    events[start] = events.get(start, 0) + demand
    events[finish] = events.get(finish, 0) - demand


def _peak(events):
    load = peak = 0
    peak_time = None
    for t in sorted(events):
        load += events[t]
        if load > peak:
            peak, peak_time = load, t
    return peak, peak_time


def check_solution(data, solution):
    if not isinstance(solution, dict):
        return ['The solution must supply start_times, selected_modes and resource_capacities.']
    n, r = data['num_jobs'], data['num_resources']
    errors = []
    starts = _decisions(solution, 'start_times', n, errors)
    modes = _decisions(solution, 'selected_modes', n, errors)
    capacities = _decisions(solution, 'resource_capacities', r, errors)
    finishes = [None] * n
    events = [{} for _ in range(r)]
    for j in range(n):
        start, mode = starts[j], modes[j]
        valid_start = _integer(start) and start >= 0
        valid_mode = _integer(mode) and 0 <= mode < data['mode_counts'][j]
        if not valid_start:
            errors.append(f'Job {j} must have one nonnegative integer start time.')
        if not valid_mode:
            errors.append(f'Job {j} must select one mode from its own mode set.')
        if not (valid_start and valid_mode):
            continue
        start, mode = int(start), int(mode)
        k = data['job_resources'][j]
        finish = start + data['durations'][j][mode]
        finishes[j] = finish
        if finish > data['time_horizon']:
            errors.append(f'Job {j} finishes at {finish}, after the project deadline.')
        if not any(a <= start and finish <= b for a, b in data['availability_periods'][k]):
            errors.append(f'Job {j} does not fit within a single shift of resource {k}.')
        _record(events[k], start, finish, data['resource_units'][j][mode])
    for i, j in data['precedence_arcs']:
        if finishes[i] is not None and _integer(starts[j]) and starts[j] < finishes[i]:
            errors.append(f'Precedence {i} to {j} is violated. Job {j} starts at {starts[j]} before job {i} finishes at {finishes[i]}.')
    for k, capacity in enumerate(capacities):
        if not _integer(capacity) or capacity < 0:
            errors.append(f'Resource {k} must have a nonnegative integer capacity.')
            continue
        peak, t = _peak(events[k])
        if peak > capacity:
            errors.append(f'Resource {k} requires {peak} units at time {t}, exceeding the provided {capacity}.')
    return errors


def solution_objective(data, solution):
    return float(sum(data['unit_costs'][k] * solution['resource_capacities'][k] for k in range(data['num_resources'])))


def _windows(shifts, release, deadline, duration):
    for opening, closing in shifts:
        first = math.ceil(max(release, opening))
        last = math.floor(min(deadline, closing) - duration)
        if first <= last:
            yield first, last


def random_solutions(data, seed, count):
    if count <= 0 or check_objects(data):
        return []
    rng = random.Random(seed)
    n, r = data['num_jobs'], data['num_resources']
    successors, order, _ = _graph(n, data['precedence_arcs'])
    resources = data['job_resources']
    calendars = data['availability_periods']
    durations = data['durations']
    deadline = data['time_horizon']
    release = [0] * n
    for j in order:
        if not data['mode_counts'][j]:
            return []
        shortest = min(durations[j])
        window = next(_windows(calendars[resources[j]], release[j], deadline, shortest), None)
        if window is None:
            return []
        finish = window[0] + shortest
        for successor in successors[j]:
            release[successor] = max(release[successor], finish)

    results = []
    seen = set()
    duplicates = 0
    while len(results) < count:
        starts = [0] * n
        modes = [0] * n
        events = [{} for _ in range(r)]
        for j in reversed(order):
            # Successors already have starts. The forward releases reserve enough time for predecessors.
            limit = min((starts[s] for s in successors[j]), default=deadline)
            k = resources[j]
            choices = []
            for m in range(data['mode_counts'][j]):
                windows = list(_windows(calendars[k], release[j], limit, durations[j][m]))
                if windows:
                    choices.append((m, windows))
            mode, windows = rng.choice(choices)
            first, last = rng.choice(windows)
            start = rng.randint(first, last)
            starts[j], modes[j] = start, mode
            _record(events[k], start, start + durations[j][mode], data['resource_units'][j][mode])
        capacities = [math.ceil(_peak(resource_events)[0]) for resource_events in events]
        schedule = (tuple(starts), tuple(modes))
        key = (*schedule, tuple(capacities))
        if key in seen:
            duplicates += 1
            if duplicates < 8:
                continue
            if not r:
                break
            # A tightly constrained schedule can still admit several hiring decisions.
            k = rng.randrange(r)
            while key in seen:
                capacities[k] += 1
                key = (*schedule, tuple(capacities))
        candidate = {'start_times': starts, 'selected_modes': modes, 'resource_capacities': capacities}
        if check_solution(data, candidate):
            raise ValueError('Constructed schedule failed independent feasibility checks.')
        seen.add(key)
        results.append(candidate)
        duplicates = 0
    return results
