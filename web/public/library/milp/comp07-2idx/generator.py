import random
from pyscipopt import Model, quicksum


parameter_schema = {
    'cohorts': {'type': 'integer', 'default': 4, 'minimum': 1, 'maximum': 32, 'description': 'Number of academic cohorts, each contributing six courses and one room.'},
    'blocked_fraction': {'type': 'number', 'default': 0.2, 'minimum': 0.05, 'maximum': 0.4, 'description': 'Fraction of non-planted periods blocked for each course, with the count rounded down.'}
}

DATA_FIELDS = {
    'num_days': 'Number of chronological teaching days per week, indexed from zero.',
    'slots_per_day': 'Number of consecutive one-hour slots per day, indexed from zero.',
    'num_courses': 'Number of courses, with course identifiers starting at zero.',
    'num_teachers': 'Number of teachers, with teacher identifiers starting at zero.',
    'num_rooms': 'Number of rooms, with room identifiers starting at zero.',
    'num_curricula': 'Number of curricula, with curriculum identifiers starting at zero.',
    'lectures_per_course': 'Entry c is the number of one-hour lectures required weekly for course c.',
    'course_teacher': 'Entry c is the identifier of the teacher responsible for course c.',
    'course_students': 'Entry c is the number of students attending each lecture of course c.',
    'minimum_working_days': 'Entry c is the target minimum number of distinct teaching days per week for course c.',
    'room_capacity': 'Entry r is the number of student seats in room r.',
    'curriculum_courses': 'Entry u lists the distinct course identifiers belonging to curriculum u.',
    'unavailable_periods': 'Each [c,d,s] lists a forbidden period for course c on day d in slot s.'
}

SOLUTION_FIELDS = {
    'lecture_assignment': 'Sparse binary entries [course,lecture,day,slot,room] with value one. Lecture identifiers start at zero within each course. All omitted entries are zero.'
}


def _shuffled(rng, items):
    result = list(items)
    rng.shuffle(result)
    return result


def _name(family, *indices):
    return family + '_' + '_'.join(map(str, indices))


def _available(data):
    blocked = {tuple(row) for row in data['unavailable_periods']}
    return [[(d, s) for d in range(data['num_days']) for s in range(data['slots_per_day'])
             if (c, d, s) not in blocked] for c in range(data['num_courses'])]


def _neighbors(s, slots):
    return [j for j in (s - 1, s + 1) if 0 <= j < slots]


