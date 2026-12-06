import random
from pyscipopt import Model, quicksum


parameter_schema = [{'name': 'num_students', 'type': 'integer', 'default': 50, 'minimum': 5, 'maximum': 400, 'role': 'size', 'description': 'Number of students attending the conference.'}]

DATA_FIELDS = {
    'num_students': 'Number of students, indexed from zero in preference-record order.',
    'num_companies': 'Number of companies, indexed from zero in Table 5 order across all company data.',
    'num_days': 'Number of conference days, numbered from 1 for Monday to 5 for Friday.',
    'sessions_per_day': 'Number of consecutive sessions per day. Session identifiers run from 1 to 20 across the week.',
    'preferences': 'preferences[i][j] is the rating in preference points given by student i to company j, from 1 best to 5 worst.',
    'available_sessions': 'available_sessions[i] lists the five distinct session identifiers available to student i in chronological order.',
    'company_lower_bounds': 'company_lower_bounds[j] is the minimum number of interviews for company j over the week.',
    'company_upper_bounds': 'company_upper_bounds[j] is the maximum number of interviews for company j over the week.',
    'company_daily_rates': 'company_daily_rates[j] is the attendance cost for company j in cost units per day.',
    'company_parallel_limits': 'company_parallel_limits[j] is the maximum number of simultaneous interviews for company j in one session.',
    'suite_weekly_rate': 'Rental cost in cost units per suite used during the week.',
    'suite_limit': 'Number of available suites, identified by integers from 1 through suite_limit.'
}

SOLUTION_FIELDS = {
    'interview_assignments': 'Sparse binary assignments as a list of [i, j, t] for scheduled interviews. All omitted entries are zero.',
    'interview_suites': 'interview_suites[a] is the one-based suite identifier for interview_assignments[a].',
    'suite_used': 'suite_used[r-1] is one if suite r hosts an interview during the week and zero otherwise.',
    'company_first_day': 'company_first_day[j] is the one-based day of the earliest interview for company j.',
    'company_last_day': 'company_last_day[j] is the one-based day of the latest interview for company j.'
}


def _coordinates(data):
    for i, slots in enumerate(data['available_sessions']):
        for j in range(data['num_companies']):
            for t in slots:
                yield i, j, t


def _encode(data, appointments, used_ids):
    values = {f'x_{i}_{j}_{t}': 0 for i, j, t in _coordinates(data)}
    days = data['num_days']
    first = [days + 1] * data['num_companies']
    last = [0] * data['num_companies']
    for i, j, t in appointments:
        values[f'x_{i}_{j}_{t}'] = 1
        d = 1 + (t - 1) // data['sessions_per_day']
        first[j] = min(first[j], d)
        last[j] = max(last[j], d)
    for r in range(1, data['suite_limit'] + 1):
        values[f'rent_{r}'] = int(r in used_ids)
    for j in range(data['num_companies']):
        for b, date in enumerate([first[j], last[j]]):
            values[f'day_{j}_{b}'] = date
            for d in range(1, days + 1):
                values[f'endpoint_{j}_{b}_{d}'] = int(date == d)
    return values


