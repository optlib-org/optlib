import math
import random
from pyscipopt import Model, quicksum


parameter_schema = [
    {'name': 'steam_units', 'type': 'integer', 'default': 4, 'minimum': 4, 'maximum': 32, 'role': 'size', 'description': 'Total independently committable machines across the four steam stations.'},
    {'name': 'reserve_fraction', 'type': 'number', 'default': 0.03, 'minimum': 0.01, 'maximum': 0.04, 'role': 'difficulty', 'description': 'Fraction of hourly net load required as spinning reserve.'}
]

DATA_FIELDS = {
    'num_hours': 'Number of consecutive one-hour periods, starting at t=0.',
    'num_generators': 'Number of independently committable generators indexed by i.',
    'num_transactions': 'Number of fixed-price purchase offers indexed by j.',
    'resources': 'Ordered generator, purchase and prescheduled records with identifier, type, technology, parent_station, capacity_mw and zero-based index within type. hourly_field identifies each prescheduled MW series.',
    'gross_load_mw': 'System demand before prescheduled supply in MW by hour t.',
    'pond_hydro': 'Prescheduled peak-shaving pond-hydro output in MW by hour t.',
    'qf': 'Prescheduled qualified-facility contract output in MW by hour t.',
    'nuclear_plants': 'Prescheduled base-load nuclear output in MW by hour t.',
    'run_of_river_hydro': 'Prescheduled run-of-river output in MW by hour t.',
    'coal_steam_mw': 'Prescheduled base-load coal-steam output in MW by hour t.',
    'net_load_mw': 'Gross demand less all five prescheduled outputs in MW by hour t.',
    'spinning_reserve_requirement_mw': 'Residual spinning reserve obligation in MW by hour t.',
    'minimum_output_mw': 'Minimum online generation in MW by generator i.',
    'maximum_output_mw': 'Maximum online generation in MW by generator i.',
    'spinning_capacity_mw': 'Maximum online spinning reserve in MW by generator i.',
    'minimum_up_hours': 'Minimum duration of an online spell in whole hours by generator i.',
    'minimum_down_hours': 'Minimum duration of an offline spell in whole hours by generator i.',
    'ramp_up_mw_per_hour': 'Maximum upward output change in MW per hour by generator i.',
    'ramp_down_mw_per_hour': 'Maximum downward output change in MW per hour by generator i.',
    'initial_hours_in_state': 'Elapsed whole hours immediately before t=0 by generator i, positive for online and negative for offline.',
    'initial_output_mw': 'Output immediately before t=0 in MW by generator i.',
    'operating_cost_curve': 'By generator i, fixed_initial_cost is dollars per online hour at minimum output, breakpoints_mw lists the four ascending output endpoints in MW, and slopes_per_mwh lists the three successive rates in dollars per MWh.',
    'startup_cost': 'Dollars per offline-to-online transition by generator i.',
    'shutdown_cost': 'Dollars per online-to-offline transition by generator i.',
    'ramp_up_cost': 'Dollars per MW of output increase by generator i.',
    'ramp_down_cost': 'Dollars per MW of output decrease by generator i.',
    'transaction_capacity_mw': 'Maximum available purchase in MW by offer j.',
    'transaction_price_per_mwh': 'Fixed purchase price in dollars per MWh by offer j.',
    'daily_load_factors': 'Dimensionless sampled load-shape amplitude by day d, Monday through Sunday.',
    'peak_hours': 'Sampled peak hour within each day d, measured from midnight, Monday through Sunday.'
}

SOLUTION_FIELDS = {
    'online': 'Binary commitment by generator i and hour t, with one indicating online.',
    'generation_mw': 'Dispatched output in MW by generator i and hour t.',
    'purchases_mw': 'Power purchased in MW by offer j and hour t.',
    'spinning_reserve_mw': 'Spinning capacity held available in MW by generator i and hour t.'
}


def _weekly_load(amplitudes, peaks):
    low, high = min(amplitudes), max(amplitudes)
    troughs, spans, shape = [], [], []
    for day, (amp, peak) in enumerate(zip(amplitudes, peaks)):
        trough = 4990 + round(300 * (amp - low) / (high - low))
        ceiling = 4990 + 4759 * (amp / high)
        knots = [(0, 0.14), (3, 0), (6, 0.12), (8, 0.72 if day < 5 else 0.48),
                 (11, 0.47), (13, 0.33), (peak - 2, 0.76), (peak, 1),
                 (peak + 2, 0.72), (23, 0.20)]
        for (start, left), (end, right) in zip(knots, knots[1:]):
            shape.extend(left + (right - left) * (h - start) / (end - start)
                         for h in range(start, end))
        shape.append(knots[-1][1])
        troughs.extend([trough] * 24)
        spans.extend([ceiling - trough] * 24)
    target = 1178861
    left, right = 1 / 32, 32
    for step in range(48):
        power = (left + right) / 2
        energy = sum(troughs) + sum(span * x ** power for span, x in zip(spans, shape))
        if energy > target:
            left = power
        else:
            right = power
    power = (left + right) / 2
    exact = [base + span * x ** power for base, span, x in zip(troughs, spans, shape)]
    load = [math.floor(x) for x in exact]
    order = sorted(range(len(load)), key=lambda t: (-(exact[t] - load[t]), t))
    for t in order[:target - sum(load)]:
        load[t] += 1
    return load


