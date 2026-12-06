import math
import random

OBJECTIVE_SENSE = 'minimize'
EPS = 1e-7


def _sequence(value):
    return isinstance(value, (list, tuple))


def _at(values, index):
    if _sequence(values) and 0 <= index < len(values):
        return values[index]
    return None


def _number(value):
    return type(value) in (int, float) and math.isfinite(value)


def _index(value, size):
    return type(value) is int and 0 <= value < size


def _identifier(value):
    return type(value) is int or isinstance(value, str) and bool(value.strip())


def _ordinal(value):
    if not isinstance(value, str) or len(value) != 10 or value[4] != '-' or value[7] != '-':
        return None
    parts = value.split('-')
    if len(parts) != 3 or not all(part.isdigit() and part.isascii() for part in parts):
        return None
    year, month, day = map(int, parts)
    leap = year % 4 == 0 and (year % 100 != 0 or year % 400 == 0)
    lengths = (31, 28 + int(leap), 31, 30, 31, 30, 31, 31, 30, 31, 30, 31)
    if year < 1 or not 1 <= month <= 12 or not 1 <= day <= lengths[month - 1]:
        return None
    y = year - 1
    return 365 * y + y // 4 - y // 100 + y // 400 + sum(lengths[:month - 1]) + day


def check_objects(data):
    errors = []
    collections = {}
    for field in ('physicians', 'assignments', 'dates', 'equalization_rules'):
        value = data.get(field)
        if not _sequence(value):
            errors.append(f'{field} is missing or is not an ordered collection.')
            value = None
        collections[field] = value
    people = collections['physicians']
    duties = collections['assignments']
    dates = collections['dates']
    date_values = [_ordinal(date) for date in dates or ()]
    calendar_ok = dates is not None and all(v is not None for v in date_values)
    for p, name in enumerate(people or ()):
        reasons = []
        row = _at(data.get('eligible'), p)
        if not _identifier(name):
            reasons.append('missing physician identifier')
        if duties is None or not _sequence(row) or len(row) != len(duties) or any(type(v) is not bool for v in row):
            reasons.append('assignment eligibility is missing or invalid')
        fte = _at(data.get('fte_percentage'), p)
        if not _number(fte) or fte < 0:
            reasons.append('missing or invalid FTE percentage')
        if reasons:
            errors.append(f'Physician {p} ({name!r}): ' + ', '.join(reasons))
    for a, name in enumerate(duties or ()):
        reasons = []
        if not _identifier(name):
            reasons.append('missing assignment identifier')
        exists = _at(data.get('assignment_exists'), a)
        if not calendar_ok or not _sequence(exists) or len(exists) != len(date_values) or any(type(v) is not bool for v in exists):
            reasons.append('dates of existence are missing or invalid')
        for field in ('minimum_staff', 'maximum_staff'):
            row = _at(data.get(field), a)
            for d in range(len(date_values)):
                if _at(exists, d) is True:
                    value = _at(row, d)
                    if type(value) is not int or value < 0:
                        reasons.append(f'{field} is missing or invalid on day {d}')
        if reasons:
            errors.append(f'Assignment {a} ({name!r}): ' + ', '.join(reasons))
    for r, record in enumerate(collections['equalization_rules'] or ()):
        reasons = []
        rule = record if isinstance(record, dict) else {}
        for field, universe in (('assignments', duties), ('physicians', people), ('dates', dates)):
            scope = rule.get(field)
            if universe is None or not _sequence(scope) or any(not _index(i, len(universe)) for i in scope):
                reasons.append(f'missing or invalid {field} scope')
            elif field == 'dates' and any(date_values[i] is None for i in scope):
                reasons.append('scope refers to an invalid calendar date')
            elif field != 'dates' and any(not _identifier(universe[i]) for i in scope):
                reasons.append(f'{field} scope refers to an unidentified member')
        tolerance = _at(data.get('equalization_tolerance'), r)
        if not _number(tolerance) or tolerance < 0:
            reasons.append('missing or invalid allowed workload difference')
        if reasons:
            errors.append(f'Equalization rule {r}: ' + ', '.join(reasons))
    return errors


def _hard(data, rid):
    if 0 <= rid < 2 * len(data['assignments']) and rid % 2 == 1:
        return True
    return data['rule_is_hard'][str(rid)]


def _scope(record, field):
    return sorted(set(record[field]))


