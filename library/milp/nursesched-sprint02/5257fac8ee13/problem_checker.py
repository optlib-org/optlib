import math
import random
from itertools import groupby

OBJECTIVE_SENSE = 'minimize'


def _sequence(value):
    return isinstance(value, (list, tuple))


def _calendar_day(date):
    year, month, day = map(int, date.split('-'))
    prior = year - 1
    before_month = (0, 31, 59, 90, 120, 151, 181, 212, 243, 273, 304, 334)
    leap = year % 4 == 0 and (year % 100 != 0 or year % 400 == 0)
    # Day zero was a Monday in the proleptic Gregorian calendar.
    return 365 * prior + prior // 4 - prior // 100 + prior // 400 + before_month[month - 1] + int(month > 2 and leap) + day - 1


def _clock(value):
    return type(value) in (int, float) and 0 <= value < 1440


def _night(shift):
    return shift['start'] == 0 or shift['end'] < shift['start']


def _pattern_error(conditions, shift_ids):
    if not _sequence(conditions) or not conditions:
        return 'requires a nonempty ordered sequence of day and shift conditions'
    first_weekday = None
    for offset, condition in enumerate(conditions):
        if not _sequence(condition) or len(condition) != 2:
            return f'entry {offset} requires a weekday condition and a shift condition'
        weekday, shift = condition
        if weekday is not None:
            if type(weekday) is not int or not 1 <= weekday <= 7:
                return f'entry {offset} has an invalid ISO weekday'
            implied = (weekday - 1 - offset) % 7
            if first_weekday is not None and implied != first_weekday:
                return f'the weekday at entry {offset} is inconsistent with successive days'
            first_weekday = implied
        if shift is None or (shift not in ('any', 'work', 'free') and shift not in shift_ids):
            return f'entry {offset} has an unknown shift condition'
    return None


def check_objects(data):
    errors = []
    contracts = data.get('contract_ids')
    governing = data.get('nurse_contract')
    for n, nurse in enumerate(data.get('nurse_ids', [])):
        contract = governing[n] if _sequence(governing) and n < len(governing) else None
        if contract is None or _sequence(contract) or not _sequence(contracts) or contracts.count(contract) != 1:
            errors.append(f'Nurse {nurse!r} must have exactly one identifiable governing contract.')

    skills = data.get('skill_ids')
    shifts = data.get('shift_types', [])
    shift_ids = []
    for index, entry in enumerate(shifts):
        shift = entry if isinstance(entry, dict) else {}
        sid = shift.get('id', index)
        if shift.get('id') is not None:
            shift_ids.append(shift['id'])
        start, end = shift.get('start'), shift.get('end')
        interval = _clock(start) and _clock(end) and start != end
        required = shift.get('required_skills')
        has_skills = (_sequence(required) and bool(required) and _sequence(skills)
                      and all(skill is not None and skill in skills for skill in required))
        missing = []
        if not interval:
            missing.append('a valid time interval')
        if not has_skills:
            missing.append('a nonempty set of identifiable required skills')
        if missing:
            errors.append(f'Shift type {sid!r} requires ' + ' and '.join(missing) + '.')
        if not interval:
            errors.append(f'Shift type {sid!r} has no valid interval for checking midnight inclusion.')
        elif shift.get('is_night') is True and not _night(shift):
            errors.append(f'Shift type {sid!r} is designated as a night shift but its interval excludes midnight.')

    for index, entry in enumerate(data.get('unwanted_patterns', [])):
        pattern = entry if isinstance(entry, dict) else {}
        reason = _pattern_error(pattern.get('conditions'), shift_ids)
        if reason is not None:
            errors.append(f'Unwanted shift pattern {pattern.get("id", index)!r}: {reason}.')
    return errors


