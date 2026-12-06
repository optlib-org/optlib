import math
import random
import numpy as np

OBJECTIVE_SENSE = 'minimize'

_WIDTH = {
    'generator_output': 'n_generators',
    'renewable_output': 'n_renewables',
    'load_curtailed': 'n_buses',
    'bus_angle': 'n_buses',
    'branch_flow': 'n_branches',
    'charge_power': 'n_storage',
    'discharge_power': 'n_storage',
    'stored_energy': 'n_storage',
}


def _array(data, key):
    return np.asarray(data[key], dtype=float)


def _network(data):
    n = data['n_buses']
    edges = np.asarray(data['branch_buses'], dtype=int).reshape(data['n_branches'], 2)
    neighbors = [set() for _ in range(n)]
    for a, b in edges:
        neighbors[a].add(b)
        neighbors[b].add(a)
    seen = set()
    components = []
    for root in range(n):
        if root in seen:
            continue
        buses = [root]
        seen.add(root)
        for bus in buses:
            for other in sorted(neighbors[bus]):
                if other not in seen:
                    seen.add(other)
                    buses.append(other)
        components.append(buses)
    return edges, neighbors, components


def _tol(a, b):
    return 1e-6 + 1e-6 * np.maximum(np.abs(a), np.abs(b))


def _report(errors, mask, label, entity, ids=None, first_period=0):
    for t, i in np.argwhere(mask):
        index = i if ids is None else ids[i]
        errors.append(f'{label} in period {t + first_period} for {entity} {index}.')


def _bounds(errors, x, low, high, label, entity, first_period=0):
    below = (x < low) & (low - x > _tol(x, low))
    above = (x > high) & (x - high > _tol(x, high))
    _report(errors, below, label + ' below minimum', entity, first_period=first_period)
    _report(errors, above, label + ' above maximum', entity, first_period=first_period)


def _previous(data, outputs):
    initial = data.get('initial_generator_output')
    if initial is None or len(initial) == 0:
        return 1, outputs[:-1]
    return 0, np.concatenate((np.asarray(initial, dtype=float)[None, :], outputs[:-1]), axis=0)


def _bus_ids(data, field):
    return np.asarray(data[field], dtype=int)


