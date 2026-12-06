import random
from collections import Counter, defaultdict
from itertools import combinations


OBJECTIVE_SENSE = 'minimize'


def _sequence(value):
    return isinstance(value, (list, tuple))


def _integer(value):
    return isinstance(value, int) and not isinstance(value, bool)


def _identifier(value):
    return isinstance(value, str) or _integer(value)


def check_objects(data):
    errors = []

    def entities(field):
        values = data.get(field)
        if not _sequence(values):
            errors.append(f'The {field} list is missing or malformed.')
            return []
        return values

    def attribute(field, index):
        values = data.get(field)
        if _sequence(values) and index < len(values):
            return values[index]
        return None

    rooms = entities('rooms')
    courses = entities('courses')
    professors = entities('professors')
    sections = entities('sections')
    days = entities('days')
    groups = entities('subgroups')
    room_types = data.get('room_types')
    for i, room in enumerate(rooms):
        kind = attribute('room_type', i)
        capacity = attribute('room_capacity', i)
        if not (_sequence(room_types) and _identifier(kind) and kind in room_types and _integer(capacity) and capacity >= 0):
            errors.append(f'Room {room!r} needs a declared room type and a nonnegative integer seat capacity.')

    valid_duration = set()
    for i, course in enumerate(courses):
        hours = attribute('course_periods', i)
        if _identifier(course) and _integer(hours) and 1 <= hours <= 5:
            valid_duration.add(course)
        else:
            errors.append(f'Course {course!r} needs an integer weekly period count from 1 to 5.')

    for i, section in enumerate(sections):
        course = attribute('section_course', i)
        professor = attribute('section_professor', i)
        if not (_identifier(course) and course in courses and _identifier(professor) and professor in professors):
            errors.append(f'Section {section!r} needs one declared course and one declared main professor.')
        if not _identifier(course) or course not in valid_duration:
            errors.append(f'Section {section!r} cannot inherit a valid weekly period count from its course.')
        capacity = attribute('section_capacity', i)
        if not _integer(capacity) or capacity < 0:
            errors.append(f'Section {section!r} needs a nonnegative integer enrollment capacity.')

    for i, professor in enumerate(professors):
        matrix = attribute('professor_availability', i)
        if not (_sequence(matrix) and len(matrix) == 5 and all(_sequence(row) and len(row) == 7 and all(_integer(code) and code in (-2, -1, 0, 1) for code in row) for row in matrix)):
            errors.append(f'Professor {professor!r} needs a five-by-seven availability matrix with codes 1, 0, -1 or -2.')

    periods = data.get('periods')
    valid_periods = (_sequence(periods) and all(_integer(t) for t in periods) and list(periods) == list(range(1, 8)))
    for day in days:
        if not valid_periods:
            errors.append(f'Teaching day {day!r} lacks the ordered seven-period calendar with lunch after period 4.')

    students = data.get('students')
    occurrences = Counter(u for u in students if _identifier(u)) if _sequence(students) else Counter()
    offset = 0
    for i, group in enumerate(groups):
        size = attribute('subgroup_size', i)
        requests = attribute('subgroup_required_courses', i)
        good_requests = (_sequence(requests) and all(_identifier(c) and c in courses for c in requests) and len(set(requests)) == len(requests))
        good_size = _integer(size) and size > 0
        members = students[offset:offset + size] if offset is not None and _sequence(students) and good_size else ()
        good_members = good_size and len(members) == size and all(_identifier(u) and occurrences[u] == 1 for u in members)
        if not (good_requests and good_members):
            errors.append(f'Subgroup {group!r} needs an identifiable membership block and one common set of declared course requests.')
        if offset is not None and good_size:
            offset += size
        else:
            offset = None
    if _sequence(students) and offset is not None and offset < len(students):
        errors.append(f'{len(students) - offset} trailing students have no subgroup membership block or common course requests.')
    return errors


def _facts(data):
    duration = dict(zip(data['courses'], data['course_periods']))
    physical = list(zip(data['rooms'], data['room_type'], data['room_capacity']))
    sections = {}
    for i, s in enumerate(data['sections']):
        course = data['section_course'][i]
        cap = data['section_capacity'][i]
        kind = data['section_room_type'][i]
        requested = set(data['eligible_rooms'][i])
        sections[s] = {
            'course': course,
            'hours': duration[course],
            'main': data['section_professor'][i],
            'alternates': data['section_co_professors'][i],
            'rooms': [r for r, room_type, seats in physical if r in requested and room_type == kind and seats >= cap],
            'capacity': cap,
            'lab': data['section_is_lab'][i],
            'tie': data['section_lab_tie'][i],
            'mandates': {tuple(slot) for slot in data['section_mandated_slots'][i]},
        }
    groups = {g: (data['subgroup_size'][i], set(data['subgroup_required_courses'][i])) for i, g in enumerate(data['subgroups'])}
    return sections, groups


