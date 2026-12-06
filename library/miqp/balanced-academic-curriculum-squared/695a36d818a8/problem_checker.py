import itertools
import math
import random


OBJECTIVE_SENSE = 'minimize'


def _number(value):
    return isinstance(value, (int, float)) and math.isfinite(value)


def _integer(value):
    return not isinstance(value, bool) and _number(value) and value == int(value)


def _le(left, right):
    return left <= right or left - right <= 1e-6 + 1e-6 * max(abs(left), abs(right))


def _equal(left, right):
    return _le(left, right) and _le(right, left)


def check_objects(data):
    errors = []
    n = data.get('num_courses')
    if not isinstance(n, int) or isinstance(n, bool) or n < 0:
        return ['The number of curriculum courses must be a nonnegative integer.']
    credits = data.get('course_credits')
    if not isinstance(credits, (list, tuple)):
        errors.append('The course workload list is missing or malformed.')
        credits = []
    for i in range(max(n, len(credits))):
        if i >= n:
            errors.append(f'Course {i + 1} is outside the declared curriculum.')
        elif i >= len(credits):
            errors.append(f'Course {i + 1} is missing its workload in credits.')
        elif not _integer(credits[i]) or credits[i] < 0:
            errors.append(f'Course {i + 1} must have a nonnegative integer workload in credits.')
    edges = data.get('prerequisites')
    if not isinstance(edges, (list, tuple, set, frozenset)):
        return errors + ['The prerequisite relationship collection is missing or malformed.']
    for k, edge in enumerate(edges, 1):
        if not isinstance(edge, (list, tuple)) or len(edge) != 2:
            errors.append(f'Prerequisite relationship {k} must be an ordered pair of course IDs.')
            continue
        a, b = edge
        if not all(_integer(v) and 1 <= v <= min(n, len(credits)) for v in edge):
            errors.append(f'Prerequisite relationship {k} {edge!r} must reference two courses in the curriculum.')
        elif a == b:
            errors.append(f'Prerequisite relationship {k} {edge!r} must reference distinct courses.')
    return errors


def _data_errors(data):
    errors = check_objects(data)
    m = data.get('num_periods')
    if not isinstance(m, int) or isinstance(m, bool) or m < 1:
        errors.append('The number of academic periods must be a positive integer.')
    for field in ('min_courses_per_period', 'max_courses_per_period', 'min_load_per_period', 'max_load_per_period'):
        if not _number(data.get(field)):
            errors.append(f'{field} must be a finite number.')
    return errors


def _bounds(data):
    return (data['min_courses_per_period'], data['max_courses_per_period'],
            data['min_load_per_period'], data['max_load_per_period'])


def check_solution(data, solution):
    errors = _data_errors(data)
    if errors:
        return errors
    n, m = data['num_courses'], data['num_periods']
    matrix = solution.get('course_assignment') if isinstance(solution, dict) else None
    if not isinstance(matrix, (list, tuple)) or len(matrix) != n:
        return [f'course_assignment must contain exactly {n} course rows.']
    for i, row in enumerate(matrix, 1):
        if not isinstance(row, (list, tuple)) or len(row) != m:
            errors.append(f'Course {i} must have exactly {m} assignment entries.')
        else:
            for j, value in enumerate(row, 1):
                if not _number(value):
                    errors.append(f'Course {i}, period {j} must have a finite numeric assignment.')
    if errors:
        return errors

    earlier = []
    for i, row in enumerate(matrix, 1):
        prefix = [0]
        for j, value in enumerate(row, 1):
            if not (_equal(value, 0) or _equal(value, 1)):
                errors.append(f'Course {i}, period {j} has a nonbinary assignment of {value}.')
            prefix.append(prefix[-1] + value)
        if not _equal(prefix[-1], 1):
            errors.append(f'Course {i} must be assigned exactly once. Its row sums to {prefix[-1]}.')
        earlier.append(prefix)
    for a, b in sorted(set(tuple(map(int, edge)) for edge in data['prerequisites'])):
        if any(not _le(matrix[b - 1][j], earlier[a - 1][j]) for j in range(m)):
            errors.append(f'Prerequisite course {a} must be taught before course {b}.')

    min_count, max_count, min_load, max_load = _bounds(data)
    credits = data['course_credits']
    for j in range(m):
        count = sum(row[j] for row in matrix)
        load = sum(credits[i] * matrix[i][j] for i in range(n))
        if not _le(min_count, count):
            errors.append(f'Period {j + 1} has {count} courses, below the minimum of {min_count}.')
        if not _le(count, max_count):
            errors.append(f'Period {j + 1} has {count} courses, above the maximum of {max_count}.')
        if not _le(min_load, load):
            errors.append(f'Period {j + 1} has {load} credits, below the minimum of {min_load}.')
        if not _le(load, max_load):
            errors.append(f'Period {j + 1} has {load} credits, above the maximum of {max_load}.')
    return errors


def solution_objective(data, solution):
    n, m = data['num_courses'], data['num_periods']
    credits = data['course_credits']
    matrix = solution['course_assignment']
    total = sum(credits[i] for i in range(n))
    loads = (sum(credits[i] * matrix[i][j] for i in range(n)) for j in range(m))
    return float(sum((m * load - total) ** 2 for load in loads))


def _fits(count, load, bounds):
    lo, hi, low_load, high_load = bounds
    return _le(lo, count) and _le(count, hi) and _le(low_load, load) and _le(load, high_load)


def _totals(plan, credits, m):
    counts, loads = [0] * m, [0] * m
    for i, period in enumerate(plan):
        counts[period] += 1
        loads[period] += credits[i]
    return counts, loads