def check_solution(data, solution):
    nurses, dates, shifts = data['nurse_ids'], data['dates'], data['shift_types']
    assignment = solution.get('shift_assignment') if isinstance(solution, dict) else None
    if not _sequence(assignment) or len(assignment) != len(nurses):
        return ['shift_assignment must have one row per nurse.']
    errors = []
    coverage = [[0] * len(shifts) for _ in dates]
    unknown = [[0] * len(shifts) for _ in dates]
    for n, row in enumerate(assignment):
        if not _sequence(row) or len(row) != len(dates):
            errors.append(f'Nurse {nurses[n]!r} must have one assignment vector per date.')
            for counts in unknown:
                for s in range(len(shifts)):
                    counts[s] += 1
            continue
        for d, values in enumerate(row):
            if not _sequence(values) or len(values) != len(shifts):
                errors.append(f'Nurse {nurses[n]!r} on {dates[d]} must have one value per working shift type.')
                for s in range(len(shifts)):
                    unknown[d][s] += 1
                continue
            daily = 0
            for s, value in enumerate(values):
                if not isinstance(value, (bool, int, float)) or value not in (0, 1):
                    errors.append(f'Assignment for nurse {nurses[n]!r}, date {dates[d]}, shift {shifts[s]["id"]!r} must be binary.')
                    unknown[d][s] += 1
                else:
                    daily += int(value)
                    coverage[d][s] += int(value)
            if daily > 1:
                errors.append(f'Nurse {nurses[n]!r} has {daily} shifts on {dates[d]}; the daily limit is one.')
    for d, date in enumerate(dates):
        for s, shift in enumerate(shifts):
            required = data['shift_demand'][d][s]
            assigned = coverage[d][s]
            if assigned > required or assigned + unknown[d][s] < required:
                errors.append(f'Coverage on {date} for shift {shift["id"]!r} requires exactly {required} nurses; {assigned} valid assignments were found.')
    return errors


def _bound_cost(value, bounds, weights, name):
    low, high = bounds
    cost = 0
    if low is not None:
        cost += weights[name + '_lower'] * max(0, low - value)
    if high is not None:
        cost += weights[name + '_upper'] * max(0, value - high)
    return cost


def _runs(flags):
    for flag, entries in groupby(flags):
        yield flag, sum(1 for _ in entries)


def _weekends(calendar, sequence):
    offsets = {weekday: i for i, weekday in enumerate(sequence)}
    groups = {}
    for d, ordinal in enumerate(calendar):
        weekday = ordinal % 7 + 1
        if weekday in offsets:
            start = ordinal - offsets[weekday]
            groups.setdefault(start, []).append(d)
    return list(groups.values())


def _weekend_cost(data, c, duties, weekends, weights):
    width = len(data['weekend_weekdays'][c])
    worked = []
    cost = 0
    for days in weekends:
        shifts = [duties[d] for d in days]
        flags = [shift is not None for shift in shifts]
        worked.append(any(flags))
        if data['complete_weekends'][c]:
            for on, length in _runs(flags):
                if on:
                    cost += (width - length) * weights['complete']
        if data['identical_weekend_shifts'][c]:
            for shift in set(shifts):
                if shift is not None:
                    cost += (width - shifts.count(shift)) * weights['identical']
    limit = data['max_consecutive_working_weekends'][c]
    if limit is not None:
        for on, length in _runs(worked):
            if on:
                cost += max(0, length - limit) * weights['consecutive']
    limit = data['max_working_weekends_in_four_weeks'][c]
    if limit is not None:
        for end in range(4, len(worked) + 1):
            cost += max(0, sum(worked[end - 4:end]) - limit) * weights['four']
    return cost


def _matches(condition, weekday, duty):
    day, shift = condition
    if day is not None and day != weekday:
        return False
    if shift == 'any':
        return True
    if shift == 'free':
        return duty is None
    if shift == 'work':
        return duty is not None
    return shift == duty


