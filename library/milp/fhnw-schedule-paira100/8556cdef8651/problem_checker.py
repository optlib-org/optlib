import math
import random


OBJECTIVE_SENSE = 'maximize'
_ATTRIBUTES = ('processing_times', 'release_dates', 'due_dates', 'project_values')


def _array(value):
    return isinstance(value, (list, tuple))


def _nonnegative_integer(value):
    if type(value) is int:
        return value >= 0
    return type(value) is float and value >= 0 and value.is_integer()


def _finite_time(value):
    return type(value) is int or (type(value) is float and math.isfinite(value))


def check_objects(data):
    if not isinstance(data, dict):
        return ['The instance must supply the project data.']
    errors = []
    n = data.get('num_projects')
    valid_count = type(n) is int and n >= 0
    if not valid_count:
        errors.append('num_projects must be a nonnegative integer count.')
    projects = data.get('projects')
    if not _array(projects):
        errors.append('The ordered list of project identifiers is missing or invalid.')
        projects = ()
    if valid_count and len(projects) != n:
        errors.append(f'projects contains {len(projects)} identifiers for {n} projects.')
    for j, project in enumerate(projects):
        invalid = []
        for field in _ATTRIBUTES:
            values = data.get(field)
            if not _array(values) or j >= len(values) or not _nonnegative_integer(values[j]):
                invalid.append(field)
        if invalid:
            names = ', '.join(invalid)
            errors.append(f'Project {project!r} at position {j} needs a nonnegative integer entry in {names}.')
    for field in _ATTRIBUTES:
        values = data.get(field)
        if _array(values) and len(values) > len(projects):
            errors.append(f'{field} contains entries without corresponding project identifiers.')
    return errors


def _ratio(time):
    if type(time) is int:
        return time, 1
    return time.as_integer_ratio()


def check_solution(data, solution):
    errors = check_objects(data)
    if errors:
        return errors
    if not isinstance(solution, dict):
        return ['The solution must supply a selection vector.']
    n = data['num_projects']
    selected = solution.get('selected')
    if not _array(selected):
        return ['selected must contain one binary entry per project.']
    if len(selected) != n:
        errors.append(f'selected has {len(selected)} entries for {n} projects.')
    starts = solution.get('start_times', ())
    if not _array(starts):
        errors.append('start_times must be a project-indexed array when supplied.')
        starts = ()
    if len(starts) > n:
        errors.append('start_times contains entries beyond the project count.')

    intervals = []
    for j in range(min(n, len(selected))):
        flag = selected[j]
        project = data['projects'][j]
        if type(flag) not in (int, float, bool) or flag not in (0, 1):
            errors.append(f'Project {project!r} needs a binary selection entry.')
            continue
        if not flag:
            continue
        start = starts[j] if j < len(starts) else None
        if not _finite_time(start):
            errors.append(f'Selected project {project!r} needs a finite real start time.')
            continue
        if start < 0:
            errors.append(f'Project {project!r} has a negative start time.')
        if start < data['release_dates'][j]:
            errors.append(f'Project {project!r} starts before its release date.')
        duration = int(data['processing_times'][j])
        if start > int(data['due_dates'][j]) - duration:
            errors.append(f'Project {project!r} completes after its deadline.')
        if duration > 0:
            numerator, denominator = _ratio(start)
            intervals.append((start, j, numerator, denominator, duration))

    intervals.sort()
    for k, (_, j, numerator, denominator, duration) in enumerate(intervals):
        finish_numerator = numerator + duration * denominator
        for h in range(k + 1, len(intervals)):
            _, other, next_numerator, next_denominator, _ = intervals[h]
            if next_numerator * denominator >= finish_numerator * next_denominator:
                break
            first = data['projects'][j]
            second = data['projects'][other]
            errors.append(f'Projects {first!r} and {second!r} overlap on the shared resource.')
    return errors


def solution_objective(data, solution):
    return float(sum(int(data['project_values'][j]) for j in range(data['num_projects']) if solution['selected'][j] == 1))


def _sample_start(low, high, rng):
    if low == high:
        return low
    if high < 2 ** 44 and rng.random() < 0.5:
        # All sampled ticks are exactly representable as binary floats.
        return rng.randint(low * 256, high * 256) / 256
    return rng.randint(low, high)


def random_solutions(data, seed, count):
    if count <= 0 or check_objects(data):
        return []
    rng = random.Random(seed)
    n = data['num_projects']
    durations = [int(p) for p in data['processing_times']]
    releases = [int(r) for r in data['release_dates']]
    latest = [int(d) - p for d, p in zip(data['due_dates'], durations)]
    eligible = [j for j in range(n) if releases[j] <= latest[j]]
    empty = {'selected': [0] * n, 'start_times': [None] * n}
    if not eligible:
        return [empty]

    results = []
    seen = set()
    for attempt in range(12 * count + 12):
        order = eligible.copy()
        rng.shuffle(order)
        if attempt % 3 == 0:
            order.sort(key=lambda j: latest[j] + durations[j])
        selected = [0] * n
        starts = [None] * n
        positive = []
        available = 0
        keep = rng.uniform(0.25, 1.0)
        for j in order:
            if attempt and rng.random() > keep:
                continue
            if durations[j] == 0:
                starts[j] = _sample_start(releases[j], latest[j], rng)
            else:
                earliest = max(available, releases[j])
                if earliest > latest[j]:
                    continue
                starts[j] = earliest
                available = earliest + durations[j]
                positive.append(j)
            selected[j] = 1

        # Work backwards so each sampled delay leaves the next project feasible.
        next_start = None
        for j in reversed(positive):
            upper = latest[j]
            if next_start is not None:
                upper = min(upper, math.floor(next_start) - durations[j])
            starts[j] = _sample_start(starts[j], upper, rng)
            next_start = starts[j]
        key = tuple(starts)
        if key in seen:
            continue
        candidate = {'selected': selected, 'start_times': starts}
        if not check_solution(data, candidate):
            results.append(candidate)
            seen.add(key)
            if len(results) == count:
                break
    if len(results) < count and tuple(empty['start_times']) not in seen:
        results.append(empty)
    return results
