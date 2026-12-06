import math
import random
from bisect import bisect_right
from itertools import accumulate
from pyscipopt import Model, quicksum


parameter_schema = [
    {'name': 'num_rooms', 'type': 'integer', 'minimum': 1, 'maximum': 24, 'default': 3, 'role': 'size', 'description': 'Parallel operating rooms.'},
    {'name': 'num_days', 'type': 'integer', 'minimum': 1, 'maximum': 8, 'default': 1, 'role': 'size', 'description': 'Days in the planning horizon.'},
    {'name': 'workload_level', 'type': 'integer', 'minimum': 1, 'maximum': 3, 'default': 2, 'role': 'difficulty', 'description': 'Workload factor index in [0.75, 1.50, 2.00].'},
    {'name': 'scenario', 'type': 'integer', 'minimum': 1, 'maximum': 4, 'default': 1, 'role': 'data', 'description': 'Objective weight scenario I through IV.'}
]

DATA_FIELDS = {
    'num_days': 'Number of planning days, numbered chronologically from 1.',
    'num_rooms': 'Number of operating rooms, numbered from 1.',
    'num_surgeries': 'Number of waiting-list surgeries, numbered from 1, including the case that crosses the workload threshold.',
    'num_surgeons': 'Number of real surgeons, numbered from 1. Identifier 0 denotes solo surgery.',
    'experience_levels': 'Ordered experience codes [0, 1, 2, 3] for solo, junior resident, senior resident and faculty.',
    'surgeon_levels': 'Entry [k-1] is real surgeon k’s experience code.',
    'responsible_surgeons': 'Entry [i-1] is the identifier of the faculty surgeon responsible for surgery i.',
    'due_days': 'Entry [i-1] is the due day of surgery i, counting from day 1 and possibly beyond the horizon.',
    'room_eligibility': 'Entry [i-1][j-1] is 1 if room j can host surgery i and 0 otherwise.',
    'level_eligibility': 'Entry [i-1][l] is 1 if surgery i admits assistant level l and 0 otherwise, with l=0 denoting solo permission.',
    'duration_minutes': 'Entry [i-1][l] is occupied minutes for surgery i at level l, including setup, cleanup and preparation. Column 0 always gives the solo baseline.',
    'room_capacity_minutes': 'Entry [j-1][h-1] is the closing time of room j on day h in minutes after opening.',
    'surgeon_availability_minutes': 'Entry [k-1][h-1] is real surgeon k’s total operating-minute budget on day h. Zero means unavailable.',
    'objective_weights': 'Dimensionless weights ordered by number scheduled, tardiness and surgeon idle time.',
    'duration_inputs': 'Row [i-1] contains the solo arithmetic mean in minutes, dimensionless coefficient of variation and three fractional duration changes in junior, senior and faculty order.',
    'specialized_rooms': 'Entry [j-1] is 1 if room j has specialized equipment and 0 otherwise.',
    'requires_specialized': 'Entry [i-1] is 1 if surgery i requires specialized equipment and 0 otherwise.'
}

SOLUTION_FIELDS = {
    'scheduled': 'Entry [i-1] is 1 if surgery i is performed and 0 if deferred.',
    'assigned_day': 'Entry [i-1] is the one-based day of surgery i, or null if deferred.',
    'assigned_room': 'Entry [i-1] is the one-based room identifier for surgery i, or null if deferred.',
    'assigned_assistant': 'Entry [i-1] is the real assistant identifier for surgery i, 0 for solo, or null if deferred.',
    'start_minutes': 'Entry [i-1] is the continuous start of surgery i in minutes after opening on its day, or null if deferred.'
}


def _ids(count):
    return range(1, count + 1)


def _flags(rng, size, count):
    flags = [0] * size
    for pos in rng.sample(range(size), count):
        flags[pos] = 1
    return flags


def _availability(rng, days):
    minutes = [0] * days
    for first in range(0, days, 5):
        block = range(first, min(first + 5, days))
        available = rng.sample(block, rng.randint(3, 5)) if len(block) == 5 else block
        for day in available:
            minutes[day] = rng.choice([240, 360, 480])
    return minutes


def _layout(data):
    rooms = data['num_rooms']
    durations = data['duration_minutes']
    admitted = data['level_eligibility']
    minimum = [min(t for t, ok in zip(row, flags) if ok) for row, flags in zip(durations, admitted)]
    capacities = data['room_capacity_minutes'] + data['surgeon_availability_minutes']
    for r, budgets in enumerate(capacities, 1):
        cases = []
        lengths = []
        for i, lead in enumerate(data['responsible_surgeons'], 1):
            t = minimum[i-1]
            if r <= rooms:
                if not data['room_eligibility'][i-1][r-1]:
                    continue
            elif r - rooms != lead:
                level = data['surgeon_levels'][r-rooms-1]
                if not admitted[i-1][level]:
                    continue
                t = durations[i-1][level]
            cases.append(i)
            lengths.append(t)
        cumulative = list(accumulate(sorted(lengths)))
        for h, budget in enumerate(budgets, 1):
            yield r, h, cases, max(1, bisect_right(cumulative, budget))


