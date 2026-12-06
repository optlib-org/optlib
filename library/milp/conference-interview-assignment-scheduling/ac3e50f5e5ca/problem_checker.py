import math
import random
from collections import Counter
from itertools import combinations, permutations


OBJECTIVE_SENSE = 'minimize'


def _sequence(value):
    return isinstance(value, (list, tuple))


def _at(values, index):
    if _sequence(values) and 0 <= index < len(values):
        return values[index]
    return None


def _data_integer(value):
    return type(value) is int or (type(value) is float and value.is_integer())


def _solution_integer(value, low, high):
    if type(value) is int:
        return value if low <= value <= high else None
    if type(value) is not float or not math.isfinite(value):
        return None
    nearest = round(value)
    if not low <= nearest <= high:
        return None
    tolerance = 1e-6 + 1e-6 * max(abs(value), abs(nearest))
    return nearest if abs(value - nearest) <= tolerance else None


def check_objects(data):
    errors = []
    dims = {}
    for key in ('num_students', 'num_companies', 'num_days', 'sessions_per_day'):
        value = data.get(key)
        if _data_integer(value) and value >= 0:
            dims[key] = int(value)
        else:
            dims[key] = None
            errors.append(f'{key} is missing or does not give a nonnegative integer dimension.')
    n = dims['num_students']
    m = dims['num_companies']
    days = dims['num_days']
    periods = dims['sessions_per_day']
    for d in range(1, max(5, days or 0) + 1):
        if days is None or d > days:
            errors.append(f'Conference day {d} is missing from the five-day calendar.')
        elif d > 5:
            errors.append(f'Conference day {d} lies outside the five-day calendar.')
        elif periods != 4:
            errors.append(f'Conference day {d} must contain sessions {4*d-3} through {4*d}.')
    ratings = data.get('preferences')
    records = data.get('available_sessions')
    rating_rows = len(ratings) if _sequence(ratings) else 0
    availability_rows = len(records) if _sequence(records) else 0
    for i in range(max(n or 0, rating_rows)):
        row = _at(ratings, i)
        width = len(row) if _sequence(row) else 0
        for j in range(max(m or 0, width)):
            value = _at(row, j)
            if (n is not None and i >= n) or (m is not None and j >= m):
                errors.append(f'Preference entry [{i}, {j}] has no corresponding student-company pair.')
            elif not _data_integer(value) or not 1 <= value <= 5:
                errors.append(f'Preference entry [{i}, {j}] must give an integer rating from 1 to 5.')
    calendar_end = min(20, (days or 0) * (periods or 0))
    for i in range(max(n or 0, availability_rows)):
        row = _at(records, i)
        if n is not None and i >= n:
            errors.append(f'Availability record {i} has no corresponding student.')
        elif not (_sequence(row) and len(row) == 5 and all(_data_integer(t) and 1 <= t <= calendar_end for t in row) and len(set(row)) == 5):
            errors.append(f'Availability record {i} must identify five distinct conference sessions.')
    return errors


def _field(solution, name, length, errors):
    values = solution.get(name)
    if not _sequence(values):
        errors.append(f'{name} must be a list.')
        return ()
    if length is not None and len(values) != length:
        errors.append(f'{name} contains {len(values)} entries and requires {length}.')
    return values


def _quota(row):
    return min(3, sum(value <= 3 for value in row))


