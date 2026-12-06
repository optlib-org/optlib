import math
import random


OBJECTIVE_SENSE = 'minimize'
TOL = 1e-6
FIXED_SUPPLY = ('pond_hydro', 'qf', 'nuclear_plants', 'run_of_river_hydro', 'coal_steam_mw')


def _loads(data):
    return [data['gross_load_mw'][t] - math.fsum(data[key][t] for key in FIXED_SUPPLY)
            for t in range(data['num_hours'])]


def _finite(value):
    try:
        return math.isfinite(value)
    except (TypeError, ValueError, OverflowError):
        return False


def _sequence(value):
    return isinstance(value, (list, tuple))


def _item(values, index):
    if _sequence(values) and 0 <= index < len(values):
        return values[index]
    return None


def _matrix_errors(solution, field, rows, hours):
    matrix = solution.get(field)
    if not _sequence(matrix) or len(matrix) != rows:
        return [f'{field} must have {rows} rows.']
    errors = []
    for i, row in enumerate(matrix):
        if not _sequence(row) or len(row) != hours:
            errors.append(f'{field}[{i}] must contain {hours} hourly values.')
        else:
            for t, value in enumerate(row):
                if not _finite(value):
                    errors.append(f'{field}[{i}][{t}] must be a finite number.')
    return errors


def check_solution(data, solution):
    if not isinstance(solution, dict):
        return ['The solution must be a mapping of schedule fields to matrices.']
    n = data['num_generators']
    m = data['num_transactions']
    hours = data['num_hours']
    errors = []
    for field, rows in (('online', n), ('generation_mw', n), ('purchases_mw', m), ('spinning_reserve_mw', n)):
        errors.extend(_matrix_errors(solution, field, rows, hours))
    if errors:
        return errors
    online = solution['online']
    generation = solution['generation_mw']
    reserve = solution['spinning_reserve_mw']
    purchases = solution['purchases_mw']
    for t, demand in enumerate(_loads(data)):
        supplied = math.fsum(row[t] for row in generation) + math.fsum(row[t] for row in purchases)
        if abs(supplied - demand) > TOL:
            errors.append(f'Hour {t} supplies {supplied:g} MW for a net load of {demand:g} MW.')
        if math.fsum(row[t] for row in reserve) + TOL < data['spinning_reserve_requirement_mw'][t]:
            errors.append(f'Hour {t} has insufficient spinning reserve.')
    for j, row in enumerate(purchases):
        for t, amount in enumerate(row):
            if amount < -TOL or amount > data['transaction_capacity_mw'][j] + TOL:
                errors.append(f'Purchase {j} at hour {t} is outside its purchase range.')
    for i in range(n):
        duration = data['initial_hours_in_state'][i]
        previous_on = int(duration > 0)
        elapsed = abs(duration)
        previous_output = data['initial_output_mw'][i]
        for t in range(hours):
            raw = online[i][t]
            on = int(raw >= 0.5)
            if abs(raw - on) > TOL:
                errors.append(f'Generator {i} at hour {t} has a nonbinary commitment.')
            p, r = generation[i][t], reserve[i][t]
            where = f'Generator {i} at hour {t}'
            if p < max(0.0, data['minimum_output_mw'][i] * on) - TOL:
                errors.append(f'{where} is below its minimum generation.')
            if r < -TOL:
                errors.append(f'{where} has negative spinning reserve.')
            if p + r > data['maximum_output_mw'][i] * on + TOL:
                errors.append(f'{where} exceeds its committed capacity with generation and reserve.')
            if r > data['spinning_capacity_mw'][i] * on + TOL:
                errors.append(f'{where} exceeds its spinning capacity.')
            if p - previous_output > data['ramp_up_mw_per_hour'][i] + TOL:
                errors.append(f'{where} exceeds its upward ramp limit.')
            if previous_output - p > data['ramp_down_mw_per_hour'][i] + TOL:
                errors.append(f'{where} exceeds its downward ramp limit.')
            if on != previous_on:
                if previous_on and elapsed < data['minimum_up_hours'][i]:
                    errors.append(f'{where} shuts down before completing its minimum up time.')
                if not previous_on and elapsed < data['minimum_down_hours'][i]:
                    errors.append(f'{where} starts before completing its minimum down time.')
                elapsed = 0
            elapsed += 1
            previous_on, previous_output = on, p
    return errors