def _rows(solution, field, domains, errors):
    rows = solution.get(field) if isinstance(solution, dict) else None
    if not _sequence(rows):
        errors.append(f'{field} must be a list of selected entries.')
        return []
    selected = []
    seen = set()
    for i, row in enumerate(rows):
        if not _sequence(row) or len(row) != len(domains):
            errors.append(f'{field}[{i}] has the wrong record shape.')
            continue
        if any(not _identifier(v) or v not in domain for v, domain in zip(row, domains)):
            errors.append(f'{field}[{i}] contains an unknown or invalid identifier in {row!r}.')
            continue
        key = tuple(row)
        if key in seen:
            errors.append(f'{field} repeats binary selection {key!r}.')
        else:
            seen.add(key)
            selected.append(key)
    return selected


def _meeting_rows(data, solution, sections, errors):
    domains = (sections, set(data['days']), set(data['periods']), set(data['rooms']))
    return _rows(solution, 'section_meeting', domains, errors)


def _lectures(sections):
    result = defaultdict(list)
    for s, info in sections.items():
        if info['tie'] and not info['lab']:
            result[info['tie']].append(s)
    return result


def _adjacent(left, right):
    return any((t != 4 and t + 1 in right) or (t != 5 and t - 1 in right) for t in left)


def check_solution(data, solution):
    errors = []
    sections, groups = _facts(data)
    meetings = _meeting_rows(data, solution, sections, errors)
    enrollments = _rows(solution, 'subgroup_enrollment', (groups, sections), errors)
    times = {s: defaultdict(set) for s in sections}
    used_rooms = defaultdict(set)
    room_at = defaultdict(set)
    main_at = defaultdict(set)
    for s, d, t, r in meetings:
        info = sections[s]
        if r not in info['rooms']:
            errors.append(f'Section {s!r} uses an unsuitable or unrequested room {r!r} on {d} in period {t}.')
        if t in times[s][d]:
            errors.append(f'Section {s!r} uses multiple rooms on {d} in period {t}.')
        times[s][d].add(t)
        used_rooms[s].add(r)
        room_at[r, d, t].add(s)
        main_at[info['main'], d, t].add(s)
    for (r, d, t), occupants in room_at.items():
        if len(occupants) > 1:
            errors.append(f'Room {r!r} has conflicting sections on {d} in period {t}.')
    for (p, d, t), duties in main_at.items():
        if len(duties) > 1:
            errors.append(f'Main professor {p!r} has conflicting sections on {d} in period {t}.')
    for s, info in sections.items():
        calendar = times[s]
        hours = sum(map(len, calendar.values()))
        if hours != info['hours']:
            errors.append(f'Section {s!r} occupies {hours} distinct weekly periods and requires {info["hours"]}.')
        for d, t in info['mandates']:
            if t not in calendar.get(d, ()):
                errors.append(f'Section {s!r} misses its mandate on {d} in period {t}.')
        if info['lab']:
            if len(calendar) > 1:
                errors.append(f'Lab {s!r} meets on multiple days.')
            if len(used_rooms[s]) > 1:
                errors.append(f'Lab {s!r} meets in multiple rooms.')
            for d, occupied in calendar.items():
                if max(occupied) - min(occupied) + 1 != len(occupied):
                    errors.append(f'Lab {s!r} has intervening periods on {d}.')
                if min(occupied) <= 4 < max(occupied):
                    errors.append(f'Lab {s!r} crosses lunch on {d}.')

    attendance = defaultdict(list)
    loads = Counter()
    for g, s in enrollments:
        attendance[g].append(s)
        loads[s] += groups[g][0]
        if sections[s]['course'] not in groups[g][1]:
            errors.append(f'Subgroup {g!r} enrolls in section {s!r} of an unrequested course.')
    for s, info in sections.items():
        if loads[s] > info['capacity']:
            errors.append(f'Section {s!r} enrolls {loads[s]} students and has capacity {info["capacity"]}.')
    lectures = _lectures(sections)
    for g, (_, required) in groups.items():
        chosen = attendance[g]
        counts = Counter(sections[s]['course'] for s in chosen)
        for c in required:
            if counts[c] != 1:
                errors.append(f'Subgroup {g!r} has {counts[c]} sections of required course {c!r}.')
        occupied = Counter()
        tied = defaultdict(list)
        for s in chosen:
            occupied.update((d, t) for d, daily in times[s].items() for t in daily)
            tie = sections[s]['tie']
            if tie:
                tied[tie].append(s)
                if sections[s]['lab']:
                    if not lectures[tie]:
                        errors.append(f'Subgroup {g!r} takes lab {s!r} with no associated lecture for tie {tie!r}.')
                    for lecture in lectures[tie]:
                        if lecture not in chosen:
                            errors.append(f'Subgroup {g!r} takes lab {s!r} without tied lecture {lecture!r}.')
        for (d, t), count in occupied.items():
            if count > 1:
                errors.append(f'Subgroup {g!r} has conflicting sections on {d} in period {t}.')
        for tied_sections in tied.values():
            for a, b in combinations(tied_sections, 2):
                for d in data['days']:
                    left = times[a].get(d, set())
                    right = times[b].get(d, set())
                    if len(left) + len(right) > 4:
                        errors.append(f'Subgroup {g!r} has over four periods of tied sections {a!r} and {b!r} on {d}.')
                    if _adjacent(left, right):
                        errors.append(f'Subgroup {g!r} lacks a break between tied sections {a!r} and {b!r} on {d}.')
    return errors


