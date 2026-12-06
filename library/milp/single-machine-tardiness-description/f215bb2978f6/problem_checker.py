import itertools
import math
import random

OBJECTIVE_SENSE = 'minimize'
TIME_TOLERANCE = 1e-9


def _finite_number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def check_objects(data):
    errors = []
    jobs = data.get('jobs')
    if not isinstance(jobs, (list, tuple)):
        errors.append('jobs must be an ordered list of job identifiers.')
        jobs = []
    n = data.get('num_jobs')
    if type(n) is not int or n < 0:
        errors.append('num_jobs must be a nonnegative integer.')
        n = len(jobs)
    elif len(jobs) != n:
        errors.append(f'num_jobs declares {n} jobs, but jobs contains {len(jobs)} entries.')

    fields = ('processing_times', 'release_dates', 'due_dates', 'weights')
    arrays = {}
    for field in fields:
        values = data.get(field)
        arrays[field] = values if isinstance(values, (list, tuple)) else ()
        if len(arrays[field]) > max(n, len(jobs)):
            errors.append(f'{field} contains entries with no corresponding job.')

    seen = set()
    for j in range(max(n, len(jobs))):
        label = f'Job at index {j}'
        if j >= len(jobs) or jobs[j] is None:
            errors.append(f'{label} is missing its identifier.')
        else:
            identifier = jobs[j]
            label = f'Job {identifier!r} at index {j}'
            try:
                if identifier in seen:
                    errors.append(f'{label} repeats an earlier job identifier.')
                seen.add(identifier)
            except TypeError:
                errors.append(f'{label} has an invalid identifier.')
        for field in fields:
            values = arrays[field]
            if j >= len(values) or not _finite_number(values[j]):
                errors.append(f'{label} requires a finite numeric value in {field}.')
                continue
            value = values[j]
            if field == 'processing_times' and (value <= 0 or value != int(value)):
                errors.append(f'{label} requires a positive integer processing time.')
            if field == 'weights' and value <= 0:
                errors.append(f'{label} requires a positive weight.')
    return errors


def check_solution(data, solution):
    errors = check_objects(data)
    if errors:
        return errors
    starts = solution.get('start_times') if isinstance(solution, dict) else None
    if not isinstance(starts, (list, tuple)):
        return ['start_times must contain one real start time per job in job index order.']
    n = data['num_jobs']
    if len(starts) != n:
        errors.append(f'Expected exactly {n} start times, received {len(starts)}.')

    jobs = data['jobs']
    durations = data['processing_times']
    order = []
    for j in range(min(n, len(starts))):
        start = starts[j]
        if not _finite_number(start):
            errors.append(f'Job {jobs[j]!r} requires one finite real start time.')
            continue
        if data['release_dates'][j] - start > TIME_TOLERANCE:
            errors.append(f'Job {jobs[j]!r} starts before its release date.')
        order.append(j)

    order.sort(key=lambda j: starts[j])
    for position, i in enumerate(order):
        for k in range(position + 1, len(order)):
            j = order[k]
            elapsed = starts[j] - starts[i]
            if durations[i] - elapsed <= TIME_TOLERANCE:
                break
            errors.append(f'Jobs {jobs[i]!r} and {jobs[j]!r} overlap on the machine.')
    return errors


def solution_objective(data, solution):
    n = data['num_jobs']
    starts = solution['start_times']
    if not isinstance(starts, (list, tuple)) or len(starts) != n or not all(_finite_number(s) for s in starts):
        raise ValueError('Computing total weighted tardiness requires one finite start time per job.')
    durations = data['processing_times']
    dues = data['due_dates']
    weights = data['weights']
    return math.fsum(weights[j] * max(0, starts[j] + durations[j] - dues[j]) for j in range(n))


def _schedule_order(data, order):
    releases = data['release_dates']
    durations = data['processing_times']
    starts = [0.0] * len(order)
    available = min(releases, default=0.0)
    for j in order:
        start = max(available, releases[j])
        starts[j] = start
        available = start + durations[j]
    return {'start_times': starts}


def random_solutions(data, seed, count):
    if count <= 0:
        return []
    errors = check_objects(data)
    if errors:
        raise ValueError(errors[0])
    rng = random.Random(seed)
    order = list(range(data['num_jobs']))
    seen = set()
    solutions = []
    consecutive_repeats = 0
    while len(solutions) < count and consecutive_repeats < 8:
        rng.shuffle(order)
        key = tuple(order)
        if key in seen:
            consecutive_repeats += 1
            continue
        seen.add(key)
        solutions.append(_schedule_order(data, key))
        consecutive_repeats = 0
    if len(solutions) < count:
        for key in itertools.permutations(order):
            if key not in seen:
                solutions.append(_schedule_order(data, key))
                if len(solutions) == count:
                    break
    return solutions
