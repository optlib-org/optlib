"""Sprint-style nurse rostering under the supplied INRC problem definition.

Exact shift coverage and the daily assignment limit are hard requirements.
The calendar, contract profiles, staffing mix, patterns and requests are
synthetic. Alternating intervals score each observed maximal run, including
leading and trailing runs, by its shortfall or excess in days. Four-week
periods are rolling groups of four complete contract weekends. Each night
origin incurs at most one recovery charge.
"""

import random
from pyscipopt import Model, quicksum


parameter_schema = {
    'nurses': {'type': 'integer', 'minimum': 2, 'maximum': 80, 'default': 10},
    'request_days': {'type': 'integer', 'minimum': 1, 'maximum': 10, 'default': 3}
}

DATA_FIELDS = {
    'nurse_ids': 'Nurse identifiers in roster row order.',
    'dates': 'Successive ISO calendar dates in roster day order.',
    'skill_ids': 'Ward skill identifiers in skill order.',
    'nurse_skills': 'Held skill identifiers for each nurse in nurse order.',
    'shift_types': 'Working duties in shift order, each with id, start and end in minutes after midnight, and required_skills as skill identifiers. Overnight duties end the next day.',
    'shift_demand': 'Number of nurses required, indexed by day then working shift type.',
    'contract_ids': 'Contract identifiers in contract order.',
    'nurse_contract': 'Governing contract identifier for each nurse in nurse order.',
    'assignment_bounds': 'Total assignment targets in shifts by contract, ordered [lower, upper], with null for an inactive target.',
    'working_day_run_bounds': 'Working-run length targets in days by contract, ordered [lower, upper], with null for an inactive target.',
    'free_day_run_bounds': 'Free-run length targets in days by contract, ordered [lower, upper], with null for an inactive target.',
    'weekend_weekdays': 'Ordered ISO weekday numbers of one weekend by contract, with Monday equal to 1.',
    'max_consecutive_working_weekends': 'Upper target in successive worked weekends by contract, or null if inactive.',
    'max_working_weekends_in_four_weeks': 'Upper target in worked weekends per rolling four-weekend period by contract, or null if inactive.',
    'complete_weekends': 'Boolean by contract enabling shortfall points for each work block within a weekend.',
    'identical_weekend_shifts': 'Boolean by contract enabling shortfall points for each shift type worked within a weekend.',
    'night_recovery_days': 'Recovery period following a night duty, in calendar days by contract, with zero disabling recovery.',
    'unwanted_patterns': 'Patterns in catalog order, each with id, weight in points per occurrence, and successive conditions of the form [ISO weekday or null, shift ID or work/free/any].',
    'contract_patterns': 'Applicable pattern identifiers by contract.',
    'contract_penalty_weights': 'Points per unit by contract then rule. The assignment, work and free keys take _lower and _upper suffixes for shifts or days below or above target. consecutive and four measure excess weekends, complete and identical measure missing days, and recovery counts triggered night origins.',
    'day_requests': 'Day preferences in request order, each with nurse ID, ISO date, preference (on/off), and weight in points if unmet.',
    'shift_requests': 'Duty preferences in request order, each with nurse ID, ISO date, shift ID, preference (on/off), and weight in points if unmet.'
}

SOLUTION_FIELDS = {
    'shift_assignment': 'Binary assignments indexed by nurse, day and working shift type in input order. An all-zero day is free.'
}


def _is_night(duty):
    return duty['start'] == 0 or duty['end'] < duty['start']


