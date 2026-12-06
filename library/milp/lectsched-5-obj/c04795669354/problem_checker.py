import random
from collections import Counter, defaultdict
from itertools import combinations


OBJECTIVE_SENSE = 'minimize'


def _sequence(value):
    return isinstance(value, (list, tuple))


def _integer(value):
    return isinstance(value, int) and not isinstance(value, bool)


def check_objects(data):
    courses = data.get('course_lectures')
    if not _sequence(courses):
        return ['The course catalog is missing or has no list of weekly lecture sets.']
    lectures = data.get('lectures')
    if not _sequence(lectures):
        return [f'Course {c} has no lecture catalog against which to verify its required lectures.' for c in range(len(courses))]

    catalog = Counter(lecture for lecture in lectures if _integer(lecture))
    owners = defaultdict(set)
    for course, meetings in enumerate(courses):
        if _sequence(meetings):
            for lecture in meetings:
                if _integer(lecture):
                    owners[lecture].add(course)

    issues = []
    for course, meetings in enumerate(courses):
        if not _sequence(meetings):
            issues.append(f'Course {course} has no list specifying its required weekly lectures.')
            continue
        reasons = []
        seen = set()
        for lecture in meetings:
            if not _integer(lecture):
                reasons.append(f'{lecture!r} is an invalid lecture identifier')
                continue
            if lecture in seen:
                reasons.append(f'lecture {lecture} is repeated')
                continue
            seen.add(lecture)
            if catalog[lecture] == 0:
                reasons.append(f'lecture {lecture} is absent from the lecture catalog')
            elif catalog[lecture] > 1:
                reasons.append(f'lecture {lecture} has multiple catalog positions')
            if len(owners[lecture]) > 1:
                reasons.append(f'lecture {lecture} belongs to multiple courses')
        if reasons:
            issues.append(f'Course {course} has an invalid required lecture set because ' + ', '.join(reasons) + '.')

    for lecture in catalog:
        if lecture not in owners:
            issues.append(f'Catalog lecture {lecture} is missing from every course.')
    if len(lectures) != sum(catalog.values()):
        issues.append('The lecture catalog contains an invalid lecture identifier.')
    return issues


def _assignment_vector(solution, field, size, limit):
    raw = solution.get(field) if isinstance(solution, dict) else None
    values = [None] * size
    if not _sequence(raw):
        return values, False
    complete = len(raw) == size
    for index, value in enumerate(raw[:size]):
        if _integer(value) and 0 <= value < limit:
            values[index] = value
        else:
            complete = False
    return values, complete


def check_solution(data, solution):
    issues = check_objects(data)
    if issues:
        return issues
    lectures = data['lectures']
    periods, periods_ok = _assignment_vector(solution, 'lecture_period', len(lectures), data['period_count'])
    rooms, rooms_ok = _assignment_vector(solution, 'lecture_room', len(lectures), data['room_count'])
    invalid = []
    if not periods_ok:
        invalid.append('lecture_period')
    if not rooms_ok:
        invalid.append('lecture_room')
    if invalid:
        issues.append('Each lecture needs exactly one room-period pair. Each of ' + ' and '.join(invalid) + ' must contain one in-range integer per catalog position.')

    period_of = dict(zip(lectures, periods))
    course_conflict = None
    for course, meetings in enumerate(data['course_lectures']):
        first = {}
        for lecture in meetings:
            period = period_of[lecture]
            if period is None:
                continue
            if period in first:
                course_conflict = f'Course {course} has lectures {first[period]} and {lecture} in period {period}.'
                break
            first[period] = lecture
        if course_conflict is not None:
            issues.append(course_conflict)
            break

    occupied = {}
    for lecture, period, room in zip(lectures, periods, rooms):
        if period is None or room is None:
            continue
        slot = (period, room)
        if slot in occupied:
            issues.append(f'Lectures {occupied[slot]} and {lecture} both use room {room} in period {period}.')
            break
        occupied[slot] = lecture
    return issues


def solution_objective(data, solution):
    lectures = data['lectures']
    periods, complete = _assignment_vector(solution, 'lecture_period', len(lectures), data['period_count'])
    if not complete:
        raise ValueError('Scoring requires one valid period for every lecture.')
    period_of = dict(zip(lectures, periods))
    course_periods = [{period_of[lecture] for lecture in meetings} for meetings in data['course_lectures']]
    shared_pairs = set()
    for enrollment in data['student_courses']:
        if any(not _integer(c) or not 0 <= c < len(course_periods) for c in enrollment):
            raise ValueError('A student enrollment refers to an invalid course identifier.')
        shared_pairs.update(combinations(sorted(set(enrollment)), 2))
    return float(sum(len(course_periods[a] & course_periods[b]) for a, b in shared_pairs))


def _draw_timetable(groups, size, period_count, room_count, rng, balanced):
    order = list(range(len(groups)))
    rng.shuffle(order)
    by_period = [[] for _ in range(period_count)]
    periods = [0] * size
    for course in order:
        available = [p for p in range(period_count) if len(by_period[p]) < room_count]
        meetings = groups[course]
        if len(available) < len(meetings):
            return None
        if balanced:
            rng.shuffle(available)
            available.sort(key=lambda p: len(by_period[p]))
            chosen = available[:len(meetings)]
            rng.shuffle(chosen)
        else:
            chosen = rng.sample(available, len(meetings))
        for index, period in zip(meetings, chosen):
            periods[index] = period
            by_period[period].append(index)

    rooms = [0] * size
    for meetings in by_period:
        for index, room in zip(meetings, rng.sample(range(room_count), len(meetings))):
            rooms[index] = room
    return {'lecture_period': periods, 'lecture_room': rooms}


def random_solutions(data, seed, count):
    if count <= 0 or check_objects(data):
        return []
    lectures = data['lectures']
    period_count = data['period_count']
    room_count = data['room_count']
    size = len(lectures)
    if size > period_count * room_count or any(len(row) > period_count for row in data['course_lectures']):
        return []
    if size == 0:
        return [{'lecture_period': [], 'lecture_room': []}]

    position = {lecture: i for i, lecture in enumerate(lectures)}
    groups = [[position[lecture] for lecture in row] for row in data['course_lectures']]
    rng = random.Random(seed)
    solutions = []
    seen = set()
    repeats = 0
    while len(solutions) < count and repeats < 64:
        candidate = _draw_timetable(groups, size, period_count, room_count, rng, False)
        if candidate is None:
            # Choosing the least occupied distinct periods keeps period loads within one of each other.
            candidate = _draw_timetable(groups, size, period_count, room_count, rng, True)
        key = (tuple(candidate['lecture_period']), tuple(candidate['lecture_room']))
        if key in seen:
            repeats += 1
            continue
        seen.add(key)
        solutions.append(candidate)
        repeats = 0
    return solutions
