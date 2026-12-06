import math
import random
import numpy as np

OBJECTIVE_SENSE = 'minimize'
_THERMAL = ('thermal_on', 'thermal_output_mw')
_HYDRO = ('turbine_discharge_m3s', 'spill_m3s', 'storage_m3', 'hydro_output_mw')


def _le(a, b):
    return math.isfinite(a) and math.isfinite(b) and a - b <= 1e-6 + 1e-6 * max(abs(a), abs(b))


def _equal(a, b):
    return _le(a, b) and _le(b, a)


def _incoming(data):
    parents = [[] for _ in range(data['num_hydro_plants'])]
    for upstream, downstream in data['cascade_links']:
        parents[downstream].append(upstream)
    return parents


def _read_solution(data, solution):
    matrices = {}
    errors = []
    periods = data['num_periods']
    for field in _THERMAL + _HYDRO:
        rows = data['num_thermal_units'] if field in _THERMAL else data['num_hydro_plants']
        try:
            raw = solution[field]
            if not isinstance(raw, (tuple, list, np.ndarray)) or len(raw) != rows:
                raise ValueError
            matrix = []
            for row in raw:
                if not isinstance(row, (tuple, list, np.ndarray)) or len(row) != periods:
                    raise ValueError
                values = []
                for value in row:
                    if not isinstance(value, (int, float, np.integer, np.floating, np.bool_)):
                        raise ValueError
                    number = float(value)
                    if not math.isfinite(number):
                        raise ValueError
                    values.append(number)
                matrix.append(values)
            matrices[field] = matrix
        except (KeyError, IndexError, TypeError, ValueError, OverflowError):
            errors.append(f'{field} must contain {rows} rows of {periods} finite numeric values.')
    return matrices, errors


def check_solution(data, solution):
    s, errors = _read_solution(data, solution)
    if errors:
        return errors
    periods = data['num_periods']
    hours = 24.0 / periods
    seconds = hours * 3600.0
    thermal = s['thermal_output_mw']
    discharge = s['turbine_discharge_m3s']
    spill = s['spill_m3s']
    storage = s['storage_m3']
    hydro = s['hydro_output_mw']
    for i in range(data['num_thermal_units']):
        previous = data['initial_status'][i]
        age = data['initial_status_hours'][i]
        previous_power = data['initial_output_mw'][i]
        for t in range(periods):
            status = s['thermal_on'][i][t]
            on = int(status >= 0.5)
            if not _equal(status, on):
                errors.append(f'Thermal unit {i}, period {t} has nonbinary commitment {status}.')
            power = thermal[i][t]
            low = max(0.0, data['min_output_mw'][i]) * on
            high = data['max_output_mw'][i] * on
            if not (_le(low, power) and _le(power, high)):
                errors.append(f'Thermal unit {i}, period {t} produces {power} MW outside [{low}, {high}].')
            if on != previous:
                minimum = data['min_up_hours'][i] if previous else data['min_down_hours'][i]
                if not _le(minimum, age):
                    state = 'online' if previous else 'offline'
                    errors.append(f'Thermal unit {i} changes state in period {t} after {age} hours {state}, below {minimum}.')
                age = 0.0
            elif on:
                if not _le(power - previous_power, hours * data['ramp_up_mw_per_hour'][i]):
                    errors.append(f'Thermal unit {i} exceeds its upward ramp in period {t}.')
                if not _le(previous_power - power, hours * data['ramp_down_mw_per_hour'][i]):
                    errors.append(f'Thermal unit {i} exceeds its downward ramp in period {t}.')
            age += hours
            previous, previous_power = on, power
    parents = _incoming(data)
    for h in range(data['num_hydro_plants']):
        previous_volume = data['initial_storage_m3'][h]
        for t in range(periods):
            q, bypass = discharge[h][t], spill[h][t]
            volume, power = storage[h][t], hydro[h][t]
            if not (_le(max(0.0, data['min_discharge_m3s'][h]), q) and _le(q, data['max_discharge_m3s'][h])):
                errors.append(f'Hydro plant {h}, period {t} violates its turbine discharge bounds.')
            if not (_le(0.0, bypass) and _le(bypass, data['max_spill_m3s'][h])):
                errors.append(f'Hydro plant {h}, period {t} violates its spill bounds.')
            if not (_le(max(0.0, data['min_storage_m3'][h]), volume) and _le(volume, data['max_storage_m3'][h])):
                errors.append(f'Reservoir {h}, period {t} violates its storage bounds.')
            if not _le(0.0, power):
                errors.append(f'Hydro plant {h}, period {t} has negative electrical output.')
            if not _equal(power, data['hydro_mw_per_m3s'][h] * q):
                errors.append(f'Hydro plant {h}, period {t} has output inconsistent with turbine discharge.')
            incoming = sum(discharge[j][t] + spill[j][t] for j in parents[h])
            net_flow = data['natural_inflow_m3s'][h][t] + incoming - q - bypass
            if not _equal(volume, previous_volume + seconds * net_flow):
                errors.append(f'Reservoir {h}, period {t} violates its water balance.')
            previous_volume = volume
    for t in range(periods):
        supply = sum(row[t] for row in thermal) + sum(row[t] for row in hydro)
        demand = data['demand_mw'][t]
        if not _equal(supply, demand):
            errors.append(f'Period {t} supplies {supply} MW for demand of {demand} MW.')
    return errors


