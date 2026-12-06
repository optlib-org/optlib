import math
import random
import numpy as np

OBJECTIVE_SENSE = 'minimize'
ABS_TOL = 1e-6
REL_TOL = 1e-6


def _sequence(value):
    return isinstance(value, (list, tuple)) or (isinstance(value, np.ndarray) and value.ndim > 0)


def _item(values, index):
    if _sequence(values) and 0 <= index < len(values):
        return values[index]
    return None


def _integer(value):
    return isinstance(value, (int, np.integer)) and not isinstance(value, (bool, np.bool_))


def _nonnegative(value):
    return (isinstance(value, (int, float, np.integer, np.floating))
            and not isinstance(value, (bool, np.bool_))
            and math.isfinite(value) and value >= 0)


def _resource_row(row, size):
    return (_integer(size) and size >= 0 and _sequence(row) and len(row) == size
            and all(_integer(value) and value > 0 for value in row))


def _horizon(data):
    minutes = data.get('period_minutes')
    if _integer(minutes) and minutes > 0 and 1440 % minutes == 0:
        return 1440 // int(minutes)
    return None


def check_objects(data):
    issues = []
    horizon = _horizon(data)
    resources = data.get('num_resources')
    for kind in ('task', 'server'):
        names = data.get(kind + 's')
        declared = data.get('num_' + kind + 's')
        size = len(names) if _sequence(names) else 0
        if not _integer(declared) or declared < 0 or declared != size or not _sequence(names):
            issues.append(f'The {kind} identifiers and declared count must describe the same objects.')
        for i in range(max(size, int(declared) if _integer(declared) else 0)):
            name = _item(names, i)
            label = f'{kind.capitalize()} {name!r} (index {i})' if name is not None else f'{kind.capitalize()} at index {i}'
            if kind == 'task':
                duration = _item(data.get('durations'), i)
                earliest = _item(data.get('earliest_starts'), i)
                latest = _item(data.get('latest_ends'), i)
                if not (all(_integer(v) for v in (duration, earliest, latest)) and horizon is not None
                        and duration > 0 and 0 <= earliest <= latest - duration and latest <= horizon):
                    issues.append(f'{label} needs a positive integer duration and a within-day integer window that fits it.')
                needs = _item(data.get('resource_needs'), i)
                power = _item(data.get('task_power_kw'), i)
                if not (_resource_row(needs, resources) and _nonnegative(power)):
                    issues.append(f'{label} needs positive integer demands for every resource and a constant nonnegative power.')
            else:
                capacities = _item(data.get('resource_capacities'), i)
                idle = _item(data.get('idle_power_kw'), i)
                if not (_resource_row(capacities, resources) and _nonnegative(idle)):
                    issues.append(f'{label} needs positive integer capacities for every resource and nonnegative idle power.')
                if not all(_nonnegative(_item(data.get(key), i)) for key in ('startup_costs', 'shutdown_costs')):
                    issues.append(f'{label} needs a fixed nonnegative cost for each switching direction.')
    return issues


def _field(solution, key, size, issues):
    values = solution.get(key) if isinstance(solution, dict) else None
    if not _sequence(values) or len(values) != size:
        issues.append(f'{key} must have {size} entries on its first axis.')
        return None
    return values


def _bits(values, shape, label, issues):
    try:
        raw = np.asarray(values)
    except (TypeError, ValueError, OverflowError):
        raw = None
    if raw is None or raw.shape != shape:
        issues.append(f'{label} must have shape {shape}.')
        return None
    if raw.dtype.kind not in 'biuf':
        issues.append(f'{label} must contain numeric binary indicators.')
        return None
    raw = raw.astype(float, copy=False)
    bits = raw > 0.5
    error = np.abs(raw - bits)
    tolerance = ABS_TOL + REL_TOL * np.maximum(np.abs(raw), bits)
    if not np.all(np.isfinite(raw) & (error <= tolerance)):
        issues.append(f'{label} contains a value outside the tolerance of both 0 and 1.')
        return None
    return raw, bits