def _rows(data, selected):
    people = range(len(data['physicians']))
    exists = data['assignment_exists']
    eligible = data['eligible']
    calendar = [_ordinal(date) for date in data['dates']]
    day_at = {value: d for d, value in enumerate(calendar)}
    by_person_day = {}
    by_shift = {}
    for p, d, a in selected:
        by_person_day.setdefault((p, d), set()).add(a)
        by_shift.setdefault((a, d), set()).add(p)

    for a in range(len(data['assignments'])):
        k = 0
        for d in range(len(calendar)):
            if exists[a][d]:
                total = len(by_shift.get((a, d), ()))
                label = f'assignment {a}, day {d}'
                yield 2 * a, k, data['minimum_staff'][a][d] - total, 'minimum staffing for ' + label
                yield 2 * a + 1, k, total - data['maximum_staff'][a][d], 'maximum staffing for ' + label
                k += 1

    for rule in data['incompatible_pairs']:
        rid = rule['id']
        a, b = rule['assignments']
        days = [d for d in _scope(rule, 'dates') if exists[a][d] and exists[b][d]]
        if _hard(data, rid):
            for d in days:
                both = by_shift.get((a, d), set()).intersection(by_shift.get((b, d), ()))
                for p in sorted(both):
                    yield rid, 0, 1, f'incompatible assignments {a} and {b} for physician {p}, day {d}'
        else:
            k = 0
            for p in people:
                if eligible[p][a] and eligible[p][b]:
                    for d in days:
                        both = (p, d, a) in selected and (p, d, b) in selected
                        yield rid, k, int(both), f'incompatible assignments {a} and {b} for physician {p}, day {d}'
                        k += 1

    for r, rule in enumerate(data['equalization_rules']):
        group = _scope(rule, 'physicians')
        duties = set(rule['assignments'])
        days = _scope(rule, 'dates')
        weights = data['assignment_weights'][r]
        workload = {p: math.fsum(weights[a][d] for d in days for a in by_person_day.get((p, d), ()) if a in duties) for p in group}
        k = 0
        for p in group:
            for q in group:
                if p != q:
                    excess = workload[p] - workload[q] - data['equalization_tolerance'][r]
                    yield rule['id'], k, excess, f'workload difference for ordered physician pair ({p}, {q})'
                    k += 1

    for rule in data['conditional_rules']:
        k = 0
        for p in _scope(rule, 'physicians'):
            for d in _scope(rule, 'dates'):
                trigger_day = day_at.get(calendar[d] + rule['offset'])
                if trigger_day is None:
                    continue
                present = (p, trigger_day, rule['trigger']) in selected
                active = 0 if present == rule['positive'] else 1
                for branch, clauses in enumerate(rule['branches']):
                    for j, clause in enumerate(clauses):
                        target = day_at.get(calendar[d] + clause['offset'])
                        if target is None:
                            continue
                        needed = 0
                        if branch == active:
                            total = sum((p, target, a) in selected for a in set(clause['assignments']))
                            needed = 1 - total if clause['kind'] == 'require' else total
                        yield rule['id'], k, needed, f'conditional rule for physician {p}, anchor {d}, branch {branch}, clause {j}'
                        k += 1

    for rule in data['block_rules']:
        days = _scope(rule, 'dates')
        duties = set(rule['assignments'])
        lower = rule.get('lower')
        upper = rule.get('upper')
        lower_k = 0
        upper_k = 0
        for p in _scope(rule, 'physicians'):
            work = [bool(duties.intersection(by_person_day.get((p, d), ()))) for d in days]
            remaining = [0] * len(days)
            for i in reversed(range(len(days))):
                if work[i]:
                    remaining[i] = 1
                    if i + 1 < len(days) and calendar[days[i + 1]] == calendar[days[i]] + 1:
                        remaining[i] += remaining[i + 1]
            run = 0
            segment_length = 0
            for i, d in enumerate(days):
                if i == 0 or calendar[d] != calendar[days[i - 1]] + 1:
                    run = 0
                    segment_length = 0
                start = work[i] and run == 0
                segment_length += 1
                run = run + 1 if work[i] else 0
                if lower is not None:
                    needed = lower - remaining[i] if start else 0
                    yield rule['lower_id'], lower_k, needed, f'minimum block for physician {p} starting on day {d}'
                    lower_k += 1
                if upper is not None and segment_length > upper:
                    # Every complete window has an occurrence, including windows with days off.
                    needed = int(run > upper)
                    yield rule['upper_id'], upper_k, needed, f'maximum block for physician {p} in the window ending on day {d}'
                    upper_k += 1

    for rule in data['numeric_rules']:
        p = rule['physician']
        duties = set(rule['assignments'])
        total = sum(len(duties.intersection(by_person_day.get((p, d), ()))) for d in _scope(rule, 'dates'))
        for bound in ('lower', 'upper'):
            limit = rule.get(bound)
            if limit is not None:
                needed = limit - total if bound == 'lower' else total - limit
                yield rule[bound + '_id'], 0, needed, f'{bound} shift quota for physician {p}'