def solution_objective(data, solution):
    violations = check_solution(data, solution)
    if violations:
        raise ValueError(' '.join(violations))
    calendar = [_calendar_day(date) for date in data['dates']]
    weekdays = [ordinal % 7 + 1 for ordinal in calendar]
    weekends = [_weekends(calendar, sequence) for sequence in data['weekend_weekdays']]
    shifts = data['shift_types']
    nights = {shift['id'] for shift in shifts if _night(shift)}
    patterns = {pattern['id']: pattern for pattern in data['unwanted_patterns']}
    contracts = {cid: c for c, cid in enumerate(data['contract_ids'])}
    roster = []
    cost = 0
    for n, row in enumerate(solution['shift_assignment']):
        duties = [next((shifts[s]['id'] for s, bit in enumerate(day) if bit), None) for day in row]
        roster.append(duties)
        c = contracts[data['nurse_contract'][n]]
        weights = data['contract_penalty_weights'][c]
        work = [duty is not None for duty in duties]
        cost += _bound_cost(sum(work), data['assignment_bounds'][c], weights, 'assignment')
        for on, length in _runs(work):
            field, rule = ('working_day_run_bounds', 'work') if on else ('free_day_run_bounds', 'free')
            cost += _bound_cost(length, data[field][c], weights, rule)
        cost += _weekend_cost(data, c, duties, weekends[c], weights)
        recovery = data['night_recovery_days'][c]
        if recovery:
            for d, duty in enumerate(duties):
                if duty in nights and any(other is not None and other not in nights for other in duties[d + 1:d + 1 + recovery]):
                    cost += weights['recovery']
        for pid in dict.fromkeys(data['contract_patterns'][c]):
            pattern = patterns[pid]
            conditions = pattern['conditions']
            for start in range(len(duties) - len(conditions) + 1):
                if all(_matches(condition, weekdays[start + i], duties[start + i]) for i, condition in enumerate(conditions)):
                    cost += pattern['weight']

    nurse_index = {nurse: i for i, nurse in enumerate(data['nurse_ids'])}
    date_index = {date: i for i, date in enumerate(data['dates'])}
    for field in ('day_requests', 'shift_requests'):
        for request in data[field]:
            duty = roster[nurse_index[request['nurse']]][date_index[request['date']]]
            assigned = duty is not None if field == 'day_requests' else duty == request['shift']
            if assigned != (request['preference'] == 'on'):
                cost += request['weight']
    return float(cost)


def _day_count(counts):
    ways = 1
    remaining = sum(counts)
    for quantity in counts:
        ways *= math.comb(remaining, quantity)
        remaining -= quantity
    return ways


def _unrank_day(counts, ways, rank):
    remaining = sum(counts)
    counts = list(counts)
    while remaining:
        for category, quantity in enumerate(counts):
            block = ways * quantity // remaining
            if rank < block:
                yield category
                counts[category] -= 1
                remaining -= 1
                ways = block
                break
            rank -= block


def random_solutions(data, seed, count):
    if count <= 0:
        return []
    rng = random.Random(seed)
    nurses = len(data['nurse_ids'])
    days = len(data['dates'])
    shift_count = len(data['shift_types'])
    daily_counts = []
    radices = []
    for d in range(days):
        demand = list(data['shift_demand'][d])
        free = nurses - sum(demand)
        if free < 0 or any(q < 0 for q in demand):
            return []
        counts = demand + [free]
        daily_counts.append(counts)
        radices.append(_day_count(counts))
    total = math.prod(radices)
    swaps = {}
    results = []
    for i in range(min(count, total)):
        # Draw a distinct roster rank using a sparse Fisher-Yates shuffle.
        last = total - i - 1
        pick = rng.randrange(last + 1)
        rank = swaps.get(pick, pick)
        tail = swaps.pop(last, last)
        if pick != last:
            swaps[pick] = tail
        assignment = [[[0] * shift_count for _ in range(days)] for _ in range(nurses)]
        for d, ways in enumerate(radices):
            rank, day_rank = divmod(rank, ways)
            for n, category in enumerate(_unrank_day(daily_counts[d], ways, day_rank)):
                if category < shift_count:
                    assignment[n][d][category] = 1
        results.append({'shift_assignment': assignment})
    return results