def _states(solution, key, servers, horizon, issues):
    rows = _field(solution, key, servers, issues)
    states = []
    for m in range(servers):
        parsed = None if rows is None else _bits(rows[m], (horizon,), f'{key}[{m}]', issues)
        states.append(None if parsed is None else parsed[1])
    return states


def check_solution(data, solution):
    issues = []
    horizon = _horizon(data)
    if horizon is None or data.get('num_periods') != horizon:
        return ['The period count and resolution must describe one 1440-minute day.']
    jobs, servers, resources = data['num_tasks'], data['num_servers'], data['num_resources']
    running = _states(solution, 'server_running', servers, horizon, issues)
    startups = _states(solution, 'server_startups', servers, horizon, issues)
    shutdowns = _states(solution, 'server_shutdowns', servers, horizon, issues)
    for m, on in enumerate(running):
        if on is None:
            continue
        previous = np.r_[False, on[:-1]]
        following = np.r_[on[1:], False]
        for events, expected, name in ((startups[m], on & ~previous, 'start-up'),
                                      (shutdowns[m], on & ~following, 'shut-down')):
            if events is not None:
                for t in np.flatnonzero(events != expected):
                    issues.append(f'Server {m} has an incorrect {name} indicator in period {t}.')

    starts = _field(solution, 'task_starts', jobs, issues)
    changes = np.zeros((servers, horizon + 1, resources), dtype=float)
    for j in range(jobs):
        if starts is None:
            break
        if servers == 0 and _sequence(starts[j]) and len(starts[j]) == 0:
            issues.append(f'Task {j} must start exactly once.')
            continue
        parsed = _bits(starts[j], (servers, horizon), f'task_starts[{j}]', issues)
        if parsed is None:
            continue
        raw, selected = parsed
        total = float(raw.sum())
        if np.count_nonzero(selected) != 1 or abs(total - 1) > ABS_TOL + REL_TOL * max(1, abs(total)):
            issues.append(f'Task {j} must start exactly once.')
        for m, start in zip(*np.nonzero(selected)):
            end = int(start) + data['durations'][j]
            if start < data['earliest_starts'][j]:
                issues.append(f'Task {j} starts before its release on server {m} in period {start}.')
            if end > data['latest_ends'][j] or end > horizon:
                issues.append(f'Task {j} starting at {start} on server {m} finishes too late.')
            stop = min(end, horizon)
            on = running[m]
            if on is not None and not on[start:stop].all():
                first_off = start + np.flatnonzero(~on[start:stop])[0]
                issues.append(f'Server {m} is off during task {j} in period {first_off}.')
            changes[m, start] += data['resource_needs'][j]
            changes[m, stop] -= data['resource_needs'][j]
    for m in range(servers):
        load = np.cumsum(changes[m, :horizon], axis=0)
        capacity = np.asarray(data['resource_capacities'][m])
        excess = load - capacity
        tolerance = ABS_TOL + REL_TOL * np.maximum(np.abs(load), np.abs(capacity))
        for t, r in zip(*np.nonzero(excess > tolerance)):
            issues.append(f'Server {m} uses {load[t, r]:g} units of resource {r} in period {t}, exceeding capacity {capacity[r]}.')
    return issues


def _bill(data, solution, prices):
    hours = data['period_minutes'] / 60.0
    terms = []
    for j in range(data['num_tasks']):
        selected = np.asarray(solution['task_starts'][j]) > 0.5
        for m, start in np.argwhere(selected):
            end = start + data['durations'][j]
            terms.append(hours * data['task_power_kw'][j] * math.fsum(prices[start:end]))
    for m in range(data['num_servers']):
        on = np.asarray(solution['server_running'][m]) > 0.5
        terms.append(hours * data['idle_power_kw'][m] * math.fsum(prices[t] for t in np.flatnonzero(on)))
        for key, costs in (('server_startups', 'startup_costs'), ('server_shutdowns', 'shutdown_costs')):
            events = np.asarray(solution[key][m]) > 0.5
            terms.append(data[costs][m] * int(np.count_nonzero(events)))
    return float(math.fsum(terms))