def solution_objective(data, solution):
    costs = []
    for j in range(data['num_transactions']):
        costs.append(data['transaction_price_per_mwh'][j] * math.fsum(solution['purchases_mw'][j]))
    for i in range(data['num_generators']):
        curve = data['operating_cost_curve'][i]
        points = curve['breakpoints_mw']
        previous_on = data['initial_hours_in_state'][i] > 0
        previous_output = data['initial_output_mw'][i]
        for t in range(data['num_hours']):
            on = solution['online'][i][t] >= 0.5
            p = solution['generation_mw'][i][t]
            if on:
                costs.append(curve['fixed_initial_cost'])
                for k, rate in enumerate(curve['slopes_per_mwh']):
                    used = max(0.0, min(p, points[k + 1]) - points[k])
                    costs.append(used * rate)
            if on != previous_on:
                costs.append(data['startup_cost' if on else 'shutdown_cost'][i])
            delta = p - previous_output
            costs.append(data['ramp_up_cost'][i] * max(delta, 0.0))
            costs.append(data['ramp_down_cost'][i] * max(-delta, 0.0))
            previous_on, previous_output = on, p
    return math.fsum(costs)


def check_objects(data):
    errors = []
    curves = data.get('operating_cost_curve')
    n = data['num_generators']
    for i in range(max(n, len(curves) if _sequence(curves) else 0)):
        curve = _item(curves, i)
        if i >= n:
            errors.append(f'Operating cost curve {i} has no corresponding generator.')
            continue
        if not isinstance(curve, dict):
            errors.append(f'Generator {i} lacks a checkable three-segment operating cost curve with a fixed initial cost.')
            continue
        points = curve.get('breakpoints_mw')
        slopes = curve.get('slopes_per_mwh')
        lo = _item(data.get('minimum_output_mw'), i)
        hi = _item(data.get('maximum_output_mw'), i)
        valid = (_finite(curve.get('fixed_initial_cost')) and _sequence(points) and len(points) == 4
                 and all(_finite(x) for x in points) and all(a < b for a, b in zip(points, points[1:]))
                 and _sequence(slopes) and len(slopes) == 3 and all(_finite(x) for x in slopes)
                 and _finite(lo) and _finite(hi) and abs(points[0] - lo) <= TOL and abs(points[-1] - hi) <= TOL)
        if not valid:
            errors.append(f'Generator {i} needs a finite fixed cost and three successive priced segments spanning its operating range.')
    published = {'Econ01': 17.5, 'Econ02': 30.0}
    m = data['num_transactions']
    records = data.get('resources')
    if not _sequence(records):
        records = []
    offers = []
    for k, record in enumerate(records):
        if not isinstance(record, dict):
            errors.append(f'Resource record {k} cannot be identified or checked.')
            continue
        name = record.get('identifier')
        named_offer = isinstance(name, str) and name in published
        if record.get('type') == 'purchase' or record.get('technology') == 'fixed-price transaction' or named_offer:
            offers.append((k, record))
        elif not record.get('type'):
            errors.append(f'Resource record {k} lacks its resource type.')
    indices = [r.get('index') for _, r in offers]
    names = [r.get('identifier') for _, r in offers]
    seen = set()
    for k, record in offers:
        name = record.get('identifier')
        j = record.get('index')
        label = name if isinstance(name, str) and name else f'at resource record {k}'
        if type(j) is not int or not 0 <= j < m:
            errors.append(f'Transaction {label} lacks a valid index for its purchase range and fixed price.')
            continue
        seen.add(j)
        cap = _item(data.get('transaction_capacity_mw'), j)
        price = _item(data.get('transaction_price_per_mwh'), j)
        stated_cap = record.get('capacity_mw')
        valid = (record.get('type') == 'purchase' and isinstance(name, str) and bool(name)
                 and names.count(name) == 1 and indices.count(j) == 1 and _finite(price)
                 and _finite(cap) and cap >= 0 and _finite(stated_cap) and abs(cap - stated_cap) <= TOL)
        if valid and name in published:
            valid = abs(cap - 500.0) <= TOL and abs(price - published[name]) <= TOL
        if not valid:
            errors.append(f'Transaction {label} does not define its specified fixed price and purchase range unambiguously.')
    for j in range(m):
        if j not in seen:
            errors.append(f'Transaction {j} lacks a resource record specifying its offer.')
    return errors


def _split(total, capacities, rng):
    order = list(range(len(capacities)))
    rng.shuffle(order)
    remaining = math.fsum(capacities)
    values = [0.0] * len(order)
    for i in order:
        remaining -= capacities[i]
        low = max(0.0, total - max(0.0, remaining))
        high = min(capacities[i], max(0.0, total))
        values[i] = rng.uniform(min(low, high), high)
        total -= values[i]
    return values


