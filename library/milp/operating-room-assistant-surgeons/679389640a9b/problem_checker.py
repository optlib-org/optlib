import math
import random
from collections import defaultdict

OBJECTIVE_SENSE = 'maximize'
_FIELDS = ('scheduled', 'assigned_day', 'assigned_room', 'assigned_assistant', 'start_minutes')


def _number(value):
    if isinstance(value, (str, bytes, list, tuple, dict)):
        return None
    try:
        x = float(value)
    except (TypeError, ValueError, OverflowError):
        return None
    return x if math.isfinite(x) else None


def _exceeds(x, bound):
    return x - bound > 1e-6 + 1e-6 * max(abs(x), abs(bound))


def _integer(value, lower, upper):
    x = _number(value)
    if x is None:
        return None
    k = round(x)
    if lower <= k <= upper and not _exceeds(max(x, k), min(x, k)):
        return k
    return None


def _vector(value):
    return isinstance(value, (list, tuple))


def _item(values, index):
    if _vector(values) and 0 <= index < len(values):
        return values[index]
    return None


def check_objects(data):
    errors = []
    levels = data.get('surgeon_levels')
    leads = data.get('responsible_surgeons')
    k_count = data['num_surgeons']
    n = data['num_surgeries']
    for k in range(max(k_count, len(levels) if _vector(levels) else 0)):
        if k >= k_count:
            errors.append(f'Surgeon {k + 1} is outside the declared real-surgeon population.')
        if _item(levels, k) not in (1, 2, 3):
            errors.append(f'Surgeon {k + 1} needs one experience level of 1, 2, or 3.')
    for i in range(max(n, len(leads) if _vector(leads) else 0)):
        label = f'Surgery {i + 1}'
        if i >= n:
            errors.append(f'{label} is outside the declared waiting list.')
        lead = _number(_item(leads, i))
        if lead is None or not lead.is_integer() or not 1 <= lead <= k_count or _item(levels, int(lead) - 1) != 3:
            errors.append(f'{label} needs one preassigned real faculty surgeon.')
        flags = _item(data.get('level_eligibility'), i)
        if not _vector(flags) or len(flags) != 4 or any(x not in (0, 1) for x in flags) or 1 not in flags:
            errors.append(f'{label} needs four level indicators admitting at least one assistant choice.')
        row = _item(data.get('duration_minutes'), i)
        times = [_number(_item(row, level)) for level in range(4)]
        if any(t is None or t <= 0 for t in times):
            errors.append(f'{label} needs positive finite durations for the solo, junior, senior, and faculty modes to check their duration relationship.')
        elif not times[1] > times[0] > times[3]:
            errors.append(f'{label} needs a junior duration above solo and a faculty duration below solo.')
    return errors


def _team(lead, assistant):
    if assistant in (0, lead):
        return (lead,)
    return (lead, assistant)


def _level(data, assistant):
    return data['surgeon_levels'][assistant - 1] if assistant else 0


def _overlaps(calendars, resource):
    errors = []
    for (identifier, day), intervals in calendars.items():
        active = []
        for start, end, case in sorted(intervals):
            active = [(finish, other) for finish, other in active if _exceeds(finish, start)]
            for finish, other in active:
                errors.append(f'{resource} {identifier} has overlapping surgeries {other} and {case} on day {day}.')
            active.append((end, case))
    return errors


def check_solution(data, solution):
    n = data['num_surgeries']
    days = data['num_days']
    rooms = data['num_rooms']
    surgeons = data['num_surgeons']
    if not isinstance(solution, dict):
        return ['The solution must contain the five surgery-indexed fields.']
    errors = []
    for field in _FIELDS:
        values = solution.get(field)
        if not _vector(values) or len(values) != n:
            errors.append(f'{field} must have exactly {n} entries, one per surgery.')
    room_calendar = defaultdict(list)
    surgeon_calendar = defaultdict(list)
    workload = defaultdict(list)
    for i in range(n):
        case = i + 1
        flag, h, j, a, start = [_item(solution.get(field), i) for field in _FIELDS]
        flag = _integer(flag, 0, 1)
        if flag is None:
            errors.append(f'Surgery {case} needs a binary scheduled indicator.')
            continue
        if flag == 0:
            if any(v is not None for v in (h, j, a, start)):
                errors.append(f'Deferred surgery {case} must have null assignments and start time.')
            continue
        h = _integer(h, 1, days)
        j = _integer(j, 1, rooms)
        a = _integer(a, 0, surgeons)
        start = _number(start)
        lead = data['responsible_surgeons'][i]
        if h is None:
            errors.append(f'Surgery {case} needs one day in the planning horizon.')
        if j is None:
            errors.append(f'Surgery {case} needs one existing room.')
        elif _exceeds(1, data['room_eligibility'][i][j - 1]):
            errors.append(f'Room {j} is ineligible for surgery {case}.')
        if start is None or _exceeds(0, start):
            errors.append(f'Surgery {case} needs a finite start time at or after opening.')
        if a is None:
            errors.append(f'Surgery {case} needs one real assistant identifier or the solo identifier 0.')
            continue
        if a == lead:
            errors.append(f'Surgery {case} assigns its responsible surgeon as its assistant.')
        level = _level(data, a)
        if _exceeds(1, data['level_eligibility'][i][level]):
            errors.append(f'Surgery {case} does not admit assistant level {level}.')
        if h is None:
            continue
        duration = data['duration_minutes'][i][level]
        team = _team(lead, a)
        for k in team:
            workload[k, h].append(duration)
        if start is None:
            continue
        end = start + duration
        interval = (start, end, case)
        for k in team:
            surgeon_calendar[k, h].append(interval)
        if j is not None:
            room_calendar[j, h].append(interval)
            if _exceeds(end, data['room_capacity_minutes'][j - 1][h - 1]):
                errors.append(f'Surgery {case} finishes after room {j} closes on day {h}.')
    errors.extend(_overlaps(room_calendar, 'Room'))
    errors.extend(_overlaps(surgeon_calendar, 'Surgeon'))
    for (k, h), durations in workload.items():
        if _exceeds(math.fsum(durations), data['surgeon_availability_minutes'][k - 1][h - 1]):
            errors.append(f'Surgeon {k} exceeds the operating-minute budget on day {h}.')
    return errors