def _resource(identifier, kind, technology, parent, capacity, index):
    return {'identifier': identifier, 'type': kind, 'technology': technology,
            'parent_station': parent, 'capacity_mw': capacity, 'index': index}


def _add_fleet(d, steam, rng):
    # Published ratings and durations, then synthetic fuel, overhead and ramp ranges.
    parents = [
        ('Stm1', 750, 50, 15000, 24, 48, 10, 14, 5, 3, 140, 230),
        ('Stm5', 330, 50, 15000, 6, 3, 11, 16, 10, 7, 65, 100),
        ('Stm6', 330, 50, 15000, 6, 3, 14, 19, 8, 4.4, 75, 125),
        ('Stm7', 340, 85, 15000, 6, 3, 16, 22, 7.5, 3.5, 90, 145),
        ('CTs', 1000, 0, 0, 1, 1, 25, 31, 3.7, 1.5, 650, 1000)]
    for i in range(steam + 1):
        turbine = i == steam
        station = 4 if turbine else i % 4
        name, cap, minimum, startup, up, down, vlow, vhigh, heavy, light, slow, fast = parents[station]
        count = 1 if turbine else len(range(station, steam, 4))
        local = 0 if turbine else i // 4
        share = (1 + 0.02 * local) / sum(1 + 0.02 * k for k in range(count))
        lo, hi = minimum * share, cap * share
        span = hi - lo
        identifier = name if count == 1 else f'{name}_{local + 1}'
        technology = 'combustion turbine' if turbine else 'gas steam'
        d['resources'].append(_resource(identifier, 'generator', technology, name, hi, i))
        first = rng.uniform(vlow, vhigh)
        design = (first - vlow) / (vhigh - vlow)
        second = first + rng.uniform(2.5, 6.5)
        third = second + rng.uniform(4.5, 10)
        points = [lo, rng.uniform(lo + 0.23 * span, lo + 0.43 * span),
                  rng.uniform(lo + 0.60 * span, lo + 0.79 * span), hi]
        overhead = heavy + design * (light - heavy)
        d['operating_cost_curve'].append({'fixed_initial_cost': first * lo + overhead * hi,
            'breakpoints_mw': points, 'slopes_per_mwh': [first, second, third]})
        d['minimum_output_mw'].append(lo)
        d['maximum_output_mw'].append(hi)
        d['minimum_up_hours'].append(up)
        d['minimum_down_hours'].append(down)
        d['startup_cost'].append(startup * share)
        d['shutdown_cost'].append(0.1 * startup * share)
        spin_fraction = 0.18 + 0.12 * design if turbine else 0.08 + 0.10 * design
        d['spinning_capacity_mw'].append(spin_fraction * span)
        ramp = share * (slow + design * (fast - slow))
        d['ramp_up_mw_per_hour'].append(ramp)
        d['ramp_down_mw_per_hour'].append(ramp)
        d['ramp_up_cost'].append(rng.uniform(0.5, 4) if turbine else rng.uniform(4, 11))
        d['ramp_down_cost'].append(rng.uniform(0.25, 2) if turbine else rng.uniform(2, 8))


