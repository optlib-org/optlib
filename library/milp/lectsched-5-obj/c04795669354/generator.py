import random
import itertools
from pyscipopt import Model, quicksum


parameter_schema = [
    {'name': 'program_count', 'type': 'integer', 'default': 4, 'minimum': 1, 'maximum': 32, 'role': 'size', 'description': 'Number of programs, each with seven courses, 22 weekly lectures and 42 students.'},
    {'name': 'visiting_students', 'type': 'integer', 'default': 3, 'minimum': 1, 'maximum': 5, 'role': 'difficulty', 'description': 'Students per six-person group taking a neighboring program elective when another program exists.'}
]

DATA_FIELDS = {
    'lectures': 'Weekly lecture identifiers in solution order, numbered consecutively from zero.',
    'course_lectures': 'Entry c lists the required weekly lecture identifiers of course c. The lists partition lectures in catalog order.',
    'period_count': 'Number of periods in one teaching week, indexed from zero in day-major order with four slots per day.',
    'room_count': 'Number of shared teaching rooms, identified by consecutive integers starting at zero.',
    'student_courses': 'Entry s lists the distinct course identifiers taken by student s, with four core courses followed by one elective.'
}

SOLUTION_FIELDS = {
    'lecture_period': 'Period identifier for each weekly lecture, in lectures order.',
    'lecture_room': 'Room identifier for each weekly lecture, in lectures order.'
}


def _pairs(data):
    pairs = set()
    for courses in data['student_courses']:
        pairs.update(itertools.combinations(sorted(set(courses)), 2))
    return sorted(pairs)


def generate_data(seed: int, profile: dict) -> dict:
    rng = random.Random(seed)
    programs = int(profile['program_count'])
    visitors = int(profile['visiting_students'])
    period_count = 20
    lectures = []
    course_lectures = []
    for program in range(programs):
        loads = [2, 3, 3, 3, 3, 4, 4]
        rng.shuffle(loads)
        for load in loads:
            first = len(lectures)
            meetings = list(range(first, first + load))
            course_lectures.append(meetings)
            lectures.extend(meetings)

    timetable = {
        'lecture_period': [k % period_count for k in lectures],
        'lecture_room': [k // period_count for k in lectures]
    }
    room_count = 1 + max(timetable['lecture_room'])
    student_courses = []
    for program in range(programs):
        home = 7 * program
        neighbor = 7 * ((program + 1) % programs)
        for group in range(7):
            core = [home + (group + offset) % 7 for offset in range(4)]
            home_electives = [c for c in range(home, home + 7) if c not in core]
            for member in range(6):
                if programs > 1 and member < visitors:
                    elective = neighbor + rng.randrange(2)
                else:
                    elective = rng.choice(home_electives)
                student_courses.append(core + [elective])

    data = {'lectures': lectures, 'course_lectures': course_lectures,
            'period_count': period_count, 'room_count': room_count,
            'student_courses': student_courses}
    data['feasibility_witness'] = model_from_solution(data, timetable)
    return data


def build_model(data: dict) -> Model:
    model = Model('lectsched')
    periods = range(data['period_count'])
    rooms = range(data['room_count'])
    courses = data['course_lectures']
    x = {}
    a = {}
    y = {}
    for lecture in data['lectures']:
        for t in periods:
            x[lecture, t] = model.addVar(name=f'x_{lecture}_{t}', vtype='B', lb=0, ub=1)
        model.addCons(quicksum(x[lecture, t] for t in periods) == 1, name=f'assign_{lecture}')

    for c, meetings in enumerate(courses):
        for t in periods:
            a[c, t] = model.addVar(name=f'a_{c}_{t}', vtype='B', lb=0, ub=1)
            model.addCons(quicksum(x[lecture, t] for lecture in meetings) == a[c, t], name=f'meeting_{c}_{t}')
            for r in rooms:
                y[c, t, r] = model.addVar(name=f'y_{c}_{t}_{r}', vtype='B', lb=0, ub=1)
            model.addCons(quicksum(y[c, t, r] for r in rooms) == a[c, t], name=f'placement_{c}_{t}')

    for t in periods:
        for r in rooms:
            model.addCons(quicksum(y[c, t, r] for c in range(len(courses))) <= 1, name=f'occupancy_{t}_{r}')

    penalties = []
    for c, d in _pairs(data):
        for t in periods:
            suffix = f'_{c}_{d}_{t}'
            z = model.addVar(name='z' + suffix, vtype='B', lb=0, ub=1)
            model.addCons(z >= a[c, t] + a[d, t] - 1, name='overlap' + suffix)
            model.addCons(z <= a[c, t], name='first' + suffix)
            model.addCons(z <= a[d, t], name='second' + suffix)
            penalties.append(z)
    model.setObjective(quicksum(penalties), 'minimize')
    return model


def solution_from_model(data, values) -> dict:
    periods = range(data['period_count'])
    rooms = range(data['room_count'])
    lecture_period = [next(t for t in periods if values[f'x_{lecture}_{t}'] > 0.5)
                      for lecture in data['lectures']]
    lecture_room = [0] * len(lecture_period)
    for c, meetings in enumerate(data['course_lectures']):
        for lecture in meetings:
            t = lecture_period[lecture]
            lecture_room[lecture] = next(r for r in rooms if values[f'y_{c}_{t}_{r}'] > 0.5)
    return {'lecture_period': lecture_period, 'lecture_room': lecture_room}


def model_from_solution(data, solution) -> dict:
    periods = range(data['period_count'])
    rooms = range(data['room_count'])
    lecture_period = solution['lecture_period']
    lecture_room = solution['lecture_room']
    values = {}
    for lecture in data['lectures']:
        for t in periods:
            values[f'x_{lecture}_{t}'] = int(lecture_period[lecture] == t)
    for c, meetings in enumerate(data['course_lectures']):
        room_at = [-1] * len(periods)
        for lecture in meetings:
            room_at[lecture_period[lecture]] = lecture_room[lecture]
        for t in periods:
            values[f'a_{c}_{t}'] = int(room_at[t] >= 0)
            for r in rooms:
                values[f'y_{c}_{t}_{r}'] = int(room_at[t] == r)
    for c, d in _pairs(data):
        for t in periods:
            values[f'z_{c}_{d}_{t}'] = values[f'a_{c}_{t}'] * values[f'a_{d}_{t}']
    return values