def check_solution(data, solution):
    errors = []
    x = {}
    periods = data['n_periods']
    for key, count in _WIDTH.items():
        shape = (periods, data[count])
        try:
            values = np.asarray(solution[key])
            if values.shape != shape or values.dtype.kind not in 'iuf':
                raise ValueError
            values = values.astype(float, copy=False)
            if not np.isfinite(values).all():
                raise ValueError
            x[key] = values
        except (KeyError, IndexError, TypeError, ValueError, OverflowError):
            errors.append(f'{key} must be a finite real array of shape {shape}.')
    if errors:
        return errors

    h = data['period_hours']
    p = x['generator_output']
    w = x['renewable_output']
    shed = x['load_curtailed']
    theta = x['bus_angle']
    flow = x['branch_flow']
    charge = x['charge_power']
    discharge = x['discharge_power']
    energy = x['stored_energy']
    edges, _, components = _network(data)
    a, b = edges.T
    refs = [buses[0] for buses in components]
    ref_angles = theta[:, refs]
    _report(errors, np.abs(ref_angles) > _tol(ref_angles, 0), 'Nonzero reference angle', 'bus', refs)

    expected_flow = _array(data, 'branch_flow_coefficient') * (theta[:, a] - theta[:, b] - _array(data, 'branch_phase_shift'))
    _report(errors, np.abs(flow - expected_flow) > _tol(flow, expected_flow), 'DC flow equation violated', 'branch')
    rating = np.asarray([np.inf if v is None or v == 0 else v for v in data['branch_flow_limit']], dtype=float)
    _bounds(errors, flow, -rating, rating, 'Branch flow', 'branch')

    supply = np.zeros_like(theta)
    np.add.at(supply.T, _bus_ids(data, 'generator_bus'), p.T)
    np.add.at(supply.T, _bus_ids(data, 'renewable_bus'), w.T)
    np.add.at(supply.T, _bus_ids(data, 'storage_bus'), (discharge - charge).T)
    required = _array(data, 'bus_load') - shed + _array(data, 'bus_shunt_demand')
    np.add.at(required.T, a, flow.T)
    np.add.at(required.T, b, -flow.T)
    _report(errors, np.abs(supply - required) > _tol(supply, required), 'Active power balance violated', 'bus')

    _bounds(errors, p, _array(data, 'generator_min_output'), _array(data, 'generator_max_output'), 'Conventional output', 'generator')
    _bounds(errors, w, 0, _array(data, 'renewable_availability'), 'Renewable output', 'renewable unit')
    _bounds(errors, shed, 0, _array(data, 'curtailable_load'), 'Curtailment', 'bus')
    first, prior_p = _previous(data, p)
    delta = p[first:] - prior_p
    _bounds(errors, delta, -h * _array(data, 'ramp_down_rate')[first:], h * _array(data, 'ramp_up_rate')[first:], 'Dispatch change', 'generator', first)

    _bounds(errors, charge, 0, _array(data, 'charge_limit'), 'Charge power', 'storage unit')
    _bounds(errors, discharge, 0, _array(data, 'discharge_limit'), 'Discharge power', 'storage unit')
    _bounds(errors, energy, _array(data, 'min_energy'), _array(data, 'max_energy'), 'Ending energy', 'storage unit')
    start = np.concatenate((_array(data, 'initial_energy')[None, :], energy[:-1]), axis=0)
    change = energy - start
    losses = _array(data, 'storage_loss_rate') * (start + energy) / 2
    expected_change = h * (_array(data, 'charge_efficiency') * charge - discharge / _array(data, 'discharge_efficiency') - losses)
    _report(errors, np.abs(change - expected_change) > _tol(change, expected_change), 'Storage energy conservation violated', 'storage unit')
    return errors


def solution_objective(data, solution):
    p = _array(solution, 'generator_output')
    coeff = _array(data, 'generation_cost_coefficients').reshape(data['n_periods'], data['n_generators'], 3)
    generation = (coeff[:, :, 0] * p + coeff[:, :, 1]) * p + coeff[:, :, 2]
    shedding = _array(solution, 'load_curtailed') * _array(data, 'curtailment_price')
    cost = data['period_hours'] * (generation.sum() + shedding.sum())
    first, prior = _previous(data, p)
    delta = p[first:] - prior
    cost += np.sum(_array(data, 'ramp_wear_coefficient')[first:] * delta * delta)
    cost += np.sum(_array(data, 'ramp_up_price')[first:] * np.maximum(delta, 0))
    cost += np.sum(_array(data, 'ramp_down_price')[first:] * np.maximum(-delta, 0))
    cost += np.dot(_array(data, 'initial_energy_price'), _array(data, 'initial_energy'))
    recoverable = _array(data, 'discharge_efficiency')[-1] * _array(solution, 'stored_energy')[-1]
    return float(cost - np.dot(_array(data, 'terminal_energy_price'), recoverable))


def _item(data, field, *indices):
    try:
        value = data[field]
        for index in indices:
            value = value[index]
        return value
    except (KeyError, IndexError, TypeError):
        return None


def _number(value):
    return isinstance(value, (int, float, np.integer, np.floating)) and not isinstance(value, (bool, np.bool_)) and math.isfinite(value)


def _valid_bus(value, n):
    return isinstance(value, (int, np.integer)) and not isinstance(value, (bool, np.bool_)) and 0 <= value < n


def _length(value):
    try:
        return len(value)
    except TypeError:
        return 0


def _near(a, b):
    return abs(a - b) <= 1e-6 + 1e-6 * max(abs(a), abs(b))