def solution_objective(data, solution):
    return _bill(data, solution, data['forecast_prices'])


def realized_cost(data, solution):
    return _bill(data, solution, data['actual_prices'])


def _place(data, rng, attempt):
    jobs, servers, horizon = data['num_tasks'], data['num_servers'], data['num_periods']
    capacities = np.asarray(data['resource_capacities'], dtype=float).reshape(servers, data['num_resources'])
    remaining = np.broadcast_to(capacities[:, None, :], (servers, horizon, data['num_resources'])).copy()
    duration = data['durations']
    first = data['earliest_starts']
    latest = data['latest_ends']
    needs = data['resource_needs']
    order = list(range(jobs))
    rng.shuffle(order)
    if attempt % 3 == 0:
        order.sort(key=lambda j: (latest[j] - first[j] - duration[j], -duration[j] * sum(needs[j])))
    elif attempt % 3 == 1:
        order.sort(key=lambda j: (first[j], -duration[j]))
    else:
        order.sort(key=lambda j: -duration[j] * sum(needs[j]) * rng.uniform(0.7, 1.3))
    placements = [None] * jobs
    for j in order:
        length = duration[j]
        window = remaining[:, first[j]:latest[j], :]
        demand = np.asarray(needs[j])
        blocked = np.any(window < demand, axis=2)
        prefix = np.pad(np.cumsum(blocked, axis=1), ((0, 0), (1, 0)))
        machines, offsets = np.nonzero(prefix[:, length:] == prefix[:, :-length])
        if len(machines) == 0:
            return None
        # Sample legal placements and favor the one leaving the most headroom.
        candidates = rng.sample(range(len(machines)), min(6, len(machines)))
        def headroom(i):
            m, offset = machines[i], offsets[i]
            free = window[m, offset:offset + length] - demand
            return float(np.min(free / capacities[m])) if free.size else 0.0
        chosen = max(candidates, key=headroom)
        m = int(machines[chosen])
        start = first[j] + int(offsets[chosen])
        remaining[m, start:start + length] -= demand
        placements[j] = (m, start)
    return placements


def _operating_plan(data, placements, rng, minimal):
    servers, horizon = data['num_servers'], data['num_periods']
    on = np.zeros((servers, horizon), dtype=bool)
    for j, (m, start) in enumerate(placements):
        on[m, start:start + data['durations'][j]] = True
    if not minimal:
        probability = rng.uniform(0.1, 0.9)
        for m, t in zip(*np.nonzero(~on)):
            on[m, t] = rng.random() < probability
    return on


def _encode(data, placements, on):
    servers, horizon = data['num_servers'], data['num_periods']
    starts = []
    for m, t in placements:
        block = [[0] * horizon for _ in range(servers)]
        block[m][t] = 1
        starts.append(block)
    padded = np.pad(on, ((0, 0), (1, 1)), constant_values=False)
    return {'task_starts': starts, 'server_running': on.astype(int).tolist(),
            'server_startups': (on & ~padded[:, :-2]).astype(int).tolist(),
            'server_shutdowns': (on & ~padded[:, 2:]).astype(int).tolist()}


def random_solutions(data, seed, count):
    if count <= 0 or check_objects(data) or _horizon(data) != data.get('num_periods'):
        return []
    rng = random.Random(seed)
    results = []
    seen = set()
    previous = None
    for attempt in range(max(32, 5 * count)):
        placements = _place(data, rng, attempt)
        if placements is None:
            if previous is None:
                continue
            placements = previous
        previous = placements
        on = _operating_plan(data, placements, rng, minimal=not results)
        signature = (tuple(placements), on.tobytes())
        if signature in seen:
            continue
        candidate = _encode(data, placements, on)
        if not check_solution(data, candidate):
            results.append(candidate)
            seen.add(signature)
            if len(results) == count:
                break
    return results