def solution_objective(data, solution):
    periods = data['num_periods']
    hours = 24.0 / periods
    terms = []
    for i in range(data['num_thermal_units']):
        previous = data['initial_status'][i]
        offline = 0 if previous else math.floor(data['initial_status_hours'][i] * periods / 24.0)
        prices = data['startup_cost'][i]
        for t in range(periods):
            on = solution['thermal_on'][i][t] >= 0.5
            if on:
                if not previous:
                    terms.append(prices[min(offline, len(prices) - 1)])
                p = float(solution['thermal_output_mw'][i][t])
                terms.append(hours * (data['fuel_constant'][i] + p * (data['fuel_linear'][i] + p * data['fuel_quadratic'][i])))
                offline = 0
            else:
                offline += 1
            previous = on
    return math.fsum(terms)


def _clip(value, low, high):
    return max(low, min(high, value))


def _river_order(parents):
    children = [[] for _ in parents]
    pending = [len(group) for group in parents]
    for child, group in enumerate(parents):
        for parent in group:
            children[parent].append(child)
    order = [h for h, degree in enumerate(pending) if degree == 0]
    for h in order:
        for child in children[h]:
            pending[child] -= 1
            if pending[child] == 0:
                order.append(child)
    return order


def _preferred_status(label, clock):
    if label == 'large':
        return 1
    if label == 'medium':
        return int(6 <= clock < 22)
    return int(8 <= clock < 11 or 17 <= clock < 21)