def _plant_week(d, steam):
    n, hours = d['num_generators'], d['num_hours']
    net = d['net_load_mw']
    online = [[1] * hours for i in range(n)]
    for i in range(steam):
        station, local = i % 4, i // 4
        if station == 0:
            continue
        for day in range(7):
            start = 24 * day + (station - 1 + local + day) % 3
            duration = 4 + (station + local + day) % 3
            if max(net[start:start + duration]) <= 1800:
                online[i][start:start + duration] = [0] * duration
    lo, hi = d['minimum_output_mw'], d['maximum_output_mw']
    capacities = d['transaction_capacity_mw']
    generation = [[0.0] * hours for i in range(n)]
    reserve = [[0.0] * hours for i in range(n)]
    purchases = [[], []]
    for t, load in enumerate(net):
        active = [i for i in range(n) if online[i][t]]
        minimum = sum(lo[i] for i in active)
        span = sum(hi[i] - lo[i] for i in active)
        bought = min(sum(capacities), load - minimum)
        first = min(capacities[0], bought)
        purchases[0].append(first)
        purchases[1].append(bought - first)
        for i in active:
            share = (hi[i] - lo[i]) / span
            generation[i][t] = lo[i] + share * (load - bought - minimum)
            reserve[i][t] = share * d['spinning_reserve_requirement_mw'][t]
    for i, output in enumerate(generation):
        d['initial_hours_in_state'].append(d['minimum_up_hours'][i] if online[i][0] else -1)
        d['initial_output_mw'].append(output[0])
        changes = [current - previous for previous, current in zip(output, output[1:])]
        d['ramp_up_mw_per_hour'][i] = max(d['ramp_up_mw_per_hour'][i], max(changes))
        d['ramp_down_mw_per_hour'][i] = max(d['ramp_down_mw_per_hour'][i], -min(changes))
    schedule = {'online': online, 'generation_mw': generation,
                'purchases_mw': purchases, 'spinning_reserve_mw': reserve}
    d['feasibility_witness'] = model_from_solution(d, schedule)


def generate_data(seed: int, profile: dict) -> dict:
    steam = int(profile['steam_units'])
    fraction = float(profile['reserve_fraction'])
    rng = random.Random(seed)
    d = {key: [] for key in DATA_FIELDS}
    d.update(num_hours=168, num_generators=steam + 1, num_transactions=2,
             transaction_capacity_mw=[500, 500], transaction_price_per_mwh=[17.5, 30])
    d['daily_load_factors'] = [rng.uniform(0.72, 1) if day < 5 else rng.uniform(0.48, 0.70) for day in range(7)]
    d['peak_hours'] = [rng.randint(16, 19) for day in range(7)]
    gross = _weekly_load(d['daily_load_factors'], d['peak_hours'])
    d['gross_load_mw'] = gross
    _add_fleet(d, steam, rng)
    for j, name in enumerate(['Econ01', 'Econ02']):
        d['resources'].append(_resource(name, 'purchase', 'fixed-price transaction', name, d['transaction_capacity_mw'][j], j))
    fixed = [('Pond Hydro', 'pond_hydro', 1500), ('QF', 'qf', 1000),
             ('Nuke', 'nuclear_plants', 2000), ('ROR Hydro', 'run_of_river_hydro', 900),
             ('Col-Stm', 'coal_steam_mw', 1000)]
    river = rng.randint(650, 735)
    shave_fraction = 0.65 - 0.10 * (river - 650) / 85
    for index, (name, field, capacity) in enumerate(fixed):
        record = _resource(name, 'prescheduled', field, name, capacity, index)
        record['hourly_field'] = field
        d['resources'].append(record)
        if field == 'pond_hydro':
            for start in range(0, 168, 24):
                daily = gross[start:start + 24]
                threshold = min(daily) + shave_fraction * (max(daily) - min(daily))
                d[field].extend(min(capacity, max(0, load - threshold)) for load in daily)
        else:
            d[field] = [river if field == 'run_of_river_hydro' else capacity] * 168
    d['net_load_mw'] = [load - sum(d[field][t] for _, field, _cap in fixed) for t, load in enumerate(gross)]
    d['spinning_reserve_requirement_mw'] = [fraction * load for load in d['net_load_mw']]
    _plant_week(d, steam)
    return d


def _cost_lines(curve):
    points = curve['breakpoints_mw']
    cost = curve['fixed_initial_cost']
    lines = []
    for k, slope in enumerate(curve['slopes_per_mwh']):
        lines.append((slope, cost - slope * points[k]))
        cost = cost + slope * (points[k + 1] - points[k])
    return lines, cost


def _variables(model, family, index, hours, upper, kind='C'):
    return [model.addVar(name=f'{family}_{index}_{t}', vtype=kind, lb=0, ub=upper) for t in hours]