def check_objects(data):
    errors = []
    n = data['n_buses']
    periods = data['n_periods']
    for s in range(max(data['n_storage'], _length(data.get('storage_bus')))):
        faults = []
        if s >= data['n_storage'] or not _valid_bus(_item(data, 'storage_bus', s), n):
            faults.append('missing or invalid electrical connection')
        for t in range(periods):
            low = _item(data, 'min_energy', t, s)
            high = _item(data, 'max_energy', t, s)
            if not (_number(low) and _number(high) and (low <= high or _near(low, high))):
                faults.append(f'missing or inconsistent energy capacity in period {t}')
            for field in ('charge_limit', 'discharge_limit', 'charge_efficiency', 'discharge_efficiency', 'storage_loss_rate'):
                value = _item(data, field, t, s)
                valid = _number(value) and value >= 0
                if valid and field.endswith('efficiency'):
                    valid = 0 < value <= 1
                if not valid:
                    faults.append(f'missing or invalid {field} in period {t}')
        if faults:
            errors.append(f'Storage unit {s} has ' + ', '.join(faults) + '.')

    for r in range(max(data['n_renewables'], _length(data.get('renewable_type')))):
        technology = _item(data, 'renewable_type', r)
        if r >= data['n_renewables'] or technology not in ('wind', 'solar'):
            errors.append(f'Renewable unit {r} lacks a valid declared technology or unit index for identifying wind farms.')
            continue
        if technology != 'wind':
            continue
        faults = []
        if not _valid_bus(_item(data, 'renewable_bus', r), n):
            faults.append('missing or invalid generator connection')
        for t in range(periods):
            forecasts = _item(data, 'wind_forecasts', t, r)
            wind = _item(data, 'available_wind', t, r)
            maximum = _item(data, 'renewable_availability', t, r)
            valid = isinstance(forecasts, (list, tuple, np.ndarray)) and _length(forecasts) > 0
            if valid:
                valid = all(_number(v) and v >= 0 for v in forecasts)
            if valid:
                mean = math.fsum(forecasts) / len(forecasts)
                valid = _number(wind) and _number(maximum) and wind >= 0 and maximum >= 0 and _near(wind, mean) and _near(maximum, wind)
            if not valid:
                faults.append(f'missing or inconsistent forecast-dependent maximum in period {t}')
        if faults:
            errors.append(f'Wind farm {r} has ' + ', '.join(faults) + '.')

    for t in range(max(periods, _length(data.get('curtailable_load')))):
        row = _item(data, 'curtailable_load', t)
        for b in range(max(n, _length(row))):
            offered = _item(data, 'curtailable_load', t, b)
            demand = _item(data, 'bus_load', t, b)
            valid = t < periods and b < n and _number(offered) and offered >= 0
            if valid and offered > 0:
                valid = _number(demand) and demand > 0 and (offered <= demand or _near(offered, demand))
            if not valid:
                errors.append(f'Curtailable demand at bus {b} in period {t} must identify a nonnegative portion of active demand withdrawn at that bus.')
    return errors


def _routing(data, neighbors):
    # Allocate each bus's demand among the closest conventional generation sites.
    n = data['n_buses']
    generator_bus = _bus_ids(data, 'generator_bus')
    sites = sorted(set(generator_bus))
    nearest = [set() for _ in range(n)]
    depth = [-1] * n
    queue = sites.copy()
    for b in sites:
        nearest[b].add(b)
        depth[b] = 0
    for b in queue:
        for other in sorted(neighbors[b]):
            if depth[other] == -1:
                depth[other] = depth[b] + 1
                queue.append(other)
            if depth[other] == depth[b] + 1:
                nearest[other].update(nearest[b])
    weights = np.zeros((len(generator_bus), n))
    at_site = {b: np.flatnonzero(generator_bus == b) for b in sites}
    for b, choices in enumerate(nearest):
        for site in choices:
            units = at_site[site]
            weights[units, b] = 1.0 / (len(choices) * len(units))
    return weights


