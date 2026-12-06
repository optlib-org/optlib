import random
from itertools import combinations
from pyscipopt import Model, quicksum


parameter_schema = [
    {'name': 'tracks', 'type': 'integer', 'default': 6, 'minimum': 1, 'maximum': 48, 'role': 'size', 'description': 'Number of on-campus curriculum cohorts.'},
    {'name': 'requested_days', 'type': 'integer', 'default': 1, 'minimum': 1, 'maximum': 3, 'role': 'difficulty', 'description': 'Number of distinct weekdays with time requests per professor.'}
]

DATA_FIELDS = {
    'days': 'Weekday identifiers in teaching order from Monday through Friday.',
    'periods': 'Daily 55-minute period labels in order, 1 through 7, with lunch after 4.',
    'rooms': 'Physical room identifiers in room index order.',
    'room_types': 'Room-type identifiers in type index order.',
    'room_type': 'Room-type identifier for each physical room in room order.',
    'room_capacity': 'Student seats per physical room in room order.',
    'professors': 'Instructor identifiers in professor index order, including alternates.',
    'professor_availability': 'Code by professor, weekday and period position. Available is 1, ordinary request is 0, important is -1 and strongest is -2.',
    'professor_is_adjunct': 'Adjunct status as a Boolean per professor in professor order.',
    'courses': 'Course identifiers in course index order, with distinct lecture and laboratory courses.',
    'course_periods': 'Required weekly count of 55-minute periods per course in course order.',
    'sections': 'Offered section identifiers in section index order, including room reservations.',
    'section_course': 'Course identifier per section in section order.',
    'section_professor': 'Main professor identifier per section in section order.',
    'section_co_professors': 'List of alternate professor identifiers per section in section order.',
    'section_room_type': 'Required room-type identifier per section in section order.',
    'eligible_rooms': 'List of requested physical room identifiers of the required type with enough seats per section in section order.',
    'section_capacity': 'Maximum enrolled students per section in section order, zero for a reservation.',
    'section_is_lab': 'Boolean per section in section order indicating a single uninterrupted laboratory block.',
    'section_lab_tie': 'Lecture-laboratory tie identifier per section in section order, empty string for no tie.',
    'section_mandated_slots': 'List of required [weekday identifier, period label] meetings per section in section order.',
    'section_final_exam': 'Final-exam course identifier per section in section order, empty string for no exam.',
    'students': 'Individual student identifiers in consecutive final subgroup membership blocks.',
    'subgroups': 'Indivisible subgroup identifiers in membership-block order.',
    'subgroup_size': 'Number of students in each consecutive membership block in subgroup order.',
    'subgroup_required_courses': 'List of distinct course identifiers required by every member, in subgroup order.',
    'availability_base_weight': 'Objective units per professor-slot violation at availability level zero.',
    'first_last_weight': 'Objective units per professor-day teaching both endpoint periods.',
    'tuesday_weight': 'Objective units per qualifying professor missing Tuesday teaching.',
    'two_period_spacing_weight': 'Objective units per violating two-day window of a two-period non-lab section.',
    'three_period_spacing_weight': 'Objective units per violating three-day window of a three-period non-lab section.',
    'day_off_weight': 'Objective units per professor teaching on all five days.'
}

SOLUTION_FIELDS = {
    'section_meeting': 'Selected [section identifier, weekday identifier, period label, physical room identifier] meetings. Omitted entries are zero.',
    'subgroup_enrollment': 'Selected [subgroup identifier, section identifier] enrollments. Omitted entries are zero.'
}


def _split_cohorts(cohorts, capacities):
    pieces = [[members] for members in cohorts]
    for _ in cohorts:
        # The exact minimum-overflow assignment uses private stream i for piece i
        # and the local mathematics section for every piece. Only intact groups overflow.
        excess = [len(group[0]) - caps[0] for group, caps in zip(pieces, capacities)]
        k = max(range(len(pieces)), key=lambda i: excess[i])
        members = pieces[k][0]
        cut = len(members) - excess[k]
        pieces[k] = [members[:cut], members[cut:]]
    return pieces