def _attempt(data, rng, parents, order, mode, vary_from, noise):
    n = data['num_thermal_units']
    plants = data['num_hydro_plants']
    periods = data['num_periods']
    hours = 24.0 / periods
    seconds = hours * 3600.0
    result = {field: [[] for _ in range(n)] for field in _THERMAL}
    result.update({field: [[] for _ in range(plants)] for field in _HYDRO})
    state = list(data['initial_status'])
    age = list(data['initial_status_hours'])
    last_power = list(data['initial_output_mw'])
    volume = list(data['initial_storage_m3'])
    edited = rng.randrange(n) if n and mode == 'block' else -1
    first = rng.randrange(periods) if edited >= 0 else 0
    last = rng.randrange(first, periods) if edited >= 0 else 0
    edit_state = rng.randrange(2) if edited >= 0 else 0
    factor = data['hydro_mw_per_m3s']
    for t in range(periods):
        clock = t * hours
        amplitude = noise if t >= vary_from else 0.0
        demand = data['demand_mw'][t]
        fraction = 0.45 + 0.35 * math.exp(-((clock - 9) / 3) ** 2) + 0.45 * math.exp(-((clock - 18) / 3) ** 2)
        status, eligible, online_low, online_high = [], [], [], []
        for i in range(n):
            target = _preferred_status(data['thermal_unit_class'][i], clock)
            if mode == 'initial':
                target = data['initial_status'][i]
            elif mode == 'online':
                target = 1
            elif i == edited and first <= t <= last:
                target = edit_state
            minimum = data['min_up_hours'][i] if state[i] else data['min_down_hours'][i]
            eligible.append(_le(minimum, age[i]))
            status.append(target if eligible[i] else state[i])
            low, high = data['min_output_mw'][i], data['max_output_mw'][i]
            if state[i]:
                low = max(low, last_power[i] - hours * data['ramp_down_mw_per_hour'][i])
                high = min(high, last_power[i] + hours * data['ramp_up_mw_per_hour'][i])
            online_low.append(low)
            online_high.append(high)
        if mode == 'adaptive':
            release = [0.0] * plants
            preferred_hydro = 0.0
            for h in order:
                release[h] = data['natural_inflow_m3s'][h][t] + sum(release[j] for j in parents[h])
                preferred_hydro += factor[h] * _clip(release[h], data['min_discharge_m3s'][h], data['max_discharge_m3s'][h])
            net = demand - preferred_hydro
            lower = sum(a * u for a, u in zip(online_low, status))
            upper = sum(b * u for b, u in zip(online_high, status))
            indices = list(range(n))
            rng.shuffle(indices)
            for i in indices:
                if not eligible[i]:
                    continue
                if net > upper and not status[i]:
                    status[i] = 1
                    lower += online_low[i]
                    upper += online_high[i]
                elif net < lower and status[i]:
                    status[i] = 0
                    lower -= online_low[i]
                    upper -= online_high[i]
        lows = [a * u for a, u in zip(online_low, status)]
        highs = [b * u for b, u in zip(online_high, status)]
        remaining_low = sum(lows) + sum(factor[h] * data['min_discharge_m3s'][h] for h in order)
        remaining_high = sum(highs) + sum(factor[h] * data['max_discharge_m3s'][h] for h in order)
        residual = demand
        releases = [0.0] * plants
        for h in order:
            qmin, qmax = data['min_discharge_m3s'][h], data['max_discharge_m3s'][h]
            remaining_low -= factor[h] * qmin
            remaining_high -= factor[h] * qmax
            inflow = data['natural_inflow_m3s'][h][t] + sum(releases[j] for j in parents[h])
            release_low = inflow + (volume[h] - data['max_storage_m3'][h]) / seconds
            release_high = inflow + (volume[h] - data['min_storage_m3'][h]) / seconds
            low = max(qmin, release_low - data['max_spill_m3s'][h])
            high = min(qmax, release_high)
            if factor[h] > 0:
                low = max(low, (residual - remaining_high) / factor[h])
                high = min(high, (residual - remaining_low) / factor[h])
            if not _le(low, high):
                return None
            q = _clip(inflow, low, high)
            if amplitude:
                q += amplitude * (rng.uniform(low, high) - q)
            spill_low = max(0.0, release_low - q)
            spill_high = min(data['max_spill_m3s'][h], release_high - q)
            if not _le(spill_low, spill_high):
                return None
            spill = _clip(inflow - q, spill_low, spill_high)
            if amplitude:
                spill += amplitude * (rng.uniform(spill_low, spill_high) - spill)
            releases[h] = q + spill
            volume[h] += seconds * (inflow - releases[h])
            result['turbine_discharge_m3s'][h].append(q)
            result['spill_m3s'][h].append(spill)
            result['storage_m3'][h].append(volume[h])
            result['hydro_output_mw'][h].append(q * factor[h])
            residual -= q * factor[h]
        power = []
        for i in range(n):
            low, high = data['min_output_mw'][i], data['max_output_mw'][i]
            p = _clip(low + (high - low) * fraction, lows[i], highs[i])
            if amplitude:
                p += amplitude * (rng.uniform(lows[i], highs[i]) - p)
            power.append(p)
        gap = residual - sum(power)
        indices = list(range(n))
        rng.shuffle(indices)
        for i in indices:
            move = _clip(gap, lows[i] - power[i], highs[i] - power[i])
            power[i] += move
            gap -= move
        if not _equal(demand - gap, demand):
            return None
        for i in range(n):
            result['thermal_on'][i].append(status[i])
            result['thermal_output_mw'][i].append(power[i])
            age[i] = (age[i] if state[i] == status[i] else 0.0) + hours
        state, last_power = status, power
    return result


def random_solutions(data, seed, count):
    if count <= 0:
        return []
    rng = random.Random(seed)
    parents = _incoming(data)
    order = _river_order(parents)
    if len(order) != data['num_hydro_plants']:
        return []
    periods = data['num_periods']
    results = []
    for trial in range(24 + 8 * count):
        if trial == 0:
            mode, start, noise = 'profile', periods, 0.0
        elif trial % 5 == 1:
            mode, start, noise = 'profile', periods - 1, rng.uniform(0.15, 1.0)
        else:
            mode = rng.choice(('profile', 'block', 'block', 'adaptive', 'initial', 'online'))
            start = rng.randrange(periods)
            noise = rng.uniform(0.1, 1.0)
        candidate = _attempt(data, rng, parents, order, mode, start, noise)
        if candidate is not None and not check_solution(data, candidate) and candidate not in results:
            results.append(candidate)
            if len(results) == count:
                break
    return results