def _draw(rng, n):
    return np.asarray([rng.random() for _ in range(n)], dtype=float)


def _balance(preferred, low, high, target):
    x = np.clip(preferred, low, high)
    gap = target - x.sum()
    room = high - x if gap >= 0 else x - low
    available = room.sum()
    if abs(gap) > available + 1e-8:
        return None
    if available > 0 and gap != 0:
        if np.isinf(available):
            room = np.isinf(room).astype(float)
            available = room.sum()
        x = np.clip(x + gap * (room / available), low, high)
    return x


def _storage_range(d, t, start, h, cycle):
    # Positive net power delivers energy to the grid. Cycle is common to both powers.
    eta_in = d['charge_efficiency'][t]
    eta_out = d['discharge_efficiency'][t]
    half = h * d['storage_loss_rate'][t] / 2
    base = (1 - half) * start + h * (eta_in - 1 / eta_out) * cycle
    def net_at(end):
        withdrawal = (base - (1 + half) * end) / h
        return np.where(withdrawal >= 0, withdrawal * eta_out, withdrawal / eta_in)
    low = np.maximum(cycle - d['charge_limit'][t], net_at(d['max_energy'][t]))
    high = np.minimum(d['discharge_limit'][t] - cycle, net_at(d['min_energy'][t]))
    return low, high


def _construct(data, d, rng, strength, routing, groups, unit_bus, network, gen_low, gen_high):
    periods = data['n_periods']
    n = data['n_buses']
    ng = data['n_generators']
    nr = data['n_renewables']
    ns = data['n_storage']
    h = data['period_hours']
    gbus, rbus, sbus = (d[k] for k in ('generator_bus', 'renewable_bus', 'storage_bus'))
    a, b, free, inverse, shift_injection = network
    prior = data.get('initial_generator_output')
    start = d['initial_energy']
    result = {k: [] for k in _WIDTH}
    for t in range(periods):
        low, high = gen_low[t], gen_high[t]
        if prior is not None and len(prior):
            low = np.maximum(low, prior - h * d['ramp_down_rate'][t])
            high = np.minimum(high, prior + h * d['ramp_up_rate'][t])
        cycle = strength * 0.04 * _draw(rng, ns) * np.minimum(d['charge_limit'][t], d['discharge_limit'][t])
        sl, su = _storage_range(d, t, start, h, cycle)
        if np.any(sl > su):
            cycle = np.zeros(ns)
            sl, su = _storage_range(d, t, start, h, cycle)
        lower = np.concatenate((low, np.zeros(nr + n), sl))
        upper = np.concatenate((high, d['renewable_availability'][t], d['curtailable_load'][t], su))
        if np.any(lower > upper + 1e-9):
            return None
        renewable = strength * _draw(rng, nr) * d['renewable_availability'][t]
        shed = strength * _draw(rng, n) * d['curtailable_load'][t]
        net = np.clip(0, sl, su) + strength * (sl + _draw(rng, ns) * (su - sl) - np.clip(0, sl, su))
        demand = d['bus_load'][t] + d['bus_shunt_demand']
        residual = demand - shed
        np.add.at(residual, rbus, -renewable)
        np.add.at(residual, sbus, -net)
        generation = (routing @ residual) * (1 + strength * 0.2 * (2 * _draw(rng, ng) - 1))
        dispatch = np.concatenate((generation, renewable, shed, net))
        for buses, units in groups:
            balanced = _balance(dispatch[units], lower[units], upper[units], demand[buses].sum())
            if balanced is None:
                return None
            dispatch[units] = balanced
        p, w, shed, net = np.split(dispatch, [ng, ng + nr, ng + nr + n])
        charge = cycle + np.maximum(-net, 0)
        discharge = cycle + np.maximum(net, 0)
        half = h * d['storage_loss_rate'][t] / 2
        energy = ((1 - half) * start + h * (d['charge_efficiency'][t] * charge - discharge / d['discharge_efficiency'][t])) / (1 + half)
        injection = -demand
        np.add.at(injection, unit_bus, dispatch)
        theta = np.zeros(n)
        theta[free] = inverse @ (injection + shift_injection)[free]
        flow = d['branch_flow_coefficient'] * (theta[a] - theta[b] - d['branch_phase_shift'])
        rows = (p, w, shed, theta, flow, charge, discharge, energy)
        for field, row in zip(_WIDTH, rows):
            result[field].append(row.tolist())
        prior, start = p, energy
    return result


