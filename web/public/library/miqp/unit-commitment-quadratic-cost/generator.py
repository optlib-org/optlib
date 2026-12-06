"""Daily hydro-thermal unit commitment over 24 hourly periods.

The supplied source description supports class-dependent thermal characteristics,
minimum operating times, ramp limits and reservoir coupling. The specified
physical model requires exact demand balance and outage-dependent startup costs.
Fleet shares, engineering ranges, fuel allocations, tariffs, initial conditions,
load shapes and river chains are synthetic. Each reservoir has one constant-head
turbine. Releases reach its immediate downstream reservoir in the same period.
Final storage is free within bounds. Minimum spells continue through the end of
the modeled day. Above-minimum dispatch and continuous transition indicators
are formulation choices for these physical decisions.
"""
import math
import random
from pyscipopt import Model, quicksum
from pyscipopt.recipes.nonlinear import set_nonlinear_objective


parameter_schema = [
    {'name': 'num_thermal_units', 'type': 'integer', 'default': 50, 'minimum': 3, 'maximum': 400, 'role': 'size', 'description': 'Number of thermal generators.'},
    {'name': 'num_hydro_plants', 'type': 'integer', 'default': 20, 'minimum': 1, 'maximum': 160, 'role': 'size', 'description': 'Number of reservoir and turbine pairs.'},
    {'name': 'ramp_factor', 'type': 'number', 'default': 1, 'minimum': 0.5, 'maximum': 1.5, 'role': 'difficulty', 'description': 'Multiplier on continuously online thermal ramp rates.'}
]

DATA_FIELDS = {
    'num_thermal_units': 'Number of thermal generators, indexed by i from zero.',
    'num_hydro_plants': 'Number of hydro plants, indexed by h from zero, each with one reservoir and one aggregate turbine.',
    'num_periods': 'Number of equal chronological dispatch periods, indexed by t from zero, each lasting 24 / num_periods hours.',
    'demand_mw': 'Forecast mean electrical demand in MW by period t.',
    'thermal_unit_class': 'Generator size class small, medium or large by thermal unit i.',
    'min_output_mw': 'Minimum online electrical output in MW by thermal unit i.',
    'max_output_mw': 'Maximum online electrical output in MW by thermal unit i.',
    'min_up_hours': 'Minimum continuous online time after a start in hours by thermal unit i.',
    'min_down_hours': 'Minimum continuous offline time after a shutdown in hours by thermal unit i.',
    'ramp_up_mw_per_hour': 'Maximum continuously online output increase in MW per hour by thermal unit i.',
    'ramp_down_mw_per_hour': 'Maximum continuously online output decrease in MW per hour by thermal unit i.',
    'initial_status': 'Commitment immediately before the day by thermal unit i, one online and zero offline.',
    'initial_status_hours': 'Hours already served in the initial commitment state by thermal unit i.',
    'initial_output_mw': 'Electrical output immediately before the day in MW by thermal unit i.',
    'fuel_constant': 'Constant fuel cost in currency per online hour by thermal unit i.',
    'fuel_linear': 'Linear fuel coefficient in currency per MWh by thermal unit i.',
    'fuel_quadratic': 'Squared-output fuel coefficient in currency per hour per MW squared by thermal unit i.',
    'startup_cost': 'Cost in currency per start by thermal unit i and completed offline periods d, with the last price applying to longer outages.',
    'rating_inputs': 'By thermal unit i, ordered values of full-load heat rate in GJ/MWh, fuel price in currency/GJ and total hot-start fuel in GJ.',
    'min_discharge_m3s': 'Minimum turbine discharge in cubic metres per second by plant h.',
    'max_discharge_m3s': 'Maximum turbine discharge in cubic metres per second by plant h.',
    'max_spill_m3s': 'Maximum bypass spill in cubic metres per second by plant h.',
    'min_storage_m3': 'Minimum stored water volume in cubic metres by reservoir h.',
    'max_storage_m3': 'Maximum stored water volume in cubic metres by reservoir h.',
    'initial_storage_m3': 'Start-of-day stored water volume in cubic metres by reservoir h.',
    'natural_inflow_m3s': 'Local inflow excluding routed releases in cubic metres per second by reservoir h and period t.',
    'hydro_mw_per_m3s': 'Electrical output in MW per cubic metre per second of turbine discharge by plant h.',
    'catchment_flow_m3s': 'Mean local runoff in cubic metres per second by reservoir h.',
    'head_m': 'Effective hydraulic head before turbine efficiency in metres by plant h.',
    'cascade_links': 'River links as ordered [upstream plant index, immediate downstream plant index] pairs.'
}