def check_solution(data, solution):
    if not isinstance(solution, dict):
        return ['The solution must contain physician_assignment and rule_violation.']
    errors = []
    records = solution.get('physician_assignment')
    if not _sequence(records):
        errors.append('physician_assignment must be a list of selected triples.')
        records = ()
    sizes = (len(data['physicians']), len(data['dates']), len(data['assignments']))
    seen = set()
    selected = set()
    for i, record in enumerate(records):
        if not _sequence(record) or len(record) != 3 or not all(_index(v, size) for v, size in zip(record, sizes)):
            errors.append(f'Assignment entry {i} is not a triple of valid positions.')
            continue
        triple = tuple(record)
        if triple in seen:
            errors.append(f'Binary assignment {triple} is listed more than once.')
            continue
        seen.add(triple)
        p, d, a = triple
        credentialed = data['eligible'][p][a]
        exists = data['assignment_exists'][a][d]
        if not credentialed:
            errors.append(f'Physician {p} is ineligible for assignment {a} on day {d}.')
        if not exists:
            errors.append(f'Physician {p} holds assignment {a} on day {d} when it does not exist.')
        if credentialed and exists:
            selected.add(triple)
    for record in data['entered_assignments']:
        if tuple(record) not in selected:
            errors.append(f'Previously entered assignment {tuple(record)} is missing.')
    slack = solution.get('rule_violation')
    if not isinstance(slack, dict):
        errors.append('rule_violation must be a map of occurrence keys to nonnegative relaxations.')
        slack = {}
    unmatched = set(slack)
    for rid, k, needed, label in _rows(data, selected):
        if _hard(data, rid):
            if needed > EPS:
                errors.append(f'Hard rule {rid} violates {label} by {needed:g}.')
            continue
        key = f'{rid}_{k}'
        unmatched.discard(key)
        value = slack.get(key, 0)
        if not _number(value) or value < 0:
            errors.append(f'Relaxation {key} must be finite and nonnegative.')
        elif needed > value + EPS:
            errors.append(f'{key} requires {needed:g} for {label}, but only {value:g} was supplied.')
    for key in sorted(unmatched, key=repr):
        errors.append(f'{key!r} is not an occurrence of a soft rule.')
    return errors


def solution_objective(data, solution):
    prices = data['rule_penalties']
    return math.fsum(prices[key.split('_', 1)[0]] * value for key, value in solution['rule_violation'].items())


def _construct(data, fixed, conflicts, rng):
    selected = fixed.copy()
    occupied = {}
    staff = {}
    for p, d, a in fixed:
        occupied.setdefault((p, d), set()).add(a)
        staff[a, d] = staff.get((a, d), 0) + 1
    mandatory = []
    optional = []
    for a in range(len(data['assignments'])):
        for d in range(len(data['dates'])):
            if not data['assignment_exists'][a][d]:
                continue
            cap = data['maximum_staff'][a][d]
            lo = min(cap, data['minimum_staff'][a][d])
            if _hard(data, 2 * a) and lo:
                mandatory.append((a, d, lo))
                target = rng.randint(lo, cap)
            else:
                target = rng.randint(0, cap) if rng.random() < 0.5 else lo
            if target:
                optional.append((a, d, target))
    rng.shuffle(mandatory)
    rng.shuffle(optional)
    for a, d, target in mandatory + optional:
        gap = target - staff.get((a, d), 0)
        if gap <= 0:
            continue
        blocked = conflicts.get((a, d), set())
        pool = []
        for p in range(len(data['physicians'])):
            held = occupied.get((p, d), set())
            if data['eligible'][p][a] and a not in held and blocked.isdisjoint(held):
                pool.append(p)
        for p in rng.sample(pool, min(gap, len(pool))):
            occupied.setdefault((p, d), set()).add(a)
            selected.add((p, d, a))
            staff[a, d] = staff.get((a, d), 0) + 1
    return selected


def random_solutions(data, seed, count):
    if count <= 0:
        return []
    rng = random.Random(seed)
    fixed = set(map(tuple, data['entered_assignments']))
    conflicts = {}
    for rule in data['incompatible_pairs']:
        if _hard(data, rule['id']):
            a, b = rule['assignments']
            for d in rule['dates']:
                conflicts.setdefault((a, d), set()).add(b)
                conflicts.setdefault((b, d), set()).add(a)
    results = []
    seen = set()
    for attempt in range(max(24, 8 * count)):
        selected = fixed if attempt == 1 else _construct(data, fixed, conflicts, rng)
        signature = frozenset(selected)
        if signature in seen:
            continue
        seen.add(signature)
        slack = {}
        for rid, k, needed, label in _rows(data, selected):
            if needed > 0:
                if _hard(data, rid):
                    if needed > EPS:
                        break
                else:
                    slack[f'{rid}_{k}'] = needed
        else:
            candidate = {'physician_assignment': [list(t) for t in sorted(selected)], 'rule_violation': slack}
            if not check_solution(data, candidate):
                results.append(candidate)
                if len(results) == count:
                    break
    return results