def _commitment(data, loads, attempt, rng):
    n, hours = data['num_generators'], data['num_hours']
    state = [int(x > 0) for x in data['initial_hours_in_state']]
    age = [abs(x) for x in data['initial_hours_in_state']]
    rows = [[] for _ in state]
    order = list(range(n))
    rng.shuffle(order)
    import_cap = sum(data['transaction_capacity_mw'])
    mode = attempt % 4
    for t in range(hours):
        want = [1] * n
        if mode == 1:
            want = state[:]
        elif mode >= 2:
            # Keep mandatory spells and select additional capacity for the approaching load.
            want = [int(state[i] and age[i] < data['minimum_up_hours'][i]) for i in range(n)]
            floor = sum(want[i] * data['minimum_output_mw'][i] for i in range(n))
            capacity = sum(want[i] * data['maximum_output_mw'][i] for i in range(n))
            spin = sum(want[i] * data['spinning_capacity_mw'][i] for i in range(n))
            future = max(loads[t:t + 4])
            req = data['spinning_reserve_requirement_mw'][t]
            target = future + req - (0.5 if mode == 2 else 1.0) * import_cap
            for i in order:
                if want[i] or (not state[i] and age[i] < data['minimum_down_hours'][i]):
                    continue
                if capacity >= target and spin >= req:
                    break
                if floor + data['minimum_output_mw'][i] <= loads[t] + TOL:
                    want[i] = 1
                    floor += data['minimum_output_mw'][i]
                    capacity += data['maximum_output_mw'][i]
                    spin += data['spinning_capacity_mw'][i]
        for i in range(n):
            required = data['minimum_up_hours' if state[i] else 'minimum_down_hours'][i]
            if want[i] != state[i] and age[i] >= required:
                state[i] = want[i]
                age[i] = 0
            rows[i].append(state[i])
            age[i] += 1
    return rows


def _fraction_dispatch(data, loads, online, rng):
    # For this construction each online unit uses the same fraction of its adjustable range.
    # Project hourly and adjacent-hour constraints onto intervals of that fraction.
    n, hours = data['num_generators'], data['num_hours']
    lo, hi = data['minimum_output_mw'], data['maximum_output_mw']
    span = [hi[i] - lo[i] for i in range(n)]
    spin = data['spinning_capacity_mw']
    import_cap = sum(data['transaction_capacity_mw'])
    lower, upper = [0.0] * hours, [1.0] * hours
    rise, fall = [1.0] * hours, [1.0] * hours
    for t, load in enumerate(loads):
        active = [i for i in range(n) if online[i][t]]
        base = sum(lo[i] for i in active)
        width = sum(span[i] for i in active)
        if width > 0:
            lower[t] = max(0.0, (load - import_cap - base) / width)
            upper[t] = min(1.0, (load - base) / width)
        elif not base - TOL <= load <= base + import_cap + TOL:
            return None
        need = data['spinning_reserve_requirement_mw'][t]
        def available(x):
            return sum(min(spin[i], span[i] * (1.0 - x)) for i in active)
        if lower[t] > upper[t] + 1e-12 or available(lower[t]) < need - TOL:
            return None
        if available(upper[t]) < need:
            left, right = lower[t], upper[t]
            for _ in range(45):
                mid = (left + right) * 0.5
                if available(mid) >= need:
                    left = mid
                else:
                    right = mid
            upper[t] = left
        for i in range(n):
            up, down = data['ramp_up_mw_per_hour'][i], data['ramp_down_mw_per_hour'][i]
            if t == 0:
                p = data['initial_output_mw'][i]
                base_i = lo[i] * online[i][t]
                width_i = span[i] * online[i][t]
                if width_i > 0:
                    lower[t] = max(lower[t], (p - down - base_i) / width_i)
                    upper[t] = min(upper[t], (p + up - base_i) / width_i)
                elif not p - down - TOL <= base_i <= p + up + TOL:
                    return None
            elif online[i][t] and online[i][t - 1]:
                if span[i] > 0:
                    rise[t] = min(rise[t], up / span[i])
                    fall[t] = min(fall[t], down / span[i])
            elif online[i][t] != online[i][t - 1]:
                start = online[i][t] == 1
                limit = up if start else down
                k = t if start else t - 1
                if lo[i] > limit + TOL:
                    return None
                if span[i] > 0:
                    upper[k] = min(upper[k], (limit - lo[i]) / span[i])
    for t in range(hours - 1, 0, -1):
        lower[t - 1] = max(lower[t - 1], lower[t] - rise[t])
        upper[t - 1] = min(upper[t - 1], upper[t] + fall[t])
    if any(a > b + 1e-12 for a, b in zip(lower, upper)):
        return None
    generation = [[] for _ in range(n)]
    x = 0.0
    for t in range(hours):
        a, b = lower[t], upper[t]
        if t:
            a, b = max(a, x - fall[t]), min(b, x + rise[t])
        x = rng.uniform(a, b)
        for i in range(n):
            generation[i].append(online[i][t] * (lo[i] + span[i] * x))
    return generation