def _weekday(date):
    year, month, day = map(int, date.split('-'))
    offsets = [0, 3, 2, 5, 0, 3, 5, 1, 4, 6, 2, 4]
    year = year - int(month < 3)
    return 1 + (year + year // 4 - year // 100 + year // 400 + offsets[month - 1] + day - 1) % 7


def _weekends(weekdays, sequence):
    width = len(sequence)
    return [list(range(i, i + width)) for i in range(len(weekdays) - width + 1)
            if weekdays[i:i + width] == sequence]


def _contract(data, n):
    return data['contract_ids'].index(data['nurse_contract'][n])


def _groups(data, c, work, worked_weekends):
    groups = [work]
    if data['max_working_weekends_in_four_weeks'][c] is not None:
        groups.extend(worked_weekends[i:i + 4] for i in range(len(worked_weekends) - 3))
    return groups


def _weight(rng):
    return rng.choices([1, 2, 3], weights=[7, 2, 1], k=1)[0]


def _request(rng, nurse, date):
    return {'nurse': nurse, 'date': date, 'preference': 'off' if rng.random() < 0.7 else 'on', 'weight': _weight(rng)}


def generate_data(seed: int, profile: dict) -> dict:
    rng = random.Random(seed)
    size = int(profile['nurses'])
    request_days = int(profile['request_days'])
    nurses = [f'N{i}' for i in range(size)]
    dates = [f'2010-01-{day:02d}' for day in range(4, 32)]
    shifts = [{'id': sid, 'start': start, 'end': end, 'required_skills': ['Nurse']}
              for sid, start, end in [('E', 390, 870), ('L', 870, 1350), ('N', 1350, 390), ('D', 510, 990)]]
    night, = [duty['id'] for duty in shifts if _is_night(duty)]
    contracts = ['C0', 'C1']
    order = list(range(size))
    rng.shuffle(order)
    nurse_contract = [''] * size
    for position, n in enumerate(order):
        nurse_contract[n] = contracts[position % 2]

    roster = [[[0] * len(shifts) for date in dates] for nurse in nurses]
    demand = []
    for d, date in enumerate(dates):
        weekend = _weekday(date) >= 6
        mix = [2, 2, 2, 0] if weekend else [3, 2, 2, 1]
        fraction = rng.uniform(0.48, 0.62) if weekend else rng.uniform(0.62, 0.75)
        staff = round(size * fraction)
        denominator = sum(mix)
        numerators = [staff * part for part in mix]
        slots = [value // denominator for value in numerators]
        priority = list(range(len(shifts)))
        rng.shuffle(priority)
        priority.sort(key=lambda s: numerators[s] % denominator, reverse=True)
        for s in priority[:staff - sum(slots)]:
            slots[s] += 1
        rng.shuffle(order)
        position = 0
        for s, quantity in enumerate(slots):
            for n in order[position:position + quantity]:
                roster[n][d][s] = 1
            position += quantity
        demand.append([sum(row[d][s] for row in roster) for s in range(len(shifts))])

    early, late = shifts[0]['id'], shifts[1]['id']
    patterns = [
        {'id': 'P0', 'conditions': [[None, late], [None, early], [None, late]], 'weight': _weight(rng)},
        {'id': 'P1', 'conditions': [[5, night], [6, 'work']], 'weight': _weight(rng)}
    ]
    rules = ['assignment_lower', 'assignment_upper', 'work_lower', 'work_upper', 'free_lower', 'free_upper',
             'consecutive', 'four', 'complete', 'identical', 'recovery']
    weights = [{rule: _weight(rng) for rule in rules} for contract in contracts]
    day_requests = []
    shift_requests = []
    for nurse in nurses:
        for date in rng.sample(dates, request_days):
            day_requests.append(_request(rng, nurse, date))
        request = _request(rng, nurse, rng.choice(dates))
        request['shift'] = rng.choice(shifts)['id']
        shift_requests.append(request)
    data = {
        'nurse_ids': nurses, 'dates': dates, 'skill_ids': ['Nurse'], 'nurse_skills': [['Nurse'] for n in nurses],
        'shift_types': shifts, 'shift_demand': demand, 'contract_ids': contracts, 'nurse_contract': nurse_contract,
        'assignment_bounds': [[12, 20], [8, 16]], 'working_day_run_bounds': [[2, 5], [2, 4]],
        'free_day_run_bounds': [[2, 4], [2, 6]], 'weekend_weekdays': [[6, 7], [5, 6, 7]],
        'max_consecutive_working_weekends': [2, 2], 'max_working_weekends_in_four_weeks': [2, 2],
        'complete_weekends': [True, True], 'identical_weekend_shifts': [True, True], 'night_recovery_days': [2, 2],
        'unwanted_patterns': patterns, 'contract_patterns': [[p['id'] for p in patterns] for c in contracts],
        'contract_penalty_weights': weights, 'day_requests': day_requests, 'shift_requests': shift_requests
    }
    data['feasibility_witness'] = model_from_solution(data, {'shift_assignment': roster})
    return data


def solution_from_model(data, values) -> dict:
    return {'shift_assignment': [[[int(values[f'x_{n}_{d}_{s}'] > 0.5) for s in range(len(data['shift_types']))]
                                  for d in range(len(data['dates']))] for n in range(len(data['nurse_ids']))]}


def model_from_solution(data, solution) -> dict:
    values = {}
    weekdays = [_weekday(date) for date in data['dates']]
    for n, row in enumerate(solution['shift_assignment']):
        work = [sum(day) for day in row]
        for d, day in enumerate(row):
            for s, assigned in enumerate(day):
                values[f'x_{n}_{d}_{s}'] = int(assigned)
        for i in range(len(row)):
            for j in range(i, len(row)):
                for b in range(2):
                    values[f'run_{n}_{b}_{i}_{j}'] = 0
        i = 0
        while i < len(row):
            j = i
            while j + 1 < len(row) and work[j + 1] == work[i]:
                j += 1
            values[f'run_{n}_{int(work[i])}_{i}_{j}'] = 1
            i = j + 1
        c = _contract(data, n)
        weekends = _weekends(weekdays, data['weekend_weekdays'][c])
        worked = [int(any(work[d] for d in days)) for days in weekends]
        for h, events in enumerate(_groups(data, c, work, worked)):
            total = sum(events)
            for k in range(len(events) + 1):
                values[f'count_{n}_{h}_{k}'] = int(k == total)
    return values


def _cost(k, bounds, lower_weight, upper_weight):
    lower, upper = bounds
    shortfall = 0 if lower is None else max(0, lower - k)
    excess = 0 if upper is None else max(0, k - upper)
    return lower_weight * shortfall + upper_weight * excess


def _intervals(model, data, n, c, work, costs):
    horizon = len(work)
    weights = data['contract_penalty_weights'][c]
    run = {}
    for b, (rule, field) in enumerate([('free', 'free_day_run_bounds'), ('work', 'working_day_run_bounds')]):
        for i in range(horizon):
            for j in range(i, horizon):
                v = model.addVar(name=f'run_{n}_{b}_{i}_{j}', vtype='B', lb=0, ub=1)
                run[b, i, j] = v
                points = _cost(j - i + 1, data[field][c], weights[rule + '_lower'], weights[rule + '_upper'])
                if points:
                    costs.append(points * v)
    model.addCons(quicksum(run[b, 0, j] for b in range(2) for j in range(horizon)) == 1, name=f'start_{n}')
    model.addCons(quicksum(run[b, i, horizon - 1] for b in range(2) for i in range(horizon)) == 1, name=f'finish_{n}')
    for d in range(horizon):
        model.addCons(work[d] == quicksum(run[1, i, j] for i in range(d + 1) for j in range(d, horizon)), name=f'work_{n}_{d}')
        if d > 0:
            for b in range(2):
                outgoing = quicksum(run[b, d, j] for j in range(d, horizon))
                incoming = quicksum(run[1 - b, i, d - 1] for i in range(d))
                model.addCons(outgoing == incoming, name=f'alternate_{n}_{b}_{d}')


def _counts(model, data, n, c, work, worked, costs):
    weights = data['contract_penalty_weights'][c]
    for h, events in enumerate(_groups(data, c, work, worked)):
        choices = [model.addVar(name=f'count_{n}_{h}_{k}', vtype='B', lb=0, ub=1) for k in range(len(events) + 1)]
        model.addCons(quicksum(choices) == 1, name=f'select_{n}_{h}')
        model.addCons(quicksum(k * v for k, v in enumerate(choices)) == quicksum(events), name=f'measure_{n}_{h}')
        for k, v in enumerate(choices):
            if h == 0:
                points = _cost(k, data['assignment_bounds'][c], weights['assignment_lower'], weights['assignment_upper'])
            else:
                points = weights['four'] * max(0, k - data['max_working_weekends_in_four_weeks'][c])
            if points:
                costs.append(points * v)


def _weekend_costs(data, c, weekends, row, work, gate, costs):
    weights = data['contract_penalty_weights'][c]
    worked = []
    for days in weekends:
        width = len(days)
        worked.append(1 - gate([1 - work[d] for d in days]))
        if data['complete_weekends'][c]:
            starts = [work[days[0]]]
            for previous, current in zip(days, days[1:]):
                starts.append(gate([1 - work[previous], work[current]]))
            costs.append(weights['complete'] * (width * quicksum(starts) - quicksum(work[d] for d in days)))
        if data['identical_weekend_shifts'][c]:
            for s in range(len(data['shift_types'])):
                assignments = [row[d][s] for d in days]
                used = 1 - gate([1 - v for v in assignments])
                costs.append(weights['identical'] * (width * used - quicksum(assignments)))
    cap = data['max_consecutive_working_weekends'][c]
    if cap is not None:
        for i in range(len(worked) - cap):
            costs.append(weights['consecutive'] * gate(worked[i:i + cap + 1]))
    return worked


def _pattern_costs(pattern, weekdays, shift_index, row, work, gate, costs):
    conditions = pattern['conditions']
    for start in range(len(row) - len(conditions) + 1):
        literals = []
        for offset, (weekday, condition) in enumerate(conditions):
            d = start + offset
            if weekday is not None and weekdays[d] != weekday:
                break
            if condition == 'work':
                literals.append(work[d])
            elif condition == 'free':
                literals.append(1 - work[d])
            elif condition != 'any':
                literals.append(row[d][shift_index[condition]])
        else:
            costs.append(pattern['weight'] * (gate(literals) if literals else 1))


def build_model(data: dict) -> Model:
    model = Model('Ward')
    nurses = data['nurse_ids']
    dates = data['dates']
    shifts = data['shift_types']
    weekdays = [_weekday(date) for date in dates]
    night_types = [s for s, duty in enumerate(shifts) if _is_night(duty)]
    shift_index = {duty['id']: s for s, duty in enumerate(shifts)}
    patterns = {p['id']: p for p in data['unwanted_patterns']}
    x = []
    costs = []
    for n in range(len(nurses)):
        c = _contract(data, n)
        row = [[model.addVar(name=f'x_{n}_{d}_{s}', vtype='B', lb=0, ub=int(data['shift_demand'][d][s] > 0))
                for s in range(len(shifts))] for d in range(len(dates))]
        x.append(row)
        work = [quicksum(day) for day in row]
        for d, assigned in enumerate(work):
            model.addCons(assigned <= 1, name=f'daily_{n}_{d}')
        _intervals(model, data, n, c, work, costs)

        next_gate = 0

        def gate(literals):
            nonlocal next_gate
            g = next_gate
            next_gate += 1
            v = model.addVar(name=f'z_{n}_{g}', vtype='C', lb=0, ub=1)
            for l, literal in enumerate(literals):
                model.addCons(v <= literal, name=f'literal_{n}_{g}_{l}')
            model.addCons(v >= quicksum(literals) - (len(literals) - 1), name=f'match_{n}_{g}')
            return v

        weekends = _weekends(weekdays, data['weekend_weekdays'][c])
        worked = _weekend_costs(data, c, weekends, row, work, gate, costs)
        _counts(model, data, n, c, work, worked, costs)
        recovery = data['night_recovery_days'][c]
        if recovery and night_types:
            night = [quicksum(day[s] for s in night_types) for day in row]
            for d in range(len(dates) - 1):
                following = range(d + 1, min(len(dates), d + recovery + 1))
                recovered = gate([1 - work[t] + night[t] for t in following])
                costs.append(data['contract_penalty_weights'][c]['recovery'] * gate([night[d], 1 - recovered]))
        for pid in data['contract_patterns'][c]:
            _pattern_costs(patterns[pid], weekdays, shift_index, row, work, gate, costs)

    for d, demands in enumerate(data['shift_demand']):
        for s, quantity in enumerate(demands):
            model.addCons(quicksum(row[d][s] for row in x) == quantity, name=f'cover_{d}_{s}')
    nurse_index = {nurse: n for n, nurse in enumerate(nurses)}
    date_index = {date: d for d, date in enumerate(dates)}
    for field in ['day_requests', 'shift_requests']:
        for request in data[field]:
            day = x[nurse_index[request['nurse']]][date_index[request['date']]]
            event = quicksum(day) if field == 'day_requests' else day[shift_index[request['shift']]]
            costs.append(request['weight'] * (1 - event if request['preference'] == 'on' else event))
    model.setObjective(quicksum(costs), 'minimize')
    return model