def solution_objective(data, solution):
    sections, _ = _facts(data)
    errors = []
    meetings = _meeting_rows(data, solution, sections, errors)
    if errors:
        raise ValueError(' '.join(errors))
    main = defaultdict(set)
    involved = defaultdict(set)
    section_days = Counter()
    for s, d, t, r in meetings:
        info = sections[s]
        main[info['main']].add((d, t))
        for p in [info['main'], *info['alternates']]:
            involved[p].add((d, t))
        section_days[s, d] += 1
    days = data['days']
    day_index = {d: i for i, d in enumerate(days)}
    period_index = {t: i for i, t in enumerate(data['periods'])}
    cost = 0.0
    for i, p in enumerate(data['professors']):
        matrix = data['professor_availability'][i]
        for d, t in involved[p]:
            level = matrix[day_index[d]][period_index[t]]
            if level <= 0:
                cost += data['availability_base_weight'] * 10 ** (-level)
        duties = main[p]
        working_days = {d for d, t in duties}
        cost += data['first_last_weight'] * sum((d, 1) in duties and (d, 7) in duties for d in days)
        if len(duties) >= 9 and days[1] not in working_days:
            cost += data['tuesday_weight']
        if len(working_days) == 5:
            cost += data['day_off_weight']
    for s, info in sections.items():
        h = info['hours']
        if info['lab'] or h not in (2, 3):
            continue
        weight = data['two_period_spacing_weight' if h == 2 else 'three_period_spacing_weight']
        for start in range(len(days) - h + 1):
            if sum(section_days[s, d] for d in days[start:start + h]) > h - 1:
                cost += weight
    return float(cost)


def _enroll(data, sections, groups, rng):
    by_course = defaultdict(list)
    lectures = _lectures(sections)
    for s, info in sections.items():
        by_course[info['course']].append(s)
    remaining = {s: info['capacity'] for s, info in sections.items()}
    choices = {g: {} for g in groups}
    tasks = [(g, c) for g in groups for c in data['courses'] if c in groups[g][1]]
    tied_lab_courses = {v['course'] for v in sections.values() if v['lab'] and v['tie']}
    rng.shuffle(tasks)
    tasks.sort(key=lambda pair: (-groups[pair[0]][0], pair[1] not in tied_lab_courses, len(by_course[pair[1]])))
    for g, c in tasks:
        chosen = choices[g]
        if c in chosen:
            continue
        size, required = groups[g]
        options = by_course[c][:]
        rng.shuffle(options)
        for s in options:
            info = sections[s]
            bundle = [s]
            if info['lab'] and info['tie']:
                if not lectures[info['tie']]:
                    continue
                bundle.extend(lectures[info['tie']])
            additions = {sections[k]['course']: k for k in bundle}
            if len(additions) != len(bundle):
                continue
            if any(course not in required or chosen.get(course, k) != k for course, k in additions.items()):
                continue
            new = [k for course, k in additions.items() if course not in chosen]
            if any(remaining[k] < size for k in new):
                continue
            fixed = [slot for k in [*chosen.values(), *new] for slot in sections[k]['mandates']]
            if len(fixed) != len(set(fixed)):
                continue
            for k in new:
                remaining[k] -= size
                chosen[sections[k]['course']] = k
            break
        else:
            return None
    return [(g, s) for g in groups for s in choices[g].values()]