def random_solutions(data, seed, count):
    if count <= 0:
        return []
    rng = random.Random(seed)
    edges, neighbors, components = _network(data)
    n = data['n_buses']
    routing = _routing(data, neighbors)
    fields = ('generator_min_output', 'generator_max_output', 'ramp_up_rate', 'ramp_down_rate', 'bus_load', 'bus_shunt_demand', 'renewable_availability', 'curtailable_load', 'charge_limit', 'discharge_limit', 'min_energy', 'max_energy', 'initial_energy', 'storage_loss_rate', 'charge_efficiency', 'discharge_efficiency', 'branch_flow_coefficient', 'branch_phase_shift')
    d = {k: _array(data, k) for k in fields}
    for k in ('generator_bus', 'renewable_bus', 'storage_bus'):
        d[k] = _bus_ids(data, k)
    unit_bus = np.concatenate((d['generator_bus'], d['renewable_bus'], np.arange(n), d['storage_bus']))
    groups = [(buses, np.flatnonzero(np.isin(unit_bus, buses))) for buses in components]
    a, b = edges.T
    coefficient = d['branch_flow_coefficient']
    laplacian = np.zeros((n, n))
    np.add.at(laplacian, (a, a), coefficient)
    np.add.at(laplacian, (b, b), coefficient)
    np.add.at(laplacian, (a, b), -coefficient)
    np.add.at(laplacian, (b, a), -coefficient)
    shift = coefficient * d['branch_phase_shift']
    shift_injection = np.zeros(n)
    np.add.at(shift_injection, a, shift)
    np.add.at(shift_injection, b, -shift)
    free = np.asarray([i for buses in components for i in buses[1:]], dtype=int)
    reduced = laplacian[np.ix_(free, free)]
    inverse = np.linalg.pinv(reduced, hermitian=True) if len(free) else reduced
    network = (a, b, free, inverse, shift_injection)
    gen_low = d['generator_min_output'].copy()
    gen_high = d['generator_max_output'].copy()
    h = data['period_hours']
    for t in range(data['n_periods'] - 1, 0, -1):
        gen_low[t - 1] = np.maximum(gen_low[t - 1], gen_low[t] - h * d['ramp_up_rate'][t])
        gen_high[t - 1] = np.minimum(gen_high[t - 1], gen_high[t] + h * d['ramp_down_rate'][t])
    results = []
    for attempt in range(max(14, 3 * count)):
        if attempt == 1:
            strength = 0.0
        else:
            strength = rng.uniform(0.2, 1.0) * (0.8, 0.3, 0.06, 0.004)[attempt % 4]
        candidate = _construct(data, d, rng, strength, routing, groups, unit_bus, network, gen_low, gen_high)
        if candidate is not None and candidate not in results and not check_solution(data, candidate):
            results.append(candidate)
            if len(results) == count:
                break
    if 2 <= len(results) < count:
        left, right = results[:2]
        for _ in range(count - len(results)):
            fraction = rng.random()
            point = {k: ((1 - fraction) * np.asarray(left[k]) + fraction * np.asarray(right[k])).tolist() for k in _WIDTH}
            if point not in results and not check_solution(data, point):
                results.append(point)
    return results