def _evaluate(data, solution):
    errors = []
    if not isinstance(solution, dict):
        return ['The solution must be a mapping containing the five solution fields.'], 0.0
    n, m = data['num_students'], data['num_companies']
    days, periods = data['num_days'], data['sessions_per_day']
    suites = data['suite_limit']
    assignments = _field(solution, 'interview_assignments', None, errors)
    rooms = _field(solution, 'interview_suites', len(assignments), errors)
    flags = _field(solution, 'suite_used', suites, errors)
    first = _field(solution, 'company_first_day', m, errors)
    last = _field(solution, 'company_last_day', m, errors)
    student_count = [0] * n
    preference_cost = [0] * n
    company_count = [0] * m
    earliest, latest = [days + 1] * m, [0] * m
    pairs, student_times, company_times, room_times = Counter(), Counter(), Counter(), Counter()
    seen = set()
    used = set()
    for a, entry in enumerate(assignments):
        room = _solution_integer(_at(rooms, a), 1, suites)
        if room is None:
            errors.append(f'Interview {a} needs one suite identifier in 1 through {suites}.')
        if not _sequence(entry) or len(entry) != 3:
            errors.append(f'Interview assignment {a} must contain a student, company and session.')
            continue
        i = _solution_integer(entry[0], 0, n - 1)
        j = _solution_integer(entry[1], 0, m - 1)
        t = _solution_integer(entry[2], 1, days * periods)
        if i is None or j is None or t is None:
            errors.append(f'Interview assignment {a} has an invalid student, company or session identifier.')
            continue
        key = (i, j, t)
        if key in seen:
            errors.append(f'Binary interview assignment {key} appears more than once.')
        seen.add(key)
        if t not in data['available_sessions'][i]:
            errors.append(f'Student {i} is unavailable for interview {a} in session {t}.')
        student_count[i] += 1
        preference_cost[i] += data['preferences'][i][j]
        company_count[j] += 1
        pairs[i, j] += 1
        student_times[i, t] += 1
        company_times[j, t] += 1
        d = 1 + (t - 1) // periods
        earliest[j] = min(earliest[j], d)
        latest[j] = max(latest[j], d)
        if room is not None:
            room_times[room, t] += 1
            used.add(room)
    for i in range(n):
        row = data['preferences'][i]
        k = _quota(row)
        if student_count[i] != k:
            errors.append(f'Student {i} has {student_count[i]} interviews and requires {k}.')
        regret = preference_cost[i] - sum(sorted(row)[:k])
        if regret > 1:
            errors.append(f'Student {i} has regret {regret}, exceeding 1.')
    for (i, j), total in pairs.items():
        if total > 1:
            errors.append(f'Student {i} has {total} interviews with company {j}.')
    for (i, t), total in student_times.items():
        if total > 1:
            errors.append(f'Student {i} has {total} interviews in session {t}.')
    for (j, t), total in company_times.items():
        limit = data['company_parallel_limits'][j]
        if total > limit:
            errors.append(f'Company {j} has {total} interviews in session {t}, exceeding {limit}.')
    for (room, t), total in room_times.items():
        if total > 1:
            errors.append(f'Suite {room} hosts {total} interviews in session {t}.')
    for r in range(1, suites + 1):
        raw = _at(flags, r - 1)
        flag = int(raw) if type(raw) is bool else _solution_integer(raw, 0, 1)
        if flag is None:
            errors.append(f'Suite {r} needs a binary weekly use indicator.')
        elif flag != int(r in used):
            errors.append(f'Suite {r} has a weekly use indicator inconsistent with its interviews.')
    cost = sum(preference_cost) + len(used) * data['suite_weekly_rate']
    for j in range(m):
        total = company_count[j]
        low, high = data['company_lower_bounds'][j], data['company_upper_bounds'][j]
        if not low <= total <= high:
            errors.append(f'Company {j} has {total} interviews outside its bounds [{low}, {high}].')
        for label, field, expected in [('first', first, earliest[j]), ('last', last, latest[j])]:
            date = _solution_integer(_at(field, j), 1, days)
            if date is None:
                errors.append(f'Company {j} needs an integer {label} day from 1 through {days}.')
            elif total and date != expected:
                errors.append(f'Company {j} reports {date} as its {label} day, but its interviews give {expected}.')
        if total:
            cost += (latest[j] - earliest[j] + 1) * data['company_daily_rates'][j]
    return errors, float(cost)


def check_solution(data, solution):
    return _evaluate(data, solution)[0]


def solution_objective(data, solution):
    return _evaluate(data, solution)[1]


def _marginal(load, low, high):
    return int(load >= high) - int(load < low)


