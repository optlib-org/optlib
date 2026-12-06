import random
from collections import Counter


OBJECTIVE_SENSE = 'minimize'


def _integer(value):
    return isinstance(value, int) and not isinstance(value, bool)


def _vector(data, field):
    value = data.get(field)
    return value if isinstance(value, (list, tuple)) else ()


def _object_count(data, field, fallback, errors):
    value = data.get(field)
    if _integer(value) and value >= 0:
        return value
    errors.append(f'{field} must give the number of declared objects.')
    return fallback


def check_objects(data):
    errors = []
    seats = _vector(data, 'room_capacity')
    loads = _vector(data, 'lectures_per_course')
    targets = _vector(data, 'minimum_working_days')
    curricula = _vector(data, 'curriculum_courses')
    rooms = _object_count(data, 'num_rooms', len(seats), errors)
    courses = _object_count(data, 'num_courses', max(len(loads), len(targets)), errors)
    groups = _object_count(data, 'num_curricula', len(curricula), errors)

    for r in range(max(rooms, len(seats))):
        if r >= rooms:
            errors.append(f'Room {r} has a capacity entry outside the declared room range.')
        elif r >= len(seats) or not _integer(seats[r]) or seats[r] < 0:
            errors.append(f'Room {r} lacks a valid nonnegative seat count.')

    for c in range(max(courses, len(loads), len(targets))):
        if c >= courses:
            errors.append(f'Course {c} has data outside the declared course range.')
            continue
        if c >= len(loads) or not _integer(loads[c]) or loads[c] <= 0:
            errors.append(f'Course {c} lacks a positive integer weekly lecture count.')
        if c >= len(targets) or not _integer(targets[c]) or targets[c] < 0:
            errors.append(f'Course {c} lacks a nonnegative integer working-day target.')

    for u in range(max(groups, len(curricula))):
        if u >= groups:
            errors.append(f'Curriculum {u} has an entry outside the declared curriculum range.')
            continue
        if u >= len(curricula) or not isinstance(curricula[u], (list, tuple, set, frozenset)):
            errors.append(f'Curriculum {u} lacks its set of member courses.')
            continue
        members = curricula[u]
        if any(not _integer(c) or not 0 <= c < min(courses, len(loads)) for c in members):
            errors.append(f'Curriculum {u} references an unknown course.')
        elif len(set(members)) != len(members):
            errors.append(f'Curriculum {u} lists a member course more than once.')
    return errors


def _assignments(data, solution):
    errors = []
    rows = []
    entries = solution.get('lecture_assignment') if isinstance(solution, dict) else None
    if not isinstance(entries, (list, tuple)):
        return rows, ['lecture_assignment must be a sequence of sparse entries.']
    seen = set()
    for i, entry in enumerate(entries):
        if not isinstance(entry, (list, tuple)) or len(entry) != 5 or not all(_integer(x) for x in entry):
            errors.append(f'Assignment entry {i} must contain five integer indices.')
            continue
        c, lecture, day, slot, room = entry
        if not (0 <= c < data['num_courses'] and 0 <= lecture < data['lectures_per_course'][c]
                and 0 <= day < data['num_days'] and 0 <= slot < data['slots_per_day']
                and 0 <= room < data['num_rooms']):
            errors.append(f'Assignment entry {i} has an out-of-range index in {tuple(entry)}.')
            continue
        row = tuple(entry)
        if row in seen:
            errors.append(f'Assignment entry {i} repeats the binary coordinate {row}.')
            continue
        seen.add(row)
        rows.append(row)
    return rows, errors


def _memberships(data):
    memberships = [[] for _ in range(data['num_courses'])]
    for u in range(data['num_curricula']):
        for c in set(data['curriculum_courses'][u]):
            memberships[c].append(u)
    return memberships


def check_solution(data, solution):
    rows, errors = _assignments(data, solution)
    memberships = _memberships(data)
    blocked = {tuple(p) for p in data['unavailable_periods']}
    lectures = Counter()
    occupancy = Counter()
    unavailable = set()
    for c, lecture, day, slot, room in rows:
        lectures[c, lecture] += 1
        occupancy['Course', c, day, slot] += 1
        occupancy['Room', room, day, slot] += 1
        occupancy['Teacher', data['course_teacher'][c], day, slot] += 1
        for u in memberships[c]:
            occupancy['Curriculum', u, day, slot] += 1
        if (c, day, slot) in blocked:
            unavailable.add((c, day, slot))

    for c in range(data['num_courses']):
        for lecture in range(data['lectures_per_course'][c]):
            n = lectures[c, lecture]
            if n != 1:
                errors.append(f'Course {c} lecture {lecture} has {n} assignments and requires exactly one.')
    for (kind, index, day, slot), n in sorted(occupancy.items()):
        if n > 1:
            errors.append(f'{kind} {index} has {n} lectures on day {day} in slot {slot}.')
    for c, day, slot in sorted(unavailable):
        errors.append(f'Course {c} is scheduled in its unavailable period ({day}, {slot}).')
    return errors