SOLUTION_FIELDS = {
    'thermal_on': 'Commitment by thermal unit i and period t, one online and zero offline.',
    'thermal_output_mw': 'Total electrical output in MW by thermal unit i and period t.',
    'turbine_discharge_m3s': 'Turbine discharge in cubic metres per second by plant h and period t.',
    'spill_m3s': 'Bypass spill in cubic metres per second by plant h and period t.',
    'storage_m3': 'Period-end stored water volume in cubic metres by reservoir h and period t.',
    'hydro_output_mw': 'Electrical output in MW by hydro plant h and period t.'
}

_HYDRO = {'q': 'turbine_discharge_m3s', 's': 'spill_m3s', 'V': 'storage_m3'}


def _name(family, *indices):
    return '_'.join([family] + [str(j) for j in indices])


def _classes(n, rng):
    labels = ['small', 'medium', 'large']
    numerators = [(n - 3) * weight for weight in [2, 2, 1]]
    counts = [1 + value // 5 for value in numerators]
    order = sorted(range(3), key=lambda j: -(numerators[j] % 5))
    for j in order[:n - sum(counts)]:
        counts[j] += 1
    fleet = [label for label, count in zip(labels, counts) for _ in range(count)]
    rng.shuffle(fleet)
    return fleet


def _thermal_record(label, factor, rng):
    k = ['small', 'medium', 'large'].index(label)
    rating = rng.randint([40, 121, 301][k], [120, 300, 600][k])
    low = [0.25, 0.35, 0.45][k] * rating
    shortest, longest = [1, 3, 6][k], [3, 6, 10][k]
    heat = rng.uniform(9 - k, 12 - k)
    price = rng.uniform(3, 6)
    hot_fuel = rating * rng.uniform(1, 3)
    full_bill = heat * price * rating
    hot = price * hot_fuel
    on = int(rng.random() < [0.35, 0.65, 0.90][k])
    return {
        'min_output_mw': low, 'max_output_mw': rating,
        'min_up_hours': rng.randint(shortest, longest), 'min_down_hours': rng.randint(shortest, longest),
        'ramp_up_mw_per_hour': factor * [0.75, 0.35, 0.16][k] * rating,
        'ramp_down_mw_per_hour': factor * [0.80, 0.40, 0.18][k] * rating,
        'initial_status': on, 'initial_status_hours': rng.randint(1, 12),
        'initial_output_mw': on * (low + rating) / 2,
        'rating_inputs': [heat, price, hot_fuel], 'fuel_constant': 0.12 * full_bill,
        'fuel_linear': 0.83 * full_bill / rating, 'fuel_quadratic': 0.05 * full_bill / rating ** 2,
        'startup_cost': [hot] * [4, 6, 8][k] + [2 * hot]
    }


def _plant_thermal(data, i):
    low, high = data['min_output_mw'][i], data['max_output_mw'][i]
    label = data['thermal_unit_class'][i]
    state, age = data['initial_status'][i], data['initial_status_hours'][i]
    previous = data['initial_output_mw'][i]
    on, power = [], []
    for t in range(data['num_periods']):
        if label == 'large':
            target = 1
        elif label == 'medium':
            target = int(6 <= t <= 21)
        else:
            target = int(8 <= t <= 10 or 17 <= t <= 20)
        required = data['min_up_hours'][i] if state else data['min_down_hours'][i]
        current = target if age >= required else state
        output = 0.0
        if current:
            fraction = 0.45 + 0.35 * math.exp(-((t - 9) / 3) ** 2) + 0.45 * math.exp(-((t - 18) / 3) ** 2)
            output = min(high, max(low, low + (high - low) * fraction))
            if state:
                output = min(previous + data['ramp_up_mw_per_hour'][i], max(previous - data['ramp_down_mw_per_hour'][i], output))
        on.append(current)
        power.append(output)
        age = age + 1 if current == state else 1
        state, previous = current, output
    return on, power


def generate_data(seed: int, profile: dict) -> dict:
    rng = random.Random(seed)
    n = int(profile['num_thermal_units'])
    plants = int(profile['num_hydro_plants'])
    factor = float(profile['ramp_factor'])
    periods = 24
    data = {key: [] for key in DATA_FIELDS}
    data.update(num_thermal_units=n, num_hydro_plants=plants, num_periods=periods, thermal_unit_class=_classes(n, rng))
    sol = {key: [] for key in SOLUTION_FIELDS}
    for i, label in enumerate(data['thermal_unit_class']):
        for key, value in _thermal_record(label, factor, rng).items():
            data[key].append(value)
        on, power = _plant_thermal(data, i)
        sol['thermal_on'].append(on)
        sol['thermal_output_mw'].append(power)
    for h in range(plants):
        runoff = rng.uniform(8, 35)
        head = rng.uniform(30, 100)
        conversion = 0.00981 * 0.88 * head
        local = [runoff * (1 + 0.08 * math.cos(2 * math.pi * t / periods)) for t in range(periods)]
        cumulative = runoff
        discharge = local.copy()
        if h % 3:
            data['cascade_links'].append([h - 1, h])
            cumulative += data['max_spill_m3s'][h - 1]
            discharge = [local[t] + sol['turbine_discharge_m3s'][h - 1][t] for t in range(periods)]
        lower, upper = 3600 * cumulative, 36000 * cumulative
        initial = (lower + upper) / 2
        record = {'catchment_flow_m3s': runoff, 'head_m': head, 'hydro_mw_per_m3s': conversion,
                  'natural_inflow_m3s': local, 'min_discharge_m3s': 0, 'max_discharge_m3s': 1.6 * cumulative,
                  'max_spill_m3s': cumulative, 'min_storage_m3': lower, 'max_storage_m3': upper, 'initial_storage_m3': initial}
        for key, value in record.items():
            data[key].append(value)
        sol['turbine_discharge_m3s'].append(discharge)
        sol['hydro_output_mw'].append([conversion * q for q in discharge])
        sol['spill_m3s'].append([0.0] * periods)
        sol['storage_m3'].append([initial] * periods)
    generation = sol['thermal_output_mw'] + sol['hydro_output_mw']
    data['demand_mw'] = [math.fsum(row[t] for row in generation) for t in range(periods)]
    data['feasibility_witness'] = model_from_solution(data, sol)
    return data


def _thresholds(table):
    return [k for k in range(1, len(table)) if table[k] != table[k - 1]]


def model_from_solution(data, solution) -> dict:
    values = {}
    hours = 24 / data['num_periods']
    for i, row in enumerate(solution['thermal_on']):
        previous = data['initial_status'][i]
        offline_hours = 0 if previous else data['initial_status_hours'][i]
        thresholds = _thresholds(data['startup_cost'][i])
        for t, on in enumerate(row):
            start = int(on == 1 and previous == 0)
            values[_name('u', i, t)] = on
            values[_name('x', i, t)] = solution['thermal_output_mw'][i][t] - data['min_output_mw'][i] * on
            values[_name('v', i, t)] = start
            for k in thresholds:
                values[_name('z', i, t, k)] = int(start and offline_hours >= k * hours)
            offline_hours = 0 if on else offline_hours + hours
            previous = on
    for family, field in _HYDRO.items():
        for h, row in enumerate(solution[field]):
            for t, value in enumerate(row):
                values[_name(family, h, t)] = value
    return values


def solution_from_model(data, values) -> dict:
    sol = {key: [] for key in SOLUTION_FIELDS}
    times = range(data['num_periods'])
    for i in range(data['num_thermal_units']):
        on = [int(round(values[_name('u', i, t)])) for t in times]
        sol['thermal_on'].append(on)
        sol['thermal_output_mw'].append([values[_name('x', i, t)] + data['min_output_mw'][i] * on[t] for t in times])
    for h in range(data['num_hydro_plants']):
        for family, field in _HYDRO.items():
            sol[field].append([values[_name(family, h, t)] for t in times])
        sol['hydro_output_mw'].append([data['hydro_mw_per_m3s'][h] * q for q in sol['turbine_discharge_m3s'][h]])
    return sol


def _outage_indicator(model, i, t, k, start, statuses, earliest, up_count, down_count):
    possible = t >= earliest
    z = model.addVar(name=_name('z', i, t, k), vtype='C', lb=0, ub=int(possible))
    if possible:
        # A start certifies the most recent down_count periods. In the rest of
        # the window, checking its left endpoint and then every up_count periods
        # detects every online spell, including one already running at daybreak.
        history = statuses[max(0, t - k):max(0, t - down_count):up_count]
        if history:
            model.addCons(z <= start, name=_name('outage_start', i, t, k))
            model.addCons(z >= start - quicksum(history), name=_name('outage_lb', i, t, k))
        else:
            model.addCons(z == start, name=_name('outage_link', i, t, k))
    return z


def _downtime_rows(model, i, initial, statuses, starts, down_count, thresholds, earliest, indicators):
    periods = len(starts)
    for first in range(periods):
        before = statuses[first - 1] if first else initial
        end = min(periods, first + down_count)
        ordinary = starts[first:end]
        # Every event counted here requires one uninterrupted outage from
        # before 'first' through the period preceding that event. Two such
        # events cannot occur because the earlier start interrupts the outage.
        extended = False
        for p, k in enumerate(thresholds):
            longer = indicators[p][max(end, earliest[p]):min(periods, first + k)]
            if longer:
                model.addCons(quicksum(ordinary + longer) <= 1 - before, name=_name('downtime', i, first, k))
                extended = True
        if ordinary and not extended:
            model.addCons(quicksum(ordinary) <= 1 - before, name=_name('downtime', i, first))


def _thermal_rows(model, data, i, supply, costs):
    periods = data['num_periods']
    hours = 24 / periods
    low, high = data['min_output_mw'][i], data['max_output_mw'][i]
    span = high - low
    up, down = data['min_up_hours'][i], data['min_down_hours'][i]
    up_count = max(1, math.ceil(up / hours))
    down_count = max(1, math.ceil(down / hours))
    rise = min(span, hours * data['ramp_up_mw_per_hour'][i])
    fall = min(span, hours * data['ramp_down_mw_per_hour'][i])
    initial, elapsed = data['initial_status'][i], data['initial_status_hours'][i]
    release = max(0, math.ceil(((up if initial else down) - elapsed) / hours))
    earliest_start = release + down_count if initial else release
    table = data['startup_cost'][i]
    thresholds = _thresholds(table)
    earliest = [release + max(down_count, k) if initial else max(release, math.ceil((k * hours - elapsed) / hours)) for k in thresholds]
    prev_on = initial
    prev_x = data['initial_output_mw'][i] - low * initial
    a, b, c = data['fuel_quadratic'][i], data['fuel_linear'][i], data['fuel_constant'][i]
    statuses, starts = [], []
    indicators = [[] for k in thresholds]
    for t in range(periods):
        on = model.addVar(name=_name('u', i, t), vtype='B', lb=0, ub=1)
        x = model.addVar(name=_name('x', i, t), vtype='C', lb=0, ub=span)
        start = model.addVar(name=_name('v', i, t), vtype='C', lb=0, ub=int(t >= earliest_start))
        starts.append(start)
        supply[t].append(x + low * on)
        model.addCons(x <= span * on, name=_name('capacity', i, t))
        model.addCons(start >= on - prev_on, name=_name('start', i, t))
        model.addCons(quicksum(starts[max(0, t - up_count + 1):]) <= on, name=_name('uptime', i, t))
        if t < release:
            model.addCons(on == initial, name=_name('carry', i, t))
        continuing = on - start
        model.addCons(x - prev_x <= rise * on + (span - rise) * start, name=_name('rampup', i, t))
        model.addCons(prev_x - x <= span * prev_on - (span - fall) * continuing, name=_name('rampdown', i, t))
        costs.extend([(hours * a) * x * x, (hours * (b + 2 * a * low)) * x,
                      (hours * (c + b * low + a * low ** 2)) * on, table[0] * start])
        for p, k in enumerate(thresholds):
            z = _outage_indicator(model, i, t, k, start, statuses, earliest[p], up_count, down_count)
            indicators[p].append(z)
            costs.append((table[k] - table[k - 1]) * z)
        statuses.append(on)
        prev_on, prev_x = on, x
    _downtime_rows(model, i, initial, statuses, starts, down_count, thresholds, earliest, indicators)


def build_model(data: dict) -> Model:
    model = Model('HydroThermalUC')
    times = range(data['num_periods'])
    plants = range(data['num_hydro_plants'])
    seconds = 3600 * (24 / data['num_periods'])
    supply = [[] for t in times]
    costs = []
    for i in range(data['num_thermal_units']):
        _thermal_rows(model, data, i, supply, costs)
    upstream = [[] for h in plants]
    for source, destination in data['cascade_links']:
        upstream[destination].append(source)
    turbines, spills = [], []
    for h in plants:
        turbine, spill = [], []
        for t in times:
            q = model.addVar(name=_name('q', h, t), vtype='C', lb=data['min_discharge_m3s'][h], ub=data['max_discharge_m3s'][h])
            s = model.addVar(name=_name('s', h, t), vtype='C', lb=0, ub=data['max_spill_m3s'][h])
            turbine.append(q)
            spill.append(s)
            supply[t].append(data['hydro_mw_per_m3s'][h] * q)
        turbines.append(turbine)
        spills.append(spill)
    for h in plants:
        previous = data['initial_storage_m3'][h]
        for t in times:
            volume = model.addVar(name=_name('V', h, t), vtype='C', lb=data['min_storage_m3'][h], ub=data['max_storage_m3'][h])
            terms = [volume, seconds * turbines[h][t], seconds * spills[h][t]]
            for g in upstream[h]:
                terms.extend([-seconds * turbines[g][t], -seconds * spills[g][t]])
            model.addCons(quicksum(terms) == previous + seconds * data['natural_inflow_m3s'][h][t], name=_name('water', h, t))
            previous = volume
    for t in times:
        if supply[t]:
            model.addCons(quicksum(supply[t]) == data['demand_mw'][t], name=_name('balance', t))
    set_nonlinear_objective(model, quicksum(costs), 'minimize')
    return model