def _allocate(domains, lower, upper, rng):
    # A choice consumes one unit of each resource it lists. Its marginal cost
    # is the change in total shortfall and excess across all resource bounds.
    if any(not domain for domain in domains):
        return None
    selected = [None] * len(domains)
    load = [0] * len(lower)
    price = [_marginal(0, lo, hi) for lo, hi in zip(lower, upper)]
    order = list(range(len(domains)))
    best_violation = None
    stale = 0
    for sweep in range(48):
        rng.shuffle(order)
        if sweep == 0:
            order.sort(key=lambda i: len(domains[i]))
        perturb = stale >= 5
        for i in order:
            previous = selected[i]
            if previous is not None and len(domains[i]) == 1:
                continue
            if previous is not None:
                for r in previous:
                    load[r] -= 1
                    price[r] = _marginal(load[r], lower[r], upper[r])
            if perturb and rng.random() < 0.12:
                choice = rng.choice(domains[i])
            else:
                ties = []
                best_score = None
                for option in domains[i]:
                    score = sum(price[r] for r in option)
                    if best_score is None or score < best_score:
                        best_score = score
                        ties = [option]
                    elif score == best_score:
                        ties.append(option)
                choice = rng.choice(ties)
            selected[i] = choice
            for r in choice:
                load[r] += 1
                price[r] = _marginal(load[r], lower[r], upper[r])
        violation = sum(max(0, lo - x) + max(0, x - hi) for x, lo, hi in zip(load, lower, upper))
        if violation == 0:
            return selected
        if best_violation is None or violation < best_violation:
            best_violation = violation
            stale = 0
        else:
            stale = 0 if perturb else stale + 1
    return None


def _schedule(data, companies, rng):
    periods = data['sessions_per_day']
    horizon = data['num_days'] * periods
    room_limit = data['suite_limit']
    upper = [room_limit] * horizon
    for cap in data['company_parallel_limits']:
        upper.extend([cap] * horizon)
    domains = []
    for i, group in enumerate(companies):
        slots = [t - 1 for t in data['available_sessions'][i]]
        options = []
        for times in permutations(slots, len(group)):
            # The first block counts suite demand per session. Each subsequent
            # block counts simultaneous interviews for one company.
            company_slots = tuple((j + 1) * horizon + t for j, t in zip(group, times))
            options.append(times + company_slots)
        domains.append(options)
    chosen = _allocate(domains, [0] * len(upper), upper, rng)
    if chosen is None:
        return None
    assignments = []
    by_session = [[] for _ in range(horizon)]
    first = [data['num_days'] + 1] * data['num_companies']
    last = [0] * data['num_companies']
    for i, group in enumerate(companies):
        for j, t in zip(group, chosen[i][:len(group)]):
            by_session[t].append(len(assignments))
            assignments.append([i, j, t + 1])
            d = 1 + t // periods
            first[j] = min(first[j], d)
            last[j] = max(last[j], d)
    peak = max((len(events) for events in by_session), default=0)
    width = rng.choice([peak, rng.randint(peak, min(room_limit, len(assignments)))])
    pool = rng.sample(range(1, room_limit + 1), width)
    rooms = [0] * len(assignments)
    flags = [0] * room_limit
    for events in by_session:
        for a, room in zip(events, rng.sample(pool, len(events))):
            rooms[a] = room
            flags[room - 1] = 1
    for j in range(len(last)):
        if last[j] == 0:
            first[j] = last[j] = 1
    return {'interview_assignments': assignments, 'interview_suites': rooms, 'suite_used': flags, 'company_first_day': first, 'company_last_day': last}


def random_solutions(data, seed, count):
    if count <= 0:
        return []
    rng = random.Random(seed)
    n, m = data['num_students'], data['num_companies']
    domains = []
    for i in range(n):
        row = data['preferences'][i]
        k = _quota(row)
        ceiling = sum(sorted(row)[:k]) + 1
        domains.append([group for group in combinations(range(m), k) if sum(row[j] for j in group) <= ceiling])
    lower, upper = data['company_lower_bounds'], data['company_upper_bounds']
    results = []
    seen = set()
    misses = 0
    while len(results) < count and misses < 8:
        misses += 1
        groups = _allocate(domains, lower, upper, rng)
        if groups is None:
            continue
        candidate = _schedule(data, groups, rng)
        if candidate is None or check_solution(data, candidate):
            continue
        key = tuple(tuple(entry) + (room,) for entry, room in zip(candidate['interview_assignments'], candidate['interview_suites']))
        if key not in seen:
            seen.add(key)
            results.append(candidate)
            misses = 0
    return results
