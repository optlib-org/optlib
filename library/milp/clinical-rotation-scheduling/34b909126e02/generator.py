import random
from collections import Counter, defaultdict
from pyscipopt import Model, quicksum


parameter_schema = [
    {'name': 'num_students', 'type': 'integer', 'default': 10, 'minimum': 2, 'maximum': 350, 'role': 'size', 'description': 'Students in the cohort.'},
    {'name': 'num_hospitals', 'type': 'integer', 'default': 5, 'minimum': 5, 'maximum': 40, 'role': 'size', 'description': 'Affiliated teaching hospitals.'},
    {'name': 'study_cell', 'type': 'integer', 'default': 1, 'minimum': 0, 'maximum': 53, 'role': 'other', 'description': 'Zero-based study cell ordered by rotation count, singleton-region share, fixed-cost share and idle limit, with idle limit varying fastest.'}
]

DATA_FIELDS = {
    'num_students': 'Number of students, with IDs 1 through num_students.',
    'num_rotations': 'Number of required rotations, with IDs 1 through num_rotations.',
    'num_hospitals': 'Number of affiliated hospitals, with IDs 1 through num_hospitals.',
    'num_weeks': 'Planning horizon in weeks, numbered from 1.',
    'eligibility_weeks': 'Entry i-1 is the earliest eligible start week for student i, inclusive.',
    'rotation_lengths': 'Entry j-1 is the duration of rotation j in consecutive whole weeks.',
    'hospital_rotations': 'Entry k-1 lists the rotation IDs offered by hospital k.',
    'start_capacities': 'Each [j,k,t,seats] gives admission seats for rotation j at hospital k in start week t. Missing triples have zero seats.',
    'fixed_cost_hospitals': 'Sorted IDs of hospitals charging annual contract fees. Other hospitals charge placement fees only.',
    'max_contract_years': 'Each [k,years] gives the number of individually purchasable contract years at fixed-cost hospital k, numbered from 1.',
    'contract_year_by_week': 'Each [k,years_by_week] gives fixed-cost hospital k and its contract year ID at position t-1 for a start in week t.',
    'annual_contract_fees': 'Each [k,fee] gives the price in dollars of one active contract year at fixed-cost hospital k.',
    'per_student_fees': 'Each [j,k,fee] gives the price in dollars for one student taking offered rotation j at hospital k.',
    'hospital_regions': 'Entry k-1 is the geographic region ID of hospital k. Equal IDs denote the same region.',
    'max_region_relocations': 'Maximum changes of geographic region per student, in moves.',
    'min_single_region_percent': 'Minimum percentage of all students completing every rotation in one geographic region.',
    'max_idle_weeks': 'Maximum unoccupied weeks between consecutive rotations of one student.',
    'teaching_profiles': 'Entry k-1 describes hospital k. full_service_witness_site is a 0/1 indicator, intake_order lists its planted rotation order if any, weekly_rate is dollars per teaching week, and intakes lists [rotation ID,cadence in weeks,zero-based phase from week 1,seats per regular intake]. Fixed sites also have fixed_fee_fraction of the standard placement price and fiscal_offset in weeks.'
}

SOLUTION_FIELDS = {
    'rotation_starts': 'Selected [i,j,k,t] records for student i starting rotation j at hospital k in week t. Omitted starts have value zero.',
    'active_contract_years': 'Selected [k,u] records for purchased contract year u at fixed-cost hospital k, including unused purchases. Omitted years have value zero.'
}


def _ids(n):
    return range(1, n + 1)


def _name(family, *indices):
    return '_'.join([family] + [str(v) for v in indices])


def _slots(data):
    lengths = data['rotation_lengths']
    offered = data['hospital_rotations']
    return [[j, k, t, c] for j, k, t, c in data['start_capacities']
            if c > 0 and j in offered[k - 1] and 1 <= t <= data['num_weeks'] - lengths[j - 1] + 1]


def _eligible_slots(slots, earliest):
    for index, (j, k, t, seats) in enumerate(slots):
        if t >= earliest:
            yield index, j, k, t


def _years(data):
    for k, count in data['max_contract_years']:
        for u in _ids(count):
            yield k, u