def build_model(data: dict) -> Model:
    d = data
    model = Model('CaliforniaWeek')
    hours = range(d['num_hours'])
    energy = [[] for t in hours]
    reserves = [[] for t in hours]
    costs = []
    for i in range(d['num_generators']):
        lo, hi = d['minimum_output_mw'][i], d['maximum_output_mw'][i]
        spin = d['spinning_capacity_mw'][i]
        up, down = d['minimum_up_hours'][i], d['minimum_down_hours'][i]
        rise, fall = d['ramp_up_mw_per_hour'][i], d['ramp_down_mw_per_hour'][i]
        ku, kd = d['ramp_up_cost'][i], d['ramp_down_cost'][i]
        elapsed = d['initial_hours_in_state'][i]
        initial = int(elapsed > 0)
        carry = max(0, (up if initial else down) - abs(elapsed))
        lines, max_cost = _cost_lines(d['operating_cost_curve'][i])
        u = _variables(model, 'u', i, hours, 1, 'B')
        s = _variables(model, 's', i, hours, 1, 'B')
        h = _variables(model, 'h', i, hours, 1, 'B')
        p = _variables(model, 'p', i, hours, hi)
        r = _variables(model, 'r', i, hours, spin)
        c = _variables(model, 'c', i, hours, max_cost)
        a = _variables(model, 'a', i, hours, max(ku * rise, kd * fall))
        for t in hours:
            suffix = f'_{i}_{t}'
            prev_u = u[t - 1] if t else initial
            prev_p = p[t - 1] if t else d['initial_output_mw'][i]
            model.addCons(p[t] >= lo * u[t], name='minimum' + suffix)
            model.addCons(p[t] + r[t] <= hi * u[t], name='headroom' + suffix)
            model.addCons(r[t] <= spin * u[t], name='spinning' + suffix)
            model.addCons(u[t] - prev_u == s[t] - h[t], name='transition' + suffix)
            model.addCons(quicksum(s[max(0, t - up + 1):t + 1]) <= u[t], name='uptime' + suffix)
            model.addCons(quicksum(h[max(0, t - down + 1):t + 1]) <= 1 - u[t], name='downtime' + suffix)
            if t < carry:
                model.addCons(u[t] == initial, name='carry' + suffix)
            model.addCons(p[t] - prev_p <= rise, name='rise' + suffix)
            model.addCons(prev_p - p[t] <= fall, name='fall' + suffix)
            model.addCons(a[t] >= ku * (p[t] - prev_p), name='upcost' + suffix)
            model.addCons(a[t] >= kd * (prev_p - p[t]), name='downcost' + suffix)
            for k, (slope, intercept) in enumerate(lines):
                model.addCons(c[t] >= slope * p[t] + intercept * u[t], name=f'operating_{i}_{t}_{k}')
            energy[t].append(p[t])
            reserves[t].append(r[t])
            costs.append(c[t] + a[t] + d['startup_cost'][i] * s[t] + d['shutdown_cost'][i] * h[t])
    for j in range(d['num_transactions']):
        b = _variables(model, 'b', j, hours, d['transaction_capacity_mw'][j])
        for t in hours:
            energy[t].append(b[t])
            costs.append(d['transaction_price_per_mwh'][j] * b[t])
    for t in hours:
        model.addCons(quicksum(energy[t]) == d['net_load_mw'][t], name=f'balance_{t}')
        model.addCons(quicksum(reserves[t]) >= d['spinning_reserve_requirement_mw'][t], name=f'reserve_{t}')
    model.setObjective(quicksum(costs), 'minimize')
    return model


def solution_from_model(data, values) -> dict:
    result = {}
    for field, family in [('online', 'u'), ('generation_mw', 'p'), ('purchases_mw', 'b'), ('spinning_reserve_mw', 'r')]:
        count = data['num_transactions'] if family == 'b' else data['num_generators']
        rows = [[float(values[f'{family}_{i}_{t}']) for t in range(data['num_hours'])] for i in range(count)]
        result[field] = [[round(x) for x in row] for row in rows] if family == 'u' else rows
    return result


def model_from_solution(data, solution) -> dict:
    values = {}
    for i in range(data['num_generators']):
        prev_u = int(data['initial_hours_in_state'][i] > 0)
        prev_p = data['initial_output_mw'][i]
        lines, _ = _cost_lines(data['operating_cost_curve'][i])
        for t in range(data['num_hours']):
            u = solution['online'][i][t]
            p = solution['generation_mw'][i][t]
            delta = p - prev_p
            values[f'u_{i}_{t}'] = u
            values[f's_{i}_{t}'] = max(0, u - prev_u)
            values[f'h_{i}_{t}'] = max(0, prev_u - u)
            values[f'p_{i}_{t}'] = p
            values[f'r_{i}_{t}'] = solution['spinning_reserve_mw'][i][t]
            values[f'c_{i}_{t}'] = max(slope * p + intercept * u for slope, intercept in lines)
            values[f'a_{i}_{t}'] = max(data['ramp_up_cost'][i] * delta, -data['ramp_down_cost'][i] * delta)
            prev_u, prev_p = u, p
    for j in range(data['num_transactions']):
        for t in range(data['num_hours']):
            values[f'b_{j}_{t}'] = solution['purchases_mw'][j][t]
    return values