def generate_data(seed: int, profile: dict) -> dict:
    rng = random.Random(seed)
    cohorts = int(profile['cohorts'])
    fraction = float(profile['blocked_fraction'])
    days, slots = 5, 5
    week = range(days * slots)
    count = 6 * cohorts
    groups = [list(range(6 * h, 6 * h + 6)) for h in range(cohorts)]
    loads = []
    teachers = [0] * count
    staff = []
    planted = [[] for c in range(count)]
    for group in groups:
        mix = [3] * 6
        if rng.random() >= 0.8:
            mix = rng.choice([[1, 2, 3, 3, 3, 6], [1, 2, 3, 3, 4, 5]])
        loads.extend(_shuffled(rng, mix))
        remaining = _shuffled(rng, group)
        while remaining:
            c = remaining.pop(0)
            courses = [c]
            partners = [b for b in remaining if loads[c] + loads[b] <= 6]
            if partners and rng.random() < 0.5:
                b = rng.choice(partners)
                remaining.remove(b)
                courses.append(b)
            for b in courses:
                teachers[b] = len(staff)
            staff.append(courses)
        periods = _shuffled(rng, week)
        start = 0
        for c in group:
            planted[c] = sorted(periods[start:start + loads[c]])
            start += loads[c]

    events = [[] for p in week]
    for c, periods in enumerate(planted):
        for lecture, p in enumerate(periods):
            events[p].append([c, lecture])
    assignment = []
    for p, lectures in enumerate(events):
        d, s = divmod(p, slots)
        rooms = _shuffled(rng, range(cohorts))
        for (c, lecture), r in zip(lectures, rooms):
            assignment.append([c, lecture, d, s, r])

    curricula = []
    for h, group in enumerate(groups):
        core = []
        hours = 0
        for c in _shuffled(rng, group):
            if hours + loads[c] > 9:
                curricula.append(sorted(core))
                core = []
                hours = 0
            core.append(c)
            hours += loads[c]
        curricula.append(sorted(core))
        anchor = rng.choice(group)
        track = [anchor]
        occupied = set(planted[anchor])
        adjacent = (h + 1) % cohorts
        candidates = _shuffled(rng, range(count))
        candidates.sort(key=lambda c: c // 6 != adjacent)
        for c in candidates:
            if len(occupied) + loads[c] <= 9 and occupied.isdisjoint(planted[c]):
                track.append(c)
                occupied.update(planted[c])
                if len(track) == 3:
                    break
        if sorted(track) not in curricula:
            curricula.append(sorted(track))

    tiers = [30, 40, 50, 70, 90]
    weights = [25, 30, 25, 15, 5]
    capacity = rng.choices(tiers, weights=weights, k=cohorts)
    students = [min(90, base + rng.choice([0, 1, 2, 3, 5, 6, 10]))
                for base in rng.choices(tiers, weights=weights, k=count)]
    targets = []
    for load in loads:
        target = min(days, load)
        targets.append(target if rng.random() < 0.75 else max(1, target - 1))
    blocked = []
    for courses in staff:
        priority = [d * slots + s for d in _shuffled(rng, range(days))
                    for s in _shuffled(rng, range(slots))]
        for c in courses:
            free = [p for p in priority if p not in planted[c]]
            for p in free[:int(fraction * len(free))]:
                blocked.append([c, p // slots, p % slots])
    data = {'num_days': days, 'slots_per_day': slots, 'num_courses': count,
            'num_teachers': len(staff), 'num_rooms': cohorts, 'num_curricula': len(curricula),
            'lectures_per_course': loads, 'course_teacher': teachers, 'course_students': students,
            'minimum_working_days': targets, 'room_capacity': capacity,
            'curriculum_courses': curricula, 'unavailable_periods': sorted(blocked)}
    data['feasibility_witness'] = model_from_solution(data, {'lecture_assignment': assignment})
    return data


def solution_from_model(data, values) -> dict:
    entries = []
    for c, periods in enumerate(_available(data)):
        lecture = 0
        for d, s in periods:
            for r in range(data['num_rooms']):
                if values[_name('x', c, d, s, r)] > 0.5:
                    entries.append([c, lecture, d, s, r])
                    lecture += 1
    return {'lecture_assignment': entries}


def model_from_solution(data, solution) -> dict:
    count = data['num_courses']
    slots = data['slots_per_day']
    days = range(data['num_days'])
    rooms = range(data['num_rooms'])
    placements = [{} for c in range(count)]
    for c, lecture, d, s, r in solution['lecture_assignment']:
        placements[c][d, s] = r
    values = {}
    for c, periods in enumerate(_available(data)):
        schedule = placements[c]
        for d, s in periods:
            room = schedule.get((d, s))
            values[_name('y', c, d, s)] = int(room is not None)
            for r in rooms:
                values[_name('x', c, d, s, r)] = int(room == r)
        taught = {d for d, s in schedule}
        visited = set(schedule.values())
        for d in days:
            values[_name('day', c, d)] = int(d in taught)
        for k in range(1, data['minimum_working_days'][c] + 1):
            values[_name('miss', c, k)] = int(len(taught) < k)
        for r in rooms:
            values[_name('used', c, r)] = int(r in visited)
    for u, members in enumerate(data['curriculum_courses']):
        occupied = {p for c in members for p in placements[c]}
        for d in days:
            for s in range(slots):
                alone = (d, s) in occupied and all((d, j) not in occupied for j in _neighbors(s, slots))
                values[_name('isolated', u, d, s)] = int(alone)
    return values


def build_model(data: dict) -> Model:
    model = Model('timetable')
    def binary(family, *indices):
        return model.addVar(name=_name(family, *indices), vtype='B', lb=0, ub=1)

    def row(condition, family, *indices):
        model.addCons(condition, name=_name(family, *indices))

    courses = range(data['num_courses'])
    rooms = range(data['num_rooms'])
    ndays = data['num_days']
    slots = data['slots_per_day']
    days = range(ndays)
    available = _available(data)
    x, y = {}, {}
    costs = []
    for c, periods in enumerate(available):
        day = [binary('day', c, d) for d in days]
        used = [binary('used', c, r) for r in rooms]
        costs.extend(used)
        deficits = [max(0, data['course_students'][c] - cap) for cap in data['room_capacity']]
        for d, s in periods:
            active = binary('y', c, d, s)
            y[c, d, s] = active
            choices = []
            for r in rooms:
                place = binary('x', c, d, s, r)
                x[c, d, s, r] = place
                choices.append(place)
                row(place <= used[r], 'roomactive', c, d, s, r)
                if deficits[r]:
                    costs.append(deficits[r] * place)
            row(quicksum(choices) == active, 'placement', c, d, s)
            row(active <= day[d], 'dayactive', c, d, s)
        for d in days:
            terms = [y[c, d, s] for s in range(slots) if (c, d, s) in y]
            row(day[d] <= (quicksum(terms) if terms else 0), 'dayoccupied', c, d)
        weekly = [y[c, d, s] for d, s in periods]
        # With no available periods all day indicators are forced to zero.
        row(quicksum(weekly if weekly else day) == data['lectures_per_course'][c], 'load', c)
        for r in rooms:
            terms = [x[c, d, s, r] for d, s in periods]
            row(used[r] <= (quicksum(terms) if terms else 0), 'roomvisited', c, r)
        total_days = quicksum(day)
        for k in range(1, data['minimum_working_days'][c] + 1):
            miss = binary('miss', c, k)
            row(total_days >= k * (1 - miss), 'thresholdlow', c, k)
            row(total_days <= k - 1 + (ndays - k + 1) * (1 - miss), 'thresholdhigh', c, k)
            costs.append(5 * miss)

    staff = [[] for t in range(data['num_teachers'])]
    for c, t in enumerate(data['course_teacher']):
        staff[t].append(c)
    for d in days:
        for s in range(slots):
            present = [c for c in courses if (c, d, s) in y]
            if present:
                for r in rooms:
                    row(quicksum([x[c, d, s, r] for c in present]) <= 1, 'occupancy', d, s, r)
            for t, members in enumerate(staff):
                terms = [y[c, d, s] for c in members if (c, d, s) in y]
                if terms:
                    row(quicksum(terms) <= 1, 'teaching', t, d, s)

    for u, members in enumerate(data['curriculum_courses']):
        for d in days:
            occupied = []
            for s in range(slots):
                terms = [y[c, d, s] for c in members if (c, d, s) in y]
                activity = quicksum(terms) if terms else 0
                occupied.append(activity)
                if terms:
                    row(activity <= 1, 'curriculum', u, d, s)
            for s in range(slots):
                isolated = binary('isolated', u, d, s)
                neighbors = _neighbors(s, slots)
                nearby = [occupied[j] for j in neighbors]
                row(isolated >= occupied[s] - (quicksum(nearby) if nearby else 0), 'isolation', u, d, s)
                row(isolated <= occupied[s], 'presence', u, d, s)
                for j in neighbors:
                    row(isolated <= 1 - occupied[j], 'adjacency', u, d, s, j)
                costs.append(2 * isolated)
    model.setObjective(quicksum(costs) - data['num_courses'], 'minimize')
    return model