def solution_objective(data, solution):
    n = data['num_surgeries']
    days = data['num_days']
    performed = 0
    tardiness = 0
    calendars = defaultdict(list)
    for i in range(n):
        due = data['due_days'][i]
        if round(solution['scheduled'][i]) == 0:
            tardiness += max(0, days + 1 - due)
            continue
        h = round(solution['assigned_day'][i])
        a = round(solution['assigned_assistant'][i])
        start = solution['start_minutes'][i]
        end = start + data['duration_minutes'][i][_level(data, a)]
        performed += 1
        tardiness += max(0, h - due)
        for k in _team(data['responsible_surgeons'][i], a):
            calendars[k, h].append((start, end))
    gaps = []
    for intervals in calendars.values():
        ordered = sorted(intervals)
        gaps.extend(max(0.0, following[0] - previous[1]) for previous, following in zip(ordered, ordered[1:]))
    availability = math.fsum(data['surgeon_availability_minutes'][k][h] for k in range(data['num_surgeons']) for h in range(days))
    wp, wt, ws = data['objective_weights']
    throughput = performed / n if n else 0.0
    delay = tardiness / (days * n) if days and n else 0.0
    idle = math.fsum(gaps) / availability if availability else 0.0
    return float(wp * throughput - wt * delay - ws * idle)


def _empty(n):
    result = {field: [None] * n for field in _FIELDS}
    result['scheduled'] = [0] * n
    return result


def _placement(data, rng, i, room_end, surgeon_end, used, shift):
    lead = data['responsible_surgeons'][i]
    days = list(range(data['num_days']))
    rooms = [j for j in range(data['num_rooms']) if data['room_eligibility'][i][j] >= 1]
    assistants = [a for a in range(data['num_surgeons'] + 1) if a != lead and data['level_eligibility'][i][_level(data, a)] >= 1]
    rng.shuffle(days)
    rng.shuffle(rooms)
    rng.shuffle(assistants)
    for h in days:
        for a in assistants:
            team = _team(lead, a)
            duration = data['duration_minutes'][i][_level(data, a)]
            if any(_exceeds(used[k, h] + duration, data['surgeon_availability_minutes'][k - 1][h]) for k in team):
                continue
            ready = max(surgeon_end[k, h] for k in team)
            for j in rooms:
                earliest = max(ready, room_end[j, h])
                closing = data['room_capacity_minutes'][j][h]
                if _exceeds(earliest + duration, closing):
                    continue
                slack = max(0.0, closing - duration - earliest)
                start = earliest + (rng.random() * slack if shift else 0.0)
                return h, j, a, start, duration
    return None


def random_solutions(data, seed, count):
    if count <= 0:
        return []
    rng = random.Random(seed)
    n = data['num_surgeries']
    results = []
    seen = set()
    for attempt in range(12 * count + 8):
        schedule = _empty(n)
        if attempt != 1:
            order = list(range(n))
            rng.shuffle(order)
            if attempt > 1 and n:
                order = order[:rng.randint(1, n)]
            room_end = defaultdict(float)
            surgeon_end = defaultdict(float)
            used = defaultdict(float)
            for i in order:
                placement = _placement(data, rng, i, room_end, surgeon_end, used, attempt % 3 != 0)
                if placement is None:
                    continue
                h, j, a, start, duration = placement
                end = start + duration
                room_end[j, h] = end
                for k in _team(data['responsible_surgeons'][i], a):
                    surgeon_end[k, h] = end
                    used[k, h] += duration
                for field, value in zip(_FIELDS, (1, h + 1, j + 1, a, start)):
                    schedule[field][i] = value
        key = tuple(tuple(schedule[field]) for field in _FIELDS)
        if key not in seen and not check_solution(data, schedule):
            results.append(schedule)
            seen.add(key)
        if len(results) == count or (attempt == 0 and not any(schedule['scheduled'])):
            break
    return results