def _department_seats(rng, j, k, last, loads, regional_dates, cadence, phase, team, target):
    seats = [loads[_name('slot', j, k, t)] for t in _ids(last)]
    for t in regional_dates:
        seats[t - 1] = min(4, seats[t - 1] + team)
    available = [t for t in range(1 + phase, last + 1, cadence) if seats[t - 1] == 0]
    sessions = max(2, (target - sum(seats) + team - 1) // team)
    for t in rng.sample(available, min(sessions, len(available))):
        seats[t - 1] = team
    return [[j, k, t, count] for t, count in enumerate(seats, 1) if count]


def generate_data(seed: int, profile: dict) -> dict:
    rng = random.Random(seed)
    students = int(profile['num_students'])
    hospitals = int(profile['num_hospitals'])
    cell = int(profile['study_cell'])
    rotations = [3, 5][cell // 27]
    unique_percent = [20, 40, 60][cell // 9 % 3]
    fixed_percent = [25, 50, 75][cell // 3 % 3]
    idle = [3, 5, 7][cell % 3]
    horizon = 52
    rotation_ids = _ids(rotations)
    hospital_ids = _ids(hospitals)
    lengths = [rng.choice([3, 5, 7]) for j in rotation_ids]
    last_intake = horizon + 1 - sum(lengths)

    fixed = sorted(rng.sample(hospital_ids, (hospitals * fixed_percent + 50) // 100))
    shuffled = rng.sample(hospital_ids, hospitals)
    singleton_count = (hospitals * unique_percent + 50) // 100
    regions = [0] * hospitals
    lead = [0] * hospitals
    programs = []
    pos = 0
    while pos < hospitals:
        size = 1 if pos < singleton_count else (3 if hospitals - pos == 3 else 2)
        order = rng.sample(rotation_ids, rotations)
        middle = last_intake // 2
        arrivals = [rng.randint(1, middle), rng.randint(middle + 1, last_intake)]
        offsets = [0] * rotations
        elapsed = 0
        for j in order:
            offsets[j - 1] = elapsed
            elapsed += lengths[j - 1]
        programs.append([order, arrivals, offsets, size])
        for rank, k in enumerate(shuffled[pos:pos + size]):
            regions[k - 1] = len(programs)
            lead[k - 1] = order[rank % rotations]
        pos += size

    variable = [k for k in hospital_ids if k not in fixed]
    sites = rng.sample(variable, min(students, len(variable)))
    site_capacity = 4 * last_intake
    needed = (students + site_capacity - 1) // site_capacity
    sites.extend(rng.sample(fixed, max(0, needed - len(sites))))
    orders = [[] for k in hospital_ids]
    student_ids = rng.sample(_ids(students), students)
    eligibility = [0] * students
    starts = []
    loads = Counter()
    base, remainder = divmod(students, len(sites))
    for rank, k in enumerate(sites):
        order = rng.sample(rotation_ids, rotations)
        orders[k - 1] = order
        count = base + int(rank < remainder)
        window = min(last_intake, max(18, (count + 3) // 4))
        for seat in rng.sample(range(4 * window), count):
            i = student_ids.pop()
            t = 1 + seat // 4
            exam = min(13, t)
            eligibility[i - 1] = rng.randint(max(1, exam - 4), exam)
            for j in order:
                starts.append([i, j, k, t])
                loads[_name('slot', j, k, t)] += 1
                t += lengths[j - 1]

    offerings = []
    providers = [0] * rotations
    for k in hospital_ids:
        size = programs[regions[k - 1] - 1][3]
        offered = list(rotation_ids)
        if not orders[k - 1] and size > 1 and rng.randrange(4) != 0:
            offered.remove(rng.choice([j for j in offered if j != lead[k - 1]]))
        offerings.append(offered)
        for j in offered:
            providers[j - 1] += 1

    capacities = []
    max_years = []
    calendars = []
    annual_fees = []
    placement_fees = []
    teaching = []
    active = []
    for k in hospital_ids:
        order, arrivals, offsets, size = programs[regions[k - 1] - 1]
        rate = rng.randint(190, 270)
        intakes = []
        departments = []
        attributes = {'full_service_witness_site': int(bool(orders[k - 1])),
                      'intake_order': orders[k - 1], 'weekly_rate': rate, 'intakes': intakes,
                      'lead_rotation_id': lead[k - 1], 'regional_rotation_order': order,
                      'regional_orientation_weeks': arrivals, 'departments': departments}
        teaching.append(attributes)
        tenths = 10
        if k in fixed:
            offset = rng.randrange(52)
            tenths = rng.choice([3, 4, 5])
            attributes['fiscal_offset'] = offset
            attributes['fixed_fee_fraction'] = tenths / 10
            calendar = [1 + (t - 1 + offset) // 52 for t in _ids(horizon)]
            calendars.append([k, calendar])
            max_years.append([k, calendar[-1]])
            used = sorted({calendar[t - 1] for i, j, site, t in starts if site == k})
            active.extend([k, u] for u in used)

        bundle_price = 0
        for j in offerings[k - 1]:
            length = lengths[j - 1]
            percent = rng.randint(55, 75) if j == lead[k - 1] else rng.randint(95, 130)
            price = ((rate * percent + 50) // 100) * length
            bundle_price += price
            placement_fees.append([j, k, price * tenths / 10])
            providers_j = providers[j - 1]
            team = 1 + min(3, students // (6 * providers_j))
            budget_percent = rng.randint(190, 260)
            denominator = 100 * providers_j
            target = (students * budget_percent + denominator - 1) // denominator
            cadence = rng.choice([3, 4, 5, 6])
            phase = rng.randrange(cadence)
            intakes.append([j, cadence, phase, team])
            departments.append({'rotation_id': j, 'weekly_rate_percent': percent,
                                'seat_target_percent_of_mean_enrollment': budget_percent})
            regional_dates = [t + offsets[j - 1] for t in arrivals]
            capacities.extend(_department_seats(rng, j, k, horizon + 1 - length, loads,
                                                 regional_dates, cadence, phase, team, target))
        if k in fixed:
            volume_percent = rng.randint(65, 105)
            attributes['retainer_volume_percent_of_mean_cohort_per_hospital'] = volume_percent
            volume = max(1, students * volume_percent / (100 * hospitals))
            annual_fees.append([k, round(bundle_price * (10 - tenths) * volume / 10)])

    data = {'num_students': students, 'num_rotations': rotations, 'num_hospitals': hospitals,
            'num_weeks': horizon, 'eligibility_weeks': eligibility, 'rotation_lengths': lengths,
            'hospital_rotations': offerings, 'start_capacities': capacities, 'fixed_cost_hospitals': fixed,
            'max_contract_years': max_years, 'contract_year_by_week': calendars,
            'annual_contract_fees': annual_fees, 'per_student_fees': placement_fees,
            'hospital_regions': regions, 'max_region_relocations': 1, 'min_single_region_percent': 75,
            'max_idle_weeks': idle, 'teaching_profiles': teaching}
    data['feasibility_witness'] = model_from_solution(data, {'rotation_starts': starts, 'active_contract_years': active})
    return data


def build_model(data: dict) -> Model:
    model = Model('ClinicalRotations')
    rotations = _ids(data['num_rotations'])
    horizon = data['num_weeks']
    weeks = _ids(horizon)
    lengths = data['rotation_lengths']
    regions = sorted(set(data['hospital_regions']))
    calendar = dict(data['contract_year_by_week'])
    annual = dict(data['annual_contract_fees'])
    fees = {(j, k): fee for j, k, fee in data['per_student_fees']}
    slots = _slots(data)
    admissions = [[] for slot in slots]
    z = {(k, u): model.addVar(name=_name('z', k, u), vtype='B', lb=0, ub=1) for k, u in _years(data)}
    costs = [annual[k] * var for (k, u), var in z.items()]
    movers = []
    for i, earliest in enumerate(data['eligibility_weeks'], 1):
        by_date = defaultdict(list)
        by_site = defaultdict(list)
        by_region = defaultdict(list)
        for index, j, k, t in _eligible_slots(slots, earliest):
            x = model.addVar(name=_name('x', i, j, k, t), vtype='B', lb=0, ub=1)
            admissions[index].append(x)
            by_date[j, t].append(x)
            by_site[j, k].append(x)
            by_region[data['hospital_regions'][k - 1], t].append(x)
        start = {key: quicksum(terms) for key, terms in by_date.items()}
        final = {j: model.addVar(name=_name('f', i, j), vtype='C', lb=0, ub=1) for j in rotations}
        model.addCons(quicksum(final.values()) == 1, name=_name('final', i))
        for j in rotations:
            terms = [start[j, t] for t in weeks if (j, t) in start]
            if terms:
                model.addCons(quicksum(terms) == 1, name=_name('completion', i, j))
            else:
                model.addCons(final[j] <= -1, name=_name('completion', i, j))
        occupied = defaultdict(list)
        for (j, t), activity in start.items():
            end = t + lengths[j - 1]
            for w in range(t, end):
                occupied[w].append(activity)
            last = min(horizon, end + data['max_idle_weeks'])
            following = [start[h, s] for h in rotations if h != j
                         for s in range(end, last + 1) if (h, s) in start]
            rhs = final[j] + quicksum(following) if following else final[j]
            model.addCons(activity <= rhs, name=_name('successor', i, j, t))
        for w, terms in occupied.items():
            model.addCons(quicksum(terms) <= 1, name=_name('occupancy', i, w))

        move = model.addVar(name=_name('m', i), vtype='B', lb=0, ub=1)
        movers.append(move)
        locations = defaultdict(list)
        entry_totals = []
        for r in regions:
            previous = 0
            entries = []
            for t in weeks:
                p = model.addVar(name=_name('p', i, r, t), vtype='C', lb=0, ub=1)
                d = model.addVar(name=_name('d', i, r, t), vtype='C', lb=0, ub=1)
                locations[t].append(p)
                entries.append(d)
                terms = by_region.get((r, t))
                if terms:
                    model.addCons(quicksum(terms) <= p, name=_name('presence', i, r, t))
                model.addCons(d >= p - previous, name=_name('entry', i, r, t))
                previous = p
            total = quicksum(entries)
            model.addCons(total <= 1, name=_name('noreturn', i, r))
            entry_totals.append(total)
        for t, terms in locations.items():
            model.addCons(quicksum(terms) <= 1, name=_name('location', i, t))
        model.addCons(quicksum(entry_totals) <= 1 + data['max_region_relocations'] * move, name=_name('relocations', i))
        for k in data['fixed_cost_hospitals']:
            offered = sorted(data['hospital_rotations'][k - 1])
            for j in offered[1:]:
                anchor = by_site.get((offered[0], k), [])
                other = by_site.get((j, k), [])
                if anchor or other:
                    left = quicksum(other) if other else 0
                    right = quicksum(anchor) if anchor else 0
                    model.addCons(left == right, name=_name('bundle', i, k, j))

    students = data['num_students']
    required = (students * data['min_single_region_percent'] + 99) // 100
    model.addCons(quicksum(movers) <= students - required, name='cohort')
    for (j, k, t, seats), terms in zip(slots, admissions):
        if terms:
            count = quicksum(terms)
            limit = seats * z[k, calendar[k][t - 1]] if k in calendar else seats
            model.addCons(count <= limit, name=_name('capacity', j, k, t))
            costs.append(fees[j, k] * count)
    model.setObjective(quicksum(costs), 'minimize')
    return model


def solution_from_model(data, values) -> dict:
    slots = _slots(data)
    starts = []
    for i, earliest in enumerate(data['eligibility_weeks'], 1):
        for index, j, k, t in _eligible_slots(slots, earliest):
            if values[_name('x', i, j, k, t)] > 0.5:
                starts.append([i, j, k, t])
    starts.sort(key=lambda row: (row[0], row[3]))
    active = [[k, u] for k, u in _years(data) if values[_name('z', k, u)] > 0.5]
    return {'rotation_starts': starts, 'active_contract_years': active}


def model_from_solution(data, solution) -> dict:
    slots = _slots(data)
    values = {_name('z', k, u): 0 for k, u in _years(data)}
    visited = [set() for i in _ids(data['num_students'])]
    for i, earliest in enumerate(data['eligibility_weeks'], 1):
        for index, j, k, t in _eligible_slots(slots, earliest):
            values[_name('x', i, j, k, t)] = 0
    for i, j, k, t in solution['rotation_starts']:
        key = _name('x', i, j, k, t)
        if key not in values:
            raise ValueError('Selected start is unavailable.')
        values[key] = 1
        visited[i - 1].add(data['hospital_regions'][k - 1])
    for k, u in solution['active_contract_years']:
        key = _name('z', k, u)
        if key not in values:
            raise ValueError('Unknown hospital contract year.')
        values[key] = 1
    for i, regions in enumerate(visited, 1):
        values[_name('m', i)] = int(len(regions) > 1)
    return values