def generate_data(seed: int, profile: dict) -> dict:
    rng = random.Random(seed)
    n = int(profile['num_students'])
    base = [5, 5, 3, 10, 10, 10, 5, 10, 10, 3, 3, 3, 3, 5, 5]
    rates = [20, 20, 10, 30, 30, 30, 10, 10, 20, 5, 5, 5, 5, 10, 10]
    m = len(base)
    large = [j for j in range(m) if base[j] == 10]
    medium = [j for j in range(m) if base[j] == 5]
    small = [j for j in range(m) if base[j] == 3]
    calendar = list(range(1, 21))
    order = rng.sample(range(n), n)
    visits = [[] for _ in range(n)]
    counts = [0] * m
    for start in range(0, n, 50):
        batch = order[start:start + 50]
        sessions = rng.sample(calendar, 20)
        for offset in range(0, len(batch), 5):
            group = 4 * (offset // 10)
            times = rng.sample(sessions[group:group + 4], 3)
            first = rng.sample(large, 5)
            second = rng.sample(medium, 5)
            if (offset // 5) % 2:
                shift = rng.randint(1, 4)
                third = first[shift:] + first[:shift]
            else:
                third = rng.sample(small, 5)
            for h, i in enumerate(batch[offset:offset + 5]):
                for j, t in zip([first[h], second[h], third[h]], times):
                    visits[i].append([j, t])
                    counts[j] += 1
    lower = [min(c, max(1, (n * l + 49) // 50)) for c, l in zip(counts, base)]
    upper = [max(c, (n * 2 * l + 49) // 50) for c, l in zip(counts, base)]
    for i in rng.sample(order, n):
        if rng.random() < 0.1:
            target = rng.randint(0, 2)
            for visit in rng.sample(visits[i], len(visits[i])):
                if len(visits[i]) == target:
                    break
                j = visit[0]
                if counts[j] > lower[j]:
                    visits[i].remove(visit)
                    counts[j] -= 1
    preferences = []
    available = []
    appointments = []
    load = [0] * 21
    company_load = [[0] * 21 for _ in range(m)]
    for i, retained in enumerate(visits):
        companies = [j for j, t in retained]
        slots = [t for j, t in retained]
        if len(retained) == 3:
            planted = rng.sample([1, 1, 2], 3)
            floor = [1 if l == 10 else 2 if l == 5 else 3 for l in base]
        else:
            planted = [rng.randint(1, 3) for _ in retained]
            floor = [4] * m
        ratings = [planted[companies.index(j)] if j in companies else rng.randint(floor[j], 5) for j in range(m)]
        preferences.append(ratings)
        remaining = [t for t in calendar if t not in slots]
        available.append(sorted(slots + rng.sample(remaining, 5 - len(slots))))
        for j, t in retained:
            appointments.append([i, j, t])
            load[t] += 1
            company_load[j][t] += 1
    data = {
        'num_students': n, 'num_companies': m, 'num_days': 5, 'sessions_per_day': 4,
        'preferences': preferences, 'available_sessions': available,
        'company_lower_bounds': lower, 'company_upper_bounds': upper,
        'company_daily_rates': rates,
        'company_parallel_limits': [2] * m if n <= 50 else [max(2, max(row)) for row in company_load],
        'suite_weekly_rate': 200, 'suite_limit': 12 if n <= 50 else len(appointments)
    }
    data['feasibility_witness'] = _encode(data, appointments, range(1, max(load) + 1))
    return data


def build_model(data: dict) -> Model:
    model = Model('interviews')
    m = data['num_companies']
    days = data['num_days']
    per_day = data['sessions_per_day']
    periods = days * per_day
    at = [[[] for _ in range(periods + 1)] for _ in range(m)]
    preference_cost = []
    total = 0
    for i, slots in enumerate(data['available_sessions']):
        ratings = data['preferences'][i]
        k = min(3, sum(p <= 3 for p in ratings))
        total += k
        by_slot = [[] for _ in slots]
        student = []
        weighted = []
        for j, p in enumerate(ratings):
            pair = []
            for a, t in enumerate(slots):
                x = model.addVar(name=f'x_{i}_{j}_{t}', vtype='B', lb=0, ub=1)
                pair.append(x)
                by_slot[a].append(x)
                at[j][t].append(x)
                weighted.append(p * x)
            model.addCons(quicksum(pair) <= 1, name=f'distinct_{i}_{j}')
            student.extend(pair)
        model.addCons(quicksum(student) == k, name=f'quota_{i}')
        score = quicksum(weighted)
        model.addCons(score <= sum(sorted(ratings)[:k]) + 1, name=f'regret_{i}')
        preference_cost.append(score)
        for t, terms in zip(slots, by_slot):
            model.addCons(quicksum(terms) <= 1, name=f'studenttime_{i}_{t}')
    rents = [model.addVar(name=f'rent_{r}', vtype='B', lb=0, ub=1) for r in range(1, data['suite_limit'] + 1)]
    rented = quicksum(rents)
    model.addCons(rented <= total, name='utilization')
    for t in range(1, periods + 1):
        terms = [x for company in at for x in company[t]]
        if terms:
            model.addCons(quicksum(terms) <= rented, name=f'rooms_{t}')
    attendance_cost = []
    for j, sessions in enumerate(at):
        limit = data['company_parallel_limits'][j]
        weekly = quicksum([x for slot in sessions for x in slot])
        model.addCons(weekly >= data['company_lower_bounds'][j], name=f'minimum_{j}')
        model.addCons(weekly <= data['company_upper_bounds'][j], name=f'maximum_{j}')
        for t in range(1, periods + 1):
            if sessions[t]:
                model.addCons(quicksum(sessions[t]) <= limit, name=f'parallel_{j}_{t}')
        daily = []
        for d in range(1, days + 1):
            terms = [x for t in range((d - 1) * per_day + 1, d * per_day + 1) for x in sessions[t]]
            daily.append(quicksum(terms) if terms else None)
        dates = []
        for b in range(2):
            date = model.addVar(name=f'day_{j}_{b}', vtype='I', lb=1, ub=days)
            dates.append(date)
            ends = [model.addVar(name=f'endpoint_{j}_{b}_{d}', vtype='B', lb=0, ub=1) for d in range(1, days + 1)]
            model.addCons(quicksum(ends) == 1, name=f'select_{j}_{b}')
            model.addCons(date == quicksum([d * e for d, e in enumerate(ends, 1)]), name=f'date_{j}_{b}')
            for d, count in enumerate(daily, 1):
                end = ends[d - 1]
                if count is None:
                    model.addCons(end == 0, name=f'support_{j}_{b}_{d}')
                else:
                    model.addCons(end <= count, name=f'support_{j}_{b}_{d}')
                    window = ends[:d] if b == 0 else ends[d - 1:]
                    model.addCons(count <= per_day * limit * quicksum(window), name=f'span_{j}_{b}_{d}')
        attendance_cost.append(data['company_daily_rates'][j] * (dates[1] - dates[0] + 1))
    model.setObjective(quicksum(preference_cost) + quicksum(attendance_cost) + data['suite_weekly_rate'] * rented, 'minimize')
    return model


def solution_from_model(data, values) -> dict:
    appointments = [[i, j, t] for i, j, t in _coordinates(data) if values[f'x_{i}_{j}_{t}'] > 0.5]
    appointments.sort(key=lambda a: (a[2], a[0], a[1]))
    used = [int(values[f'rent_{r}'] > 0.5) for r in range(1, data['suite_limit'] + 1)]
    ids = [r for r, flag in enumerate(used, 1) if flag]
    companies = range(data['num_companies'])
    return {
        'interview_assignments': appointments,
        'interview_suites': [ids[a % len(ids)] for a in range(len(appointments))],
        'suite_used': used,
        'company_first_day': [int(round(values[f'day_{j}_0'])) for j in companies],
        'company_last_day': [int(round(values[f'day_{j}_1'])) for j in companies]
    }


def model_from_solution(data, solution) -> dict:
    return _encode(data, solution['interview_assignments'], set(solution['interview_suites']))