def _schedule(data, sections, enrollment, rng):
    attendees = defaultdict(list)
    same_tie = defaultdict(list)
    for g, s in enrollment:
        attendees[s].append(g)
        if sections[s]['tie']:
            same_tie[g, sections[s]['tie']].append(s)
    peers = defaultdict(set)
    for related in same_tie.values():
        for a, b in combinations(related, 2):
            peers[a].add(b)
            peers[b].add(a)

    days, periods = data['days'], data['periods']
    tasks = []
    for s, info in sections.items():
        mandates = info['mandates']
        if len(mandates) > info['hours'] or not info['rooms']:
            return None
        if any(d not in days or t not in periods for d, t in mandates):
            return None
        if info['lab']:
            tasks.append((1 if mandates else 2, s, None))
        else:
            tasks.extend((0, s, slot) for slot in sorted(mandates, key=lambda slot: (days.index(slot[0]), slot[1])))
            tasks.extend((3, s, None) for _ in range(info['hours'] - len(mandates)))
    rng.shuffle(tasks)
    tasks.sort(key=lambda item: (item[0], len(sections[item[1]]['rooms']), -len(attendees[item[1]])))

    def options(s, fixed):
        info = sections[s]
        length = info['hours'] if info['lab'] else 1
        starts = [fixed] if fixed is not None else [(d, t) for d in days for t in periods]
        result = []
        for d, t in starts:
            end = t + length - 1
            if end > 7 or t <= 4 < end:
                continue
            if info['lab'] and any(md != d or not t <= mt <= end for md, mt in info['mandates']):
                continue
            result.extend((d, t, end, r) for r in info['rooms'])
        rng.shuffle(result)
        return result

    occupied = set()
    daily = defaultdict(set)
    resources = {s: [('professor', info['main'])] + [('subgroup', g) for g in attendees[s]] for s, info in sections.items()}

    def placement(s, candidate):
        d, start, end, r = candidate
        block = set(range(start, end + 1))
        keys = {(kind, key, d, t) for kind, key in [('room', r), *resources[s]] for t in block}
        if not occupied.isdisjoint(keys):
            return None
        proposed = daily[s, d] | block
        for other in peers[s]:
            neighbor = daily[other, d]
            if len(proposed) + len(neighbor) > 4 or _adjacent(proposed, neighbor):
                return None
        return keys, block

    # Each frame keeps its remaining placements. Undo exactly one accepted block on retreat.
    frames = []
    accepted = []
    retreats = 0
    while len(accepted) < len(tasks):
        depth = len(accepted)
        _, s, fixed = tasks[depth]
        if depth == len(frames):
            frames.append(options(s, fixed))
        while frames[depth]:
            candidate = frames[depth].pop()
            change = placement(s, candidate)
            if change is not None:
                keys, block = change
                occupied.update(keys)
                daily[s, candidate[0]].update(block)
                accepted.append((s, candidate, keys, block))
                break
        else:
            frames.pop()
            if not accepted or retreats >= max(100, 4 * len(tasks)):
                return None
            retreats += 1
            previous, candidate, keys, block = accepted.pop()
            occupied.difference_update(keys)
            daily[previous, candidate[0]].difference_update(block)
    return [[s, d, t, r] for s, (d, start, end, r), _, _ in accepted for t in range(start, end + 1)]


def random_solutions(data, seed, count):
    if count <= 0:
        return []
    sections, groups = _facts(data)
    rng = random.Random(seed)
    results = []
    seen = set()
    misses = 0
    while len(results) < count and misses < 40:
        misses += 1
        enrollment = _enroll(data, sections, groups, rng)
        if enrollment is None:
            continue
        meetings = _schedule(data, sections, enrollment, rng)
        if meetings is None:
            continue
        signature = (frozenset(map(tuple, meetings)), frozenset(enrollment))
        if signature in seen:
            continue
        candidate = {'section_meeting': meetings, 'subgroup_enrollment': [list(row) for row in enrollment]}
        if not check_solution(data, candidate):
            results.append(candidate)
            seen.add(signature)
            misses = 0
    return results
