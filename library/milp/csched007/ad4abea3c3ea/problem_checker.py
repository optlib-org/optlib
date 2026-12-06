import math
import random


OBJECTIVE_SENSE = 'minimize'


def _integer(value):
    return type(value) is int or (type(value) is float and value.is_integer())


def _number(value):
    return type(value) is int or (type(value) is float and math.isfinite(value))


def check_objects(data):
    errors = []
    capacity = data.get('machine_capacity')
    if not _number(capacity) or capacity < 2:
        errors.append('Machine 1 requires a processing capacity of at least 2 units.')
    n = data.get('num_jobs')
    if not _integer(n) or n < 0:
        errors.append('A nonnegative integer num_jobs is required to identify the jobs.')
        return errors
    attributes = (('job_durations', 'duration'), ('release_dates', 'release date'),
                  ('due_dates', 'due date'), ('job_sizes', 'capacity demand'),
                  ('job_weights', 'weight'))
    for i in range(int(n)):
        missing = []
        for field, label in attributes:
            values = data.get(field)
            if not isinstance(values, (list, tuple)) or i >= len(values) or not _number(values[i]):
                missing.append(label)
        if missing:
            errors.append(f'Job {i + 1} lacks a numeric value for ' + ', '.join(missing) + '.')
    return errors


def check_solution(data, solution):
    n = data['num_jobs']
    horizon = data['time_horizon']
    starts = solution.get('start_times') if isinstance(solution, dict) else None
    if not isinstance(starts, (list, tuple)):
        return ['The solution must supply a start_times sequence with one integer start per job.']
    errors = []
    if len(starts) != n:
        errors.append(f'Expected one start for each of {n} jobs and received {len(starts)} entries.')
    changes = {}
    for i in range(min(n, len(starts))):
        if not _integer(starts[i]):
            errors.append(f'Job {i + 1} requires an integer start time.')
            continue
        start = int(starts[i])
        end = start + data['job_durations'][i]
        if not 0 <= start <= horizon:
            errors.append(f'Job {i + 1} starts outside the scheduling horizon at {start}.')
        if start < data['release_dates'][i]:
            errors.append(f'Job {i + 1} starts before its release date at {start}.')
        if end > data['due_dates'][i]:
            errors.append(f'Job {i + 1} completes after its due date at {end}.')
        first = max(0, start)
        stop = min(horizon + 1, end)
        if first < stop:
            size = data['job_sizes'][i]
            changes[first] = changes.get(first, 0) + size
            changes[stop] = changes.get(stop, 0) - size
    load = 0
    for t in sorted(changes):
        load += changes[t]
        if load > data['machine_capacity']:
            errors.append(f'Machine capacity is exceeded at time {t} with load {load}.')
            break
    return errors


def solution_objective(data, solution):
    starts = solution['start_times']
    n = data['num_jobs']
    if len(starts) != n or any(not _integer(start) for start in starts):
        raise ValueError('Weighted delay requires one integer start per job.')
    return float(sum(data['job_weights'][i] * (int(starts[i]) - data['release_dates'][i])
                     for i in range(n)))


def _change_load(load, first, stop, amount):
    for t in range(first, stop):
        load[t] += amount


def _available(load, earliest, latest, duration, size, capacity):
    if duration == 0 or size == 0:
        return list(range(earliest, latest + 1))
    options = []
    run = 0
    for t in range(earliest, latest + duration):
        if load[t] + size > capacity:
            run = 0
        else:
            run += 1
            if run >= duration:
                options.append(t + 1 - duration)
    return options


def random_solutions(data, seed, count):
    if count <= 0:
        return []
    rng = random.Random(seed)
    n = data['num_jobs']
    horizon = data['time_horizon']
    capacity = data['machine_capacity']
    duration = data['job_durations']
    size = data['job_sizes']
    due = data['due_dates']
    earliest = [max(0, data['release_dates'][i]) for i in range(n)]
    latest = [min(horizon, due[i] - duration[i]) for i in range(n)]
    if any(earliest[i] > latest[i] for i in range(n)):
        return []
    if n == 0:
        return [{'start_times': []}]

    # Every legal placement covers the intersection of its earliest and latest runs.
    profile_length = max(latest[i] + duration[i] for i in range(n))
    compulsory = [0] * profile_length
    for i in range(n):
        _change_load(compulsory, latest[i], earliest[i] + duration[i], size[i])
    if any(load > capacity for load in compulsory):
        return []

    results = []
    seen = set()
    for attempt in range(40):
        order = list(range(n))
        rng.shuffle(order)
        mode = attempt % 6
        if mode == 0:
            order.sort(key=lambda i: (earliest[i], latest[i] - earliest[i]))
        elif mode == 1:
            order.sort(key=lambda i: (latest[i] - earliest[i], -size[i]))
        elif mode == 2:
            order.sort(key=lambda i: due[i])
        elif mode == 3:
            order.sort(key=lambda i: -earliest[i])
        elif mode == 4:
            order.sort(key=lambda i: -size[i] * duration[i])

        load = compulsory.copy()
        starts = [0] * n
        choices = []
        depth = 0
        backtracks = 0
        budget = max(32, count) if attempt == 39 else 32
        while backtracks <= budget:
            if depth == n:
                key = tuple(starts)
                if key not in seen:
                    candidate = {'start_times': starts.copy()}
                    if not check_solution(data, candidate):
                        seen.add(key)
                        results.append(candidate)
                        if len(results) == count:
                            return results
                        # Restart early to vary decisions near the root of the search.
                        if attempt < 12:
                            break
            else:
                i = order[depth]
                if len(choices) == depth:
                    _change_load(load, latest[i], earliest[i] + duration[i], -size[i])
                    options = _available(load, earliest[i], latest[i], duration[i], size[i], capacity)
                    if mode == 3:
                        pass  # Popping ascending options schedules the latest start first.
                    elif mode == 5 or (attempt >= 6 and rng.random() < 0.35):
                        rng.shuffle(options)
                    else:
                        options.reverse()
                    choices.append(options)
                if choices[depth]:
                    start = choices[depth].pop()
                    starts[i] = start
                    _change_load(load, start, start + duration[i], size[i])
                    depth += 1
                    continue
                choices.pop()
                _change_load(load, latest[i], earliest[i] + duration[i], size[i])
            if depth == 0:
                return results
            depth -= 1
            i = order[depth]
            _change_load(load, starts[i], starts[i] + duration[i], -size[i])
            backtracks += 1
    return results