def _valid(plan, credits, m, edges, bounds):
    if plan is None or any(plan[a] >= plan[b] for a, b in edges):
        return False
    counts, loads = _totals(plan, credits, m)
    return all(_fits(counts[j], loads[j], bounds) for j in range(m))


def _initial_groups(data):
    n, m = data['num_courses'], data['num_periods']
    hint = data.get('preliminary_periods')
    if not isinstance(hint, (list, tuple)) or len(hint) != n:
        return None
    groups = [[] for _ in range(m)]
    for i, p in enumerate(hint):
        if not _integer(p) or not 1 <= p <= m:
            return None
        groups[int(p) - 1].append(i)
    groups = [group for group in groups if group]
    while len(groups) < m and groups:
        k = max(range(len(groups)), key=lambda j: len(groups[j]))
        group = groups[k]
        half = len(group) // 2
        if not half:
            break
        groups[k:k + 1] = [group[:half], group[half:]]
    plan = [0] * n
    for j, group in enumerate(groups):
        for i in group:
            plan[i] = j
    return tuple(plan)


def _construct(credits, m, pred, succ, bounds, rng):
    n = len(credits)
    remaining = [len(parents) for parents in pred]
    ready = [i for i in range(n) if not remaining[i]]
    order = []
    while ready:
        k = rng.randrange(len(ready))
        ready[k], ready[-1] = ready[-1], ready[k]
        i = ready.pop()
        order.append(i)
        for b in succ[i]:
            remaining[b] -= 1
            if remaining[b] == 0:
                ready.append(b)
    if len(order) != n:
        return None
    latest = [m - 1] * n
    for i in reversed(order):
        if succ[i]:
            latest[i] = min(latest[b] for b in succ[i]) - 1
    counts, loads = [0] * m, [0] * m
    plan = [0] * n
    mean_count = max(1, n / m)
    mean_load = max(1, sum(credits) / m)
    for i in order:
        earliest = max((plan[a] + 1 for a in pred[i]), default=0)
        choices = [j for j in range(earliest, latest[i] + 1)
                   if _le(counts[j] + 1, bounds[1]) and _le(loads[j] + credits[i], bounds[3])]
        if not choices:
            return None
        j = min(choices, key=lambda p: counts[p] / mean_count + loads[p] / mean_load + rng.random() * 0.5)
        plan[i] = j
        counts[j] += 1
        loads[j] += credits[i]
    return tuple(plan)


def _neighbors(plan, credits, m, pred, succ, bounds, rng):
    counts, loads = _totals(plan, credits, m)
    courses = list(range(len(plan)))
    rng.shuffle(courses)
    periods = list(range(m))
    rng.shuffle(periods)

    def allowed(i, dest, other=-1, other_dest=-1):
        return (all((other_dest if a == other else plan[a]) < dest for a in pred[i]) and
                all(dest < (other_dest if b == other else plan[b]) for b in succ[i]))

    for k, i in enumerate(courses):
        src, weight = plan[i], credits[i]
        if _fits(counts[src] - 1, loads[src] - weight, bounds):
            for dest in periods:
                if dest == src or not _fits(counts[dest] + 1, loads[dest] + weight, bounds):
                    continue
                if allowed(i, dest):
                    candidate = list(plan)
                    candidate[i] = dest
                    yield tuple(candidate)
        for h in courses[k + 1:]:
            dest = plan[h]
            if src == dest:
                continue
            delta = credits[h] - weight
            if not (_fits(counts[src], loads[src] + delta, bounds) and
                    _fits(counts[dest], loads[dest] - delta, bounds)):
                continue
            if allowed(i, dest, h, src) and allowed(h, src, i, dest):
                candidate = list(plan)
                candidate[i], candidate[h] = dest, src
                yield tuple(candidate)


def random_solutions(data, seed, count):
    if count <= 0 or _data_errors(data):
        return []
    rng = random.Random(seed)
    n, m = data['num_courses'], data['num_periods']
    credits, bounds = data['course_credits'], _bounds(data)
    edges = sorted({(int(a) - 1, int(b) - 1) for a, b in data['prerequisites']})
    seen, result = set(), []

    def record(plan):
        if plan in seen:
            return False
        candidate = {'course_assignment': [[int(p == j) for j in range(m)] for p in plan]}
        if check_solution(data, candidate):
            return False
        seen.add(plan)
        result.append(candidate)
        return True

    if m ** n <= 50000:
        domains = [rng.sample(range(m), m) for _ in range(n)]
        for plan in itertools.product(*domains):
            if _valid(plan, credits, m, edges, bounds):
                record(plan)
                if len(result) == count:
                    break
        return result

    pred, succ = [[] for _ in range(n)], [[] for _ in range(n)]
    for a, b in edges:
        pred[b].append(a)
        succ[a].append(b)
    for attempt in range(42):
        if attempt == 1:
            start = _initial_groups(data)
        else:
            start = _construct(credits, m, pred, succ, bounds, rng)
        if not _valid(start, credits, m, edges, bounds) or start in seen:
            continue
        neighbors = _neighbors(start, credits, m, pred, succ, bounds, rng)
        first = next(neighbors, None)
        frontier = []
        for plan in (first, start):
            if plan is not None and record(plan):
                if len(result) == count:
                    return result
                frontier.append(plan)
        while frontier:
            plan = frontier.pop()
            candidates = neighbors if plan == start else _neighbors(plan, credits, m, pred, succ, bounds, rng)
            for candidate in candidates:
                if record(candidate):
                    if len(result) == count:
                        return result
                    frontier.append(candidate)
    return result