def generate_data(seed: int, profile: dict) -> dict:
    rng = random.Random(seed)
    rooms = int(profile['num_rooms'])
    days = int(profile['num_days'])
    workload = int(profile['workload_level'])
    scenario = int(profile['scenario'])
    capacities = [[480] * days for j in range(rooms)]
    target = [0.75, 1.50, 2.00][workload-1] * sum(map(sum, capacities))
    durations, inputs, due, admitted = [], [], [], []
    total = 0.0
    while total <= target:
        mean = rng.choice([60, 120, 180, 240])
        cv = rng.choice([0.1, 0.2, 0.3, 0.4, 0.5])
        variance = math.log1p(cv * cv)
        solo = rng.lognormvariate(math.log(mean) - variance / 2, math.sqrt(variance))
        changes = [rng.uniform(0.20, 0.50), rng.uniform(-0.10, 0.20), rng.uniform(-0.30, -0.10)]
        inputs.append([mean, cv] + changes)
        durations.append([solo] + [solo * (1 + change) for change in changes])
        total += solo
        due.append(rng.randint(1, 4 * days))
        mask = rng.randint(1, 15)
        admitted.append([(mask >> level) & 1 for level in range(4)])
    n = len(durations)
    specialized = _flags(rng, rooms, max(1, (3 * rooms + 5) // 10))
    required = _flags(rng, n, (n + 5) // 10)
    eligible_rooms = [[int(not need or equipped) for equipped in specialized] for need in required]
    levels, availability = [], []
    for level in [1, 2, 3]:
        demand = sum(row[level] / sum(flags) for row, flags in zip(durations, admitted) if flags[level])
        supplied = 0
        while supplied <= 1.5 * demand:
            minutes = _availability(rng, days)
            availability.append(minutes)
            levels.append(level)
            supplied += sum(minutes)
    faculty = [k for k, level in enumerate(levels, 1) if level == 3]
    order = list(range(n))
    rng.shuffle(faculty)
    rng.shuffle(order)
    responsible = [0] * n
    for turn, pos in enumerate(order):
        responsible[pos] = faculty[turn % len(faculty)]
    weights = [[0.33, 0.33, 0.33], [0.6, 0.2, 0.2], [0.2, 0.6, 0.2], [0.2, 0.2, 0.6]]
    data = {
        'num_days': days, 'num_rooms': rooms, 'num_surgeries': n, 'num_surgeons': len(levels),
        'experience_levels': [0, 1, 2, 3], 'surgeon_levels': levels, 'responsible_surgeons': responsible,
        'due_days': due, 'room_eligibility': eligible_rooms, 'level_eligibility': admitted,
        'duration_minutes': durations, 'room_capacity_minutes': capacities,
        'surgeon_availability_minutes': availability, 'objective_weights': weights[scenario-1],
        'duration_inputs': inputs, 'specialized_rooms': specialized, 'requires_specialized': required
    }
    data['feasibility_witness'] = {f'x_{i}_{r}_{h}_{p}': 0 for r, h, cases, slots in _layout(data)
                                   for p in _ids(slots) for i in cases}
    return data


def build_model(data: dict) -> Model:
    model = Model('SurgeryScheduling')
    n, days, rooms = data['num_surgeries'], data['num_days'], data['num_rooms']
    capacity = data['room_capacity_minutes']
    availability = data['surgeon_availability_minutes']
    bound = max(map(max, capacity))
    times = data['duration_minutes']
    start = {i: model.addVar(name=f's_{i}', vtype='C', lb=0, ub=bound) for i in _ids(n)}
    finish = {i: model.addVar(name=f'f_{i}', vtype='C', lb=0, ub=bound) for i in _ids(n)}
    room_terms = {(i, h): [] for i in _ids(n) for h in _ids(days)}
    lead_terms = {key: [] for key in room_terms}
    assistant_terms = {key: [] for key in room_terms}
    duration_changes = {i: [] for i in _ids(n)}
    idle = []
    for r, h, cases, slots in _layout(data):
        limit = capacity[r-1][h-1] if r <= rooms else bound
        lengths = []
        for p in _ids(slots):
            slot = f'{r}_{h}_{p}'
            begin = model.addVar(name=f'c_{slot}_0', vtype='C', lb=0, ub=limit)
            end = model.addVar(name=f'c_{slot}_1', vtype='C', lb=0, ub=limit)
            assignments = []
            for i in cases:
                key = f'{i}_{slot}'
                x = model.addVar(name=f'x_{key}', vtype='B', lb=0, ub=1)
                assignments.append(x)
                if r <= rooms:
                    room_terms[i, h].append(x)
                elif r - rooms == data['responsible_surgeons'][i-1]:
                    lead_terms[i, h].append(x)
                else:
                    assistant_terms[i, h].append(x)
                    level = data['surgeon_levels'][r-rooms-1]
                    duration_changes[i].append((times[i-1][level] - times[i-1][0]) * x)
                slack = bound * (1 - x)
                for q, difference in enumerate([begin - start[i], end - finish[i]]):
                    model.addCons(difference <= slack, name=f'synchronize_{key}_{q}_0')
                    model.addCons(-difference <= slack, name=f'synchronize_{key}_{q}_1')
            occupied = quicksum(assignments) if assignments else 0
            if assignments:
                model.addCons(occupied <= 1, name=f'occupancy_{slot}')
            length = end - begin
            lengths.append(length)
            model.addCons(length >= 0, name=f'length_{slot}_0')
            model.addCons(length <= bound * occupied, name=f'length_{slot}_1')
            if p == 1:
                first_begin = begin
            else:
                if assignments:
                    model.addCons(occupied <= previous_occupied, name=f'prefix_{slot}')
                gap = begin - previous_end
                model.addCons(gap >= 0, name=f'sequence_{slot}_0')
                model.addCons(gap <= bound * occupied, name=f'sequence_{slot}_1')
            previous_end, previous_occupied = end, occupied
        if r > rooms:
            k = r - rooms
            busy = quicksum(lengths)
            model.addCons(busy <= availability[k-1][h-1], name=f'availability_{k}_{h}')
            idle.append(end - first_begin - busy)
    selected, tardiness = [], []
    for i in _ids(n):
        due = data['due_days'][i-1]
        by_day = []
        for h in _ids(days):
            room = quicksum(room_terms[i, h])
            lead = quicksum(lead_terms[i, h])
            choices = assistant_terms[i, h]
            assistants = quicksum(choices) if choices else 0
            by_day.append(room)
            model.addCons(lead == room, name=f'responsibility_{i}_{h}')
            team = room >= assistants if data['level_eligibility'][i-1][0] else room == assistants
            model.addCons(team, name=f'team_{i}_{h}')
            tardiness.append(max(0, h - due) * room)
        performed = quicksum(by_day)
        selected.append(performed)
        model.addCons(performed <= 1, name=f'selection_{i}')
        extra = quicksum(duration_changes[i]) if duration_changes[i] else 0
        model.addCons(finish[i] == start[i] + times[i-1][0] * performed + extra, name=f'finishdef_{i}')
        model.addCons(finish[i] <= bound * performed, name=f'completion_{i}')
        tardiness.append(max(0, days + 1 - due) * (1 - performed))
    wp, wt, ws = data['objective_weights']
    objective = ((wp / n) * quicksum(selected) - (wt / (days * n)) * quicksum(tardiness)
                 - (ws / sum(map(sum, availability))) * quicksum(idle))
    model.setObjective(objective, 'maximize')
    return model


def solution_from_model(data, values) -> dict:
    n, rooms = data['num_surgeries'], data['num_rooms']
    sol = {field: [None] * n for field in SOLUTION_FIELDS}
    sol['scheduled'] = [0] * n
    for name, value in values.items():
        if name.startswith('x_') and value > 0.5:
            i, r, h, p = map(int, name.split('_')[1:])
            pos = i - 1
            if r <= rooms:
                sol['scheduled'][pos] = 1
                sol['assigned_day'][pos] = h
                sol['assigned_room'][pos] = r
                sol['start_minutes'][pos] = float(values[f's_{i}'])
            elif r - rooms != data['responsible_surgeons'][pos]:
                sol['assigned_assistant'][pos] = r - rooms
    for pos, scheduled in enumerate(sol['scheduled']):
        if scheduled and sol['assigned_assistant'][pos] is None:
            sol['assigned_assistant'][pos] = 0
    return sol


def model_from_solution(data, solution) -> dict:
    rooms = data['num_rooms']
    values, calendars = {}, {}
    for i, scheduled in enumerate(solution['scheduled'], 1):
        pos = i - 1
        begin, end = 0.0, 0.0
        if scheduled:
            h = solution['assigned_day'][pos]
            assistant = solution['assigned_assistant'][pos]
            level = data['surgeon_levels'][assistant-1] if assistant else 0
            begin = solution['start_minutes'][pos]
            end = begin + data['duration_minutes'][pos][level]
            resources = [solution['assigned_room'][pos], rooms + data['responsible_surgeons'][pos]]
            if assistant:
                resources.append(rooms + assistant)
            for r in resources:
                calendars.setdefault((r, h), []).append((begin, end, i))
        values[f's_{i}'] = begin
        values[f'f_{i}'] = end
    for r, h, cases, slots in _layout(data):
        calendar = sorted(calendars.get((r, h), []))
        end = 0.0
        for p in _ids(slots):
            if p <= len(calendar):
                begin, end, active = calendar[p-1]
            else:
                begin, active = end, 0
            slot = f'{r}_{h}_{p}'
            values[f'c_{slot}_0'] = begin
            values[f'c_{slot}_1'] = end
            for i in cases:
                values[f'x_{i}_{slot}'] = int(i == active)
    return values