def generate_data(seed: int, profile: dict) -> dict:
    rng = random.Random(seed)
    n = int(profile['tracks'])
    requested_days = int(profile['requested_days'])
    data = {key: [] for key in DATA_FIELDS}
    days = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday']
    periods = list(range(1, 8))
    data.update(days=days, periods=periods, room_types=['classroom', 'simulator'],
                rooms=list(range(4 * n)), professors=list(range(3 * n)),
                availability_base_weight=5, first_last_weight=1, tuesday_weight=1,
                two_period_spacing_weight=1, three_period_spacing_weight=1, day_off_weight=5)
    capacities = [[15, rng.randint(2, 7)] for _ in range(n)]
    cohorts = []
    next_student = 0
    for caps in capacities:
        count = sum(caps)
        cohorts.append(list(range(next_student, next_student + count)))
        next_student += count
        data['room_type'].extend(['classroom', 'classroom', 'simulator', 'simulator'])
        data['room_capacity'].extend([30, 30, 15, 15])
    pieces = _split_cohorts(cohorts, capacities)
    solution = {key: [] for key in SOLUTION_FIELDS}
    for k in range(n):
        course = [name + str(k) for name in ['Navigation', 'Simulator', 'Operations', 'NauticalScience']]
        course.extend(['Mathematics' + str(k // 2), 'Reservation' + str(k)])
        hours = [3, 2, 2, 4, 3, 1]
        for c, h in zip(course, hours):
            if c not in data['courses']:
                data['courses'].append(c)
                data['course_periods'].append(h)
        groups = []
        for members in pieces[k]:
            g = len(data['subgroups'])
            groups.append(g)
            data['subgroups'].append(g)
            data['students'].extend(members)
            data['subgroup_size'].append(len(members))
            data['subgroup_required_courses'].append(course[:5])
        order = rng.sample(days, len(days))
        lecture = [[day, 2] for day in order[1:4]]
        lab = [[order[0], 2], [order[0], 3]]
        free = [[day, t] for day in days for t in periods if [day, t] not in lecture + lab]
        draw = rng.sample(free, sum(hours[2:]))
        slots = [lecture, lab, draw[:2], draw[2:6], draw[6:9], draw[9:10]]
        fixed_lab = rng.randrange(2)
        for c, meetings in enumerate(slots):
            for stream in range(2 if c < 4 else 1):
                s = len(data['sections'])
                is_lab = c == 1
                kind = 'simulator' if is_lab else 'classroom'
                offset = 2 if is_lab else 0
                base = 4 * k + offset
                home = base + stream
                requested = [base, base + 1]
                if n > 1:
                    neighbor = k + 1 if k + 1 < n else k - 1
                    requested.append(4 * neighbor + offset + stream)
                cap = capacities[k][stream] if c < 4 else (30 if c == 4 else 0)
                p = 3 * k + (2 if c == 4 else stream)
                alternates = []
                if rng.randrange(2):
                    other = rng.randrange(3 * n - 1)
                    alternates.append(other + int(other >= p))
                mandated = []
                if c == 5 or (is_lab and stream == fixed_lab):
                    mandated = [rng.choice(meetings)[:]]
                data['sections'].append(s)
                data['section_course'].append(course[c])
                data['section_professor'].append(p)
                data['section_co_professors'].append(alternates)
                data['section_room_type'].append(kind)
                data['section_capacity'].append(cap)
                data['eligible_rooms'].append([r for r in requested if data['room_type'][r] == kind and data['room_capacity'][r] >= cap])
                data['section_is_lab'].append(is_lab)
                data['section_lab_tie'].append('Tie' + str(2 * k + stream) if c < 2 else '')
                data['section_mandated_slots'].append(mandated)
                data['section_final_exam'].append(course[c] if c in (0, 2, 3, 4) else '')
                solution['section_meeting'].extend([[s, day, t, home] for day, t in meetings])
                attending = [groups[stream]] if c < 4 else (groups if c == 4 else [])
                solution['subgroup_enrollment'].extend([[g, s] for g in attending])
        adjunct = rng.randrange(2)
        for i in range(3):
            data['professor_is_adjunct'].append(i == adjunct)
            availability = [[1 for _ in periods] for _ in days]
            for d in rng.sample(range(len(days)), requested_days):
                block = range(4) if rng.randrange(2) == 0 else range(4, 7)
                level = -2 if i == adjunct else rng.choice([0, -1])
                for t in block:
                    availability[d][t] = level
            data['professor_availability'].append(availability)
    data['feasibility_witness'] = _form(data, None, solution, True)
    return data


def _name(family, indices):
    return '_'.join([family] + [str(i) for i in indices])


def _form(data, model, solution, check):
    # Numeric mode evaluates the same binary definitions and can check every row.
    numeric = model is None
    total = sum if numeric else quicksum
    values = {}
    selected = {tuple(v) for v in solution['section_meeting']} if numeric else set()
    enrolled = {tuple(v) for v in solution['subgroup_enrollment']} if numeric else set()

    def bit(family, indices, count, threshold=1):
        name = _name(family, indices)
        if numeric:
            value = int(count >= threshold)
            values[name] = value
            return value
        return model.addVar(name=name, vtype='B', lb=0, ub=1)

    def row(family, indices, relation):
        if numeric:
            if check and not relation:
                raise ValueError(_name(family, indices))
        else:
            model.addCons(relation, name=_name(family, indices))

    days, periods = data['days'], data['periods']
    D, T = range(len(days)), range(len(periods))
    slots = [(d, t) for d in D for t in T]
    S, G, P, R = (data[key] for key in ('sections', 'subgroups', 'professors', 'rooms'))
    rooms = data['eligible_rooms']
    course = data['section_course']
    duration = dict(zip(data['courses'], data['course_periods']))
    lab, ties = data['section_is_lab'], data['section_lab_tie']
    x, meeting, e, u = {}, {}, {}, {}
    cost = []
    by_course = {c: [] for c in data['courses']}
    by_room = [[] for _ in R]
    main = [[] for _ in P]
    involved = [[] for _ in P]
    for s in S:
        h = duration[course[s]]
        by_course[course[s]].append(s)
        p = data['section_professor'][s]
        main[p].append(s)
        for instructor in sorted(set([p] + data['section_co_professors'][s])):
            involved[instructor].append(s)
        for r in rooms[s]:
            by_room[r].append(s)
        for d, t in slots:
            for r in rooms[s]:
                idx = (s, d, t, r)
                x[idx] = bit('x', idx, (s, days[d], periods[t], r) in selected)
            meeting[s, d, t] = total(x[s, d, t, r] for r in rooms[s])
        row('weekly', (s,), total(meeting[s, d, t] for d, t in slots) == h)
        for day, period in data['section_mandated_slots'][s]:
            d, t = days.index(day), periods.index(period)
            row('mandate', (s, d, t), meeting[s, d, t] == 1)
        if lab[s]:
            starts = [j for j in T if j + h <= len(T) and not (j < 4 < j + h)]
            for d in D:
                for r in rooms[s]:
                    b = {}
                    for j in starts:
                        count = sum(x[s, d, t, r] for t in range(j, j + h)) if numeric else 0
                        b[j] = bit('b', (s, d, j, r), count, h)
                    for t in T:
                        covering = [b[j] for j in starts if j <= t < j + h]
                        cover = total(covering) if covering else 0
                        row('block', (s, d, t, r), x[s, d, t, r] == cover)
        elif h in (2, 3):
            weight = data['two_period_spacing_weight' if h == 2 else 'three_period_spacing_weight']
            for d in range(len(D) - h + 1):
                count = total(meeting[s, k, t] for k in range(d, d + h) for t in T)
                q = bit('q', (s, d), count, h)
                row('spacing_lo', (s, d), h * q <= count)
                row('spacing_hi', (s, d), count <= h - 1 + q)
                cost.append(weight * q)
    for r in R:
        if by_room[r]:
            for d, t in slots:
                row('room', (r, d, t), total(x[s, d, t, r] for s in by_room[r]) <= 1)

    loads = [[] for _ in S]
    lectures = {}
    for s in S:
        if ties[s] and not lab[s]:
            lectures.setdefault(ties[s], []).append(s)
    course_position = {c: i for i, c in enumerate(data['courses'])}
    for g in G:
        options = []
        for c in data['subgroup_required_courses'][g]:
            sections = by_course[c]
            for s in sections:
                e[g, s] = bit('e', (g, s), (g, s) in enrolled)
                loads[s].append(data['subgroup_size'][g] * e[g, s])
            row('register', (g, course_position[c]), total(e[g, s] for s in sections) == 1)
            options.extend(sections)
        for d, t in slots:
            for s in options:
                idx = (g, s, d, t)
                attend = e[g, s] + meeting[s, d, t]
                u[idx] = bit('u', idx, attend, 2)
                row('attendance_e', idx, u[idx] <= e[g, s])
                row('attendance_m', idx, u[idx] <= meeting[s, d, t])
                row('attendance_lo', idx, u[idx] >= attend - 1)
            if options:
                row('conflict', (g, d, t), total(u[g, s, d, t] for s in options) <= 1)
        for s in options:
            if lab[s] and ties[s]:
                for lecture in lectures.get(ties[s], []):
                    row('tie', (g, s, lecture), e[g, s] <= e.get((g, lecture), 0))
        for i, j in combinations(sorted(s for s in options if ties[s]), 2):
            if ties[i] != ties[j]:
                continue
            for d in D:
                count = total(u[g, i, d, t] + u[g, j, d, t] for t in T)
                row('combined', (g, i, j, d), count <= 4 + 7 * (2 - e[g, i] - e[g, j]))
                for t in range(len(T) - 1):
                    if periods[t] != 4:
                        for first, second in [(i, j), (j, i)]:
                            row('break', (g, first, second, d, t), u[g, first, d, t] + u[g, second, d, t + 1] <= 1)
    for s in S:
        if loads[s]:
            row('capacity', (s,), total(loads[s]) <= data['section_capacity'][s])

    for p in P:
        workdays = []
        for d in D:
            teaching = []
            for t in T:
                idx = (p, d, t)
                load = total(meeting[s, d, t] for s in main[p]) if main[p] else 0
                teaching.append(load)
                if main[p]:
                    row('instructor', idx, load <= 1)
                level = data['professor_availability'][p][d][t]
                if level <= 0:
                    affected = [meeting[s, d, t] for s in involved[p]]
                    count = total(affected) if affected else 0
                    a = bit('a', idx, count)
                    row('request_hi', idx, a <= count)
                    for s in involved[p]:
                        row('request_lo', (p, d, t, s), a >= meeting[s, d, t])
                    cost.append(data['availability_base_weight'] * 10 ** (-level) * a)
            count = total(teaching)
            y = bit('y', (p, d), count)
            workdays.append(y)
            row('workday_lo', (p, d), y <= count)
            row('workday_hi', (p, d), count <= len(T) * y)
            endpoints = teaching[0] + teaching[-1]
            f = bit('f', (p, d), endpoints, 2)
            row('endpoints_lo', (p, d), 2 * f <= endpoints)
            row('endpoints_hi', (p, d), endpoints <= 1 + f)
            cost.append(data['first_last_weight'] * f)
        if sum(duration[course[s]] for s in main[p]) >= 9:
            tue = workdays[days.index('Tuesday')]
            v = bit('v', (p,), 1 - tue)
            row('tuesday', (p,), v + tue == 1)
            cost.append(data['tuesday_weight'] * v)
        count = total(workdays)
        o = bit('o', (p,), count, len(D))
        row('rest_lo', (p,), len(D) * o <= count)
        row('rest_hi', (p,), count <= len(D) - 1 + o)
        cost.append(data['day_off_weight'] * o)
    if numeric:
        return values
    model.setObjective(quicksum(cost), 'minimize')
    return model


def build_model(data: dict) -> Model:
    return _form(data, Model('Academy'), None, False)


def model_from_solution(data, solution) -> dict:
    return _form(data, None, solution, False)


def solution_from_model(data, values) -> dict:
    meetings, enrollments = [], []
    for name, value in values.items():
        if value <= 0.5:
            continue
        if name.startswith('x_'):
            s, d, t, r = map(int, name.split('_')[1:])
            meetings.append([s, d, t, r])
        elif name.startswith('e_'):
            g, s = map(int, name.split('_')[1:])
            enrollments.append([g, s])
    return {'section_meeting': [[s, data['days'][d], data['periods'][t], r] for s, d, t, r in sorted(meetings)],
            'subgroup_enrollment': sorted(enrollments)}