def _individual_dispatch(data, loads, online, rng):
    # Allow units to use different fractions, including units held at their initial output.
    n, hours = data['num_generators'], data['num_hours']
    up, down = data['ramp_up_mw_per_hour'], data['ramp_down_mw_per_hour']
    cap, spin = data['maximum_output_mw'], data['spinning_capacity_mw']
    lower = [[on * data['minimum_output_mw'][i] for on in row] for i, row in enumerate(online)]
    upper = [[on * cap[i] for on in row] for i, row in enumerate(online)]
    for i in range(n):
        for t in range(hours - 2, -1, -1):
            lower[i][t] = max(lower[i][t], lower[i][t + 1] - up[i])
            upper[i][t] = min(upper[i][t], upper[i][t + 1] + down[i])
    previous = list(data['initial_output_mw'])
    generation = [[] for _ in range(n)]
    import_cap = sum(data['transaction_capacity_mw'])
    for t, load in enumerate(loads):
        low = [max(lower[i][t], previous[i] - down[i]) for i in range(n)]
        high = [min(upper[i][t], previous[i] + up[i]) for i in range(n)]
        if any(a > b + TOL for a, b in zip(low, high)):
            return None
        width = [max(0.0, b - a) for a, b in zip(low, high)]
        headroom = [max(0.0, cap[i] * online[i][t] - low[i]) for i in range(n)]
        reserve = [min(spin[i] * online[i][t], headroom[i]) for i in range(n)]
        free = [min(width[i], headroom[i] - reserve[i]) for i in range(n)]
        shared = [width[i] - free[i] for i in range(n)]
        spare = sum(reserve) - data['spinning_reserve_requirement_mw'][t]
        residual = load - sum(low)
        a = max(0.0, residual - import_cap)
        b = min(residual, sum(free) + min(max(0.0, spare), sum(shared)))
        if spare < -TOL or a > b + TOL:
            return None
        extra = rng.uniform(a, max(a, b))
        free_total = min(extra, sum(free))
        first = _split(free_total, free, rng)
        second = _split(extra - free_total, shared, rng)
        for i in range(n):
            previous[i] = low[i] + first[i] + second[i]
            generation[i].append(previous[i])
    return generation


def _complete(data, loads, online, generation, rng):
    n = data['num_generators']
    purchases = [[] for _ in range(data['num_transactions'])]
    reserves = [[] for _ in range(n)]
    for t, load in enumerate(loads):
        bought = load - math.fsum(row[t] for row in generation)
        for row, value in zip(purchases, _split(bought, data['transaction_capacity_mw'], rng)):
            row.append(value)
        caps = [max(0.0, min(data['spinning_capacity_mw'][i] * online[i][t],
                             data['maximum_output_mw'][i] * online[i][t] - generation[i][t])) for i in range(n)]
        available = math.fsum(caps)
        required = data['spinning_reserve_requirement_mw'][t]
        total = rng.uniform(min(required, available), available)
        for row, value in zip(reserves, _split(total, caps, rng)):
            row.append(value)
    return {'online': online, 'generation_mw': generation, 'purchases_mw': purchases, 'spinning_reserve_mw': reserves}


def random_solutions(data, seed, count):
    if count <= 0:
        return []
    rng = random.Random(seed)
    loads = _loads(data)
    answers = []
    for attempt in range(max(32, 12 * count)):
        online = _commitment(data, loads, attempt, rng)
        generation = _fraction_dispatch(data, loads, online, rng)
        if generation is None:
            generation = _individual_dispatch(data, loads, online, rng)
        if generation is None:
            continue
        candidate = _complete(data, loads, online, generation, rng)
        if not check_solution(data, candidate) and candidate not in answers:
            answers.append(candidate)
            if len(answers) == count:
                break
    return answers