def solution_objective(data, solution):
    rows, errors = _assignments(data, solution)
    if errors:
        raise ValueError(' '.join(errors))
    memberships = _memberships(data)
    days = [set() for _ in range(data['num_courses'])]
    rooms = [set() for _ in range(data['num_courses'])]
    curriculum_load = Counter()
    penalty = 0
    for c, lecture, day, slot, room in rows:
        penalty += max(0, data['course_students'][c] - data['room_capacity'][room])
        days[c].add(day)
        rooms[c].add(room)
        for u in memberships[c]:
            curriculum_load[u, day, slot] += 1
    for c in range(data['num_courses']):
        penalty += 5 * max(0, data['minimum_working_days'][c] - len(days[c]))
        penalty += max(0, len(rooms[c]) - 1)
    for (u, day, slot), n in curriculum_load.items():
        if (u, day, slot - 1) not in curriculum_load and (u, day, slot + 1) not in curriculum_load:
            penalty += 2 * n
    return float(penalty)


def _conflicts(data):
    count = data['num_courses']
    teachers = [[] for _ in range(data['num_teachers'])]
    for c in range(count):
        teachers[data['course_teacher'][c]].append(c)
    neighbors = [set() for _ in range(count)]
    for group in teachers + [data['curriculum_courses'][u] for u in range(data['num_curricula'])]:
        for c in group:
            neighbors[c].update(group)
    for c in range(count):
        neighbors[c].discard(c)
    return neighbors


def _find_periods(loads, initial, conflicts, periods, rooms, rng, budget):
    # A bit represents one chronological period. Branch on whether course c uses it.
    count = len(loads)
    stack = [(initial, [0] * count, [0] * periods)]
    for _ in range(budget):
        if not stack:
            break
        available, chosen, occupancy = stack.pop()
        best = None
        course = None
        for c in range(count):
            needed = loads[c] - chosen[c].bit_count()
            if needed == 0:
                continue
            slack = available[c].bit_count() - needed
            if slack < 0:
                break
            priority = (slack, -len(conflicts[c]), rng.random())
            if best is None or priority < best:
                best, course = priority, c
        else:
            if course is None:
                return chosen, False
            c = course
            options = available[c]
            offset = rng.randrange(options.bit_count())
            for _ in range(offset):
                options &= options - 1
            bit = options & -options
            period = bit.bit_length() - 1
            remaining = available.copy()
            remaining[c] &= ~bit
            if best[0] > 0:
                stack.append((remaining, chosen, occupancy))
            included = remaining.copy()
            next_chosen = chosen.copy()
            next_chosen[c] |= bit
            next_occupancy = occupancy.copy()
            next_occupancy[period] += 1
            affected = range(count) if next_occupancy[period] == rooms else conflicts[c]
            for other in affected:
                included[other] &= ~bit
            stack.append((included, next_chosen, next_occupancy))
    return None, not stack


def _assign_rooms_and_labels(data, chosen, rng):
    slots = data['slots_per_day']
    events = [[] for _ in range(data['num_days'] * slots)]
    for c, mask in enumerate(chosen):
        periods = []
        while mask:
            bit = mask & -mask
            periods.append(bit.bit_length() - 1)
            mask ^= bit
        rng.shuffle(periods)
        for lecture, p in enumerate(periods):
            events[p].append((c, lecture))
    rows = []
    for p, lectures in enumerate(events):
        day, slot = divmod(p, slots)
        rooms = rng.sample(range(data['num_rooms']), len(lectures))
        for (c, lecture), room in zip(lectures, rooms):
            rows.append([c, lecture, day, slot, room])
    rows.sort()
    return {'lecture_assignment': rows}


def random_solutions(data, seed, count):
    if count <= 0:
        return []
    rng = random.Random(seed)
    courses = data['num_courses']
    rooms = data['num_rooms']
    slots = data['slots_per_day']
    periods = data['num_days'] * slots
    loads = [data['lectures_per_course'][c] for c in range(courses)]
    total = sum(loads)
    if total > rooms * periods:
        return []
    if total == 0:
        candidate = {'lecture_assignment': []}
        return [candidate] if not check_solution(data, candidate) else []
    initial = [(1 << periods) - 1] * courses
    for c, day, slot in data['unavailable_periods']:
        initial[c] &= ~(1 << (day * slots + slot))
    conflicts = _conflicts(data)
    solutions = []
    seen = set()
    last = None
    budget = max(512, 8 * total)
    for attempt in range(max(16, 8 * count)):
        if last is None or attempt % 3 != 2:
            layout, exhausted = _find_periods(loads, initial, conflicts, periods, rooms, rng, budget)
            if layout is not None:
                last = layout
            elif exhausted:
                break
        if last is None:
            continue
        candidate = _assign_rooms_and_labels(data, last, rng)
        key = tuple(map(tuple, candidate['lecture_assignment']))
        if key not in seen and not check_solution(data, candidate):
            seen.add(key)
            solutions.append(candidate)
            if len(solutions) == count:
                break
    return solutions
