import math
import random
from collections import defaultdict, deque
import numpy as np

OBJECTIVE_SENSE = 'minimize'


def _sequence(value):
    return isinstance(value, (list, tuple)) or (isinstance(value, np.ndarray) and value.ndim > 0)


def _integer(value):
    return isinstance(value, (int, np.integer)) and not isinstance(value, (bool, np.bool_))


def _number(value):
    if not isinstance(value, (int, float, np.integer, np.floating)) or isinstance(value, (bool, np.bool_)):
        return False
    try:
        return math.isfinite(value)
    except OverflowError:
        return False


def _le(a, b):
    return math.isfinite(a) and math.isfinite(b) and a - b <= 1e-6 + 1e-6 * max(abs(a), abs(b))


def _equal(a, b):
    return _le(a, b) and _le(b, a)


def _sizes(data):
    values = [data.get(key) for key in ('num_junctions', 'num_links', 'horizon_cycles')]
    if not all(_integer(v) and v >= 0 for v in values):
        raise ValueError('Junction, link and horizon counts must be nonnegative integers.')
    return tuple(int(v) for v in values)


def _item(seq, i):
    return seq[i] if _sequence(seq) and 0 <= i < len(seq) else None


def _ids(row):
    return (_sequence(row) and all(_integer(i) or isinstance(i, str) for i in row)
            and len(set(row)) == len(row))


def _check_length(row, size, name, errors):
    if not _sequence(row) or len(row) != size:
        errors.append(f'{name} must have {size} entries.')
        return False
    return True


def check_objects(data):
    try:
        junctions, links, cycles = _sizes(data)
    except (AttributeError, ValueError) as exc:
        return [str(exc)]
    errors = []
    endpoints = data.get('links')
    plans = data.get('stages_by_junction')
    rights = data.get('right_of_way_stages')
    losses = data.get('lost_seconds')
    tables = data.get('turning_rates')
    for rows, expected, name in ((endpoints, links, 'links'), (plans, junctions, 'stages_by_junction'),
                                 (rights, links, 'right_of_way_stages'), (losses, junctions, 'lost_seconds'),
                                 (tables, cycles, 'turning_rates')):
        _check_length(rows, expected, name, errors)
    geometry = data.get('network_geometry')
    coords = geometry.get('coordinates') if isinstance(geometry, dict) else None
    valid_links = []
    for z in range(links):
        pair = _item(endpoints, z)
        valid = (_sequence(pair) and len(pair) == 2 and all(_integer(i) for i in pair)
                 and pair[0] >= 0 and 0 <= pair[1] < junctions)
        if valid and _sequence(coords):
            valid = max(pair) < len(coords)
        valid_links.append(valid)
        if not valid:
            errors.append(f'Directed road link {z} needs an upstream node and a downstream signalized junction in travel order.')
    for j in range(junctions):
        if not _ids(_item(plans, j)):
            errors.append(f'Junction stage plan {j} needs one fixed set of distinct stage identifiers.')
        loss = _item(losses, j)
        if not _number(loss) or loss < 0:
            errors.append(f'Junction stage plan {j} needs one fixed nonnegative lost time per cycle.')
    for z in range(links):
        row = _item(rights, z)
        local = _item(plans, endpoints[z][1]) if valid_links[z] else None
        if not _ids(row) or not _ids(local) or not set(row).issubset(local):
            errors.append(f'Right-of-way set for link {z} must identify distinct stages at its downstream junction.')
            continue
        # The supplied synthetic grid labels stage 0 horizontal and stage 1 vertical.
        if geometry is not None and set(local) == {0, 1}:
            a, b = (_item(coords, node) for node in endpoints[z])
            if not all(_sequence(p) and len(p) == 2 and all(_number(v) for v in p) for p in (a, b)):
                errors.append(f'Right-of-way set for link {z} lacks coordinates for checking its grid approach.')
                continue
            dx, dy = b[0] - a[0], b[1] - a[1]
            expected = {0} if dx != 0 and dy == 0 else {1} if dx == 0 and dy != 0 else None
            if expected is None or set(row) != expected:
                errors.append(f'Right-of-way set for link {z} disagrees with its horizontal or vertical grid approach.')
    for k in range(cycles):
        table = _item(tables, k)
        _check_length(table, links, f'turning_rates[{k}]', errors)
        for w in range(links):
            row = _item(table, w)
            if not isinstance(row, dict):
                errors.append(f'Turning movements from link {w} in cycle {k} lack a destination-to-fraction mapping.')
                continue
            for key, fraction in row.items():
                label = f'Turning movement {w} to {key} in cycle {k}'
                if not _number(fraction):
                    errors.append(f'{label} lacks a finite turning fraction.')
                    continue
                if fraction == 0:
                    continue
                try:
                    z = int(key)
                    valid_key = (_integer(key) or (isinstance(key, str) and key == str(z)))
                except (TypeError, ValueError, OverflowError):
                    z, valid_key = -1, False
                if not (valid_key and 0 <= z < links and valid_links[w] and valid_links[z]
                        and endpoints[w][1] == endpoints[z][0]):
                    errors.append(f'{label} needs two links that meet head to tail at the same junction.')
    return errors


def _layout(data):
    junctions, links, _ = _sizes(data)
    endpoints = data['links']
    plans = data['stages_by_junction']
    positions = [{stage: i for i, stage in enumerate(plans[j])} for j in range(junctions)]
    from_node = defaultdict(list)
    approaches = [[] for _ in range(junctions)]
    stage_positions = []
    for z in range(links):
        u, j = endpoints[z]
        if not (_integer(u) and u >= 0 and _integer(j) and 0 <= j < junctions):
            raise ValueError(f'Invalid endpoints for link {z}.')
        from_node[u].append(z)
        approaches[j].append(z)
        stage_positions.append(tuple(positions[j][s] for s in dict.fromkeys(data['right_of_way_stages'][z])))
    successors = [from_node[endpoints[w][1]] for w in range(links)]
    return approaches, stage_positions, successors


def _routes(data, k, successors):
    # Coefficients map discharged vehicles to vehicles retained by each receiving link.
    rates = data['turning_rates'][k]
    exits = data['exit_rates']
    routes = []
    for w, destinations in enumerate(successors):
        row = rates[w]
        moves = []
        for z in destinations:
            fraction = row.get(str(z), row.get(z, 0.0))
            if fraction:
                moves.append((z, float(fraction) * (1.0 - float(exits[z]))))
        routes.append(moves)
    return routes


def _next_state(base, sent, routes):
    state = [x - out for x, out in zip(base, sent)]
    for w, moves in enumerate(routes):
        for z, retained in moves:
            state[z] += retained * sent[w]
    return state


def _vector(row, size, name, errors):
    if _check_length(row, size, name, errors):
        for i, value in enumerate(row):
            if not _number(value):
                errors.append(f'{name}[{i}] must be a finite real number.')


def check_solution(data, solution):
    errors = []
    if not isinstance(solution, dict):
        return ['The solution must contain the three indexed control and state fields.']
    try:
        junctions, links, cycles = _sizes(data)
        local = data['stages_by_junction']
        stages = solution.get('stage_green_seconds')
        greens = solution.get('link_green_seconds')
        queues = solution.get('link_queues')
        if _check_length(stages, cycles, 'stage_green_seconds', errors):
            for k, cycle_stages in enumerate(stages):
                if _check_length(cycle_stages, junctions, f'stage_green_seconds[{k}]', errors):
                    for j, row in enumerate(cycle_stages):
                        _vector(row, len(local[j]), f'stage_green_seconds[{k}][{j}]', errors)
        for rows, steps, name in ((greens, cycles, 'link_green_seconds'), (queues, cycles + 1, 'link_queues')):
            if _check_length(rows, steps, name, errors):
                for k, row in enumerate(rows):
                    _vector(row, links, f'{name}[{k}]', errors)
        if errors:
            return errors
        approaches, rights, successors = _layout(data)
        cycle = float(data['cycle_seconds'])
        for k, state in enumerate(queues):
            for z, value in enumerate(state):
                x = float(value)
                if not (_le(0.0, x) and _le(x, data['storage_capacities'][z])):
                    errors.append(f'Queue on link {z} at state time {k} violates its storage bounds.')
                if k == 0 and not _equal(x, data['initial_queues'][z]):
                    errors.append(f'Queue on link {z} at state time 0 differs from its measured initial queue.')
        for k in range(cycles):
            for j, incoming in enumerate(approaches):
                row = stages[k][j]
                total = sum(float(v) for v in row)
                budget = cycle - data['lost_seconds'][j]
                if not _le(total, budget):
                    errors.append(f'Junction {j} exceeds its available green time in cycle {k}.')
                elif not data['allow_all_red_slack'] and not _le(budget, total):
                    errors.append(f'Junction {j} leaves green time unallocated in full-allocation cycle {k}.')
                for i, value in enumerate(row):
                    lower = max(0.0, data['minimum_green_seconds'][j][i])
                    if not _le(lower, float(value)):
                        errors.append(f'Stage {local[j][i]} at junction {j} falls below its minimum green in cycle {k}.')
                for z in incoming:
                    available = sum(float(row[i]) for i in rights[z])
                    value = float(greens[k][z])
                    if not (_le(0.0, value) and _le(value, available)):
                        errors.append(f'Effective green on link {z} is outside its right-of-way bounds in cycle {k}.')
            # Since T = C, T times average outflow equals G times saturation flow.
            sent = [float(greens[k][z]) * data['saturation_flows'][k][z] for z in range(links)]
            base = [float(queues[k][z]) + cycle * data['demand_flows'][k][z] for z in range(links)]
            expected = _next_state(base, sent, _routes(data, k, successors))
            for z, target in enumerate(expected):
                if not _equal(float(queues[k + 1][z]), target):
                    errors.append(f'Link {z} violates vehicle conservation from state time {k} to {k + 1}.')
    except (KeyError, IndexError, AttributeError, TypeError, ValueError, OverflowError) as exc:
        errors.append(f'The required problem data could not be used ({exc}).')
    return errors


def solution_objective(data, solution):
    _, links, cycles = _sizes(data)
    queues = solution['link_queues']
    caps = data['storage_capacities']
    return 0.5 * math.fsum(float(queues[k][z]) ** 2 / caps[z] for k in range(cycles + 1) for z in range(links))


def _balanced_flow(arrivals, routes):
    # Seek discharges that offset demand and routed inflow, preserving the current queues.
    indegree = [0] * len(routes)
    for moves in routes:
        for z, retained in moves:
            if retained:
                indegree[z] += 1
    ready = deque(w for w, degree in enumerate(indegree) if degree == 0)
    flow = arrivals.copy()
    while ready:
        w = ready.popleft()
        for z, retained in routes[w]:
            if retained:
                flow[z] += retained * flow[w]
                indegree[z] -= 1
                if indegree[z] == 0:
                    ready.append(z)
    cyclic = [w for w, degree in enumerate(indegree) if degree]
    if cyclic:
        fixed = flow.copy()
        for _ in range(200):
            updated = fixed.copy()
            for w in cyclic:
                for z, retained in routes[w]:
                    updated[z] += retained * flow[w]
            change = max(abs(updated[w] - flow[w]) for w in cyclic)
            flow = updated
            if change < 1e-10:
                break
    return flow


def _stage_plan(data, approaches, rights, desired, sat, rng):
    plan = []
    available = [0.0] * len(desired)
    for j, incoming in enumerate(approaches):
        lower = [max(0.0, float(v)) for v in data['minimum_green_seconds'][j]]
        row = lower.copy()
        budget = data['cycle_seconds'] - data['lost_seconds'][j]
        # Serve restrictive approaches first. A green second serves all links in the stage.
        popularity = [0] * len(row)
        for z in incoming:
            for i in rights[z]:
                popularity[i] += 1
        for z in sorted(incoming, key=lambda link: len(rights[link])):
            ids = rights[z]
            if ids and sat[z] > 0:
                extra = desired[z] / sat[z] - sum(row[i] for i in ids)
                if extra > 0:
                    i = max(ids, key=lambda index: popularity[index])
                    row[i] += extra
        free = budget - sum(row)
        if free < 0:
            added = sum(v - m for v, m in zip(row, lower))
            if added > 0:
                scale = max(0.0, (budget - sum(lower)) / added)
                row = [m + scale * (v - m) for v, m in zip(row, lower)]
        elif row and free > 0:
            if data['allow_all_red_slack']:
                free *= rng.random()
            weights = [rng.expovariate(1.0) + 1e-12 for _ in row]
            total = sum(weights)
            row = [v + free * weight / total for v, weight in zip(row, weights)]
        plan.append(row)
        for z in incoming:
            available[z] = sum(row[i] for i in rights[z])
    return plan, available


def _effects(routes):
    columns = []
    parents = [[] for _ in routes]
    for w, moves in enumerate(routes):
        column = {w: -1.0}
        for z, retained in moves:
            column[z] = column.get(z, 0.0) + retained
            if z != w and retained > 0:
                parents[z].append((w, retained))
        columns.append(column)
    return columns, parents


def _change(w, delta, sent, state, columns):
    sent[w] += delta
    for z, coefficient in columns[w].items():
        state[z] += coefficient * delta


def _fit_cycle(base, caps, limits, routes, columns, parents, desired, mode, vary, rng):
    if mode == 0:
        sent = [min(limit, max(0.0, target)) for limit, target in zip(limits, desired)]
    elif mode == 1:
        sent = limits.copy()
    else:
        sent = [0.0] * len(base)
    state = _next_state(base, sent, routes)
    order = list(range(len(base)))
    rng.shuffle(order)
    for _ in range(100):
        if all(-1e-9 <= x <= cap + 1e-9 for x, cap in zip(state, caps)):
            break
        changed = False
        for z in order:
            own = -columns[z][z]
            if state[z] < 0 and own > 0:
                delta = -min(sent[z], -state[z] / own)
            elif state[z] > caps[z] and own > 0:
                delta = min(limits[z] - sent[z], (state[z] - caps[z]) / own)
            else:
                delta = 0.0
            if abs(delta) > 1e-13:
                _change(z, delta, sent, state, columns)
                changed = True
            if state[z] > caps[z] + 1e-10:
                for w, retained in parents[z]:
                    reduction = min(sent[w], (state[z] - caps[z]) / retained)
                    if reduction > 1e-13:
                        _change(w, -reduction, sent, state, columns)
                        changed = True
                    if state[z] <= caps[z] + 1e-10:
                        break
        if not changed:
            break
    if not all(_le(0.0, x) and _le(x, cap) for x, cap in zip(state, caps)):
        return None
    if vary:
        # Intersect the allowable changes in one discharge with every affected storage bound.
        for w in order:
            lo, hi = -sent[w], limits[w] - sent[w]
            for z, coefficient in columns[w].items():
                if coefficient:
                    a = -state[z] / coefficient
                    b = (caps[z] - state[z]) / coefficient
                    lo, hi = max(lo, min(a, b)), min(hi, max(a, b))
            if lo < hi:
                _change(w, rng.uniform(lo, hi), sent, state, columns)
    return sent


def random_solutions(data, seed, count):
    if count <= 0:
        return []
    rng = random.Random(seed)
    _, links, cycles = _sizes(data)
    approaches, rights, successors = _layout(data)
    caps = data['storage_capacities']
    steps = []
    for k in range(cycles):
        arrivals = [float(data['cycle_seconds'] * data['demand_flows'][k][z]) for z in range(links)]
        routes = _routes(data, k, successors)
        columns, parents = _effects(routes)
        steps.append((arrivals, routes, columns, parents, _balanced_flow(arrivals, routes)))
    results = []
    misses = 0
    attempt = 0
    while len(results) < count and misses < 24:
        mode = attempt % 3
        vary = attempt != 0 and attempt % 7 != 0
        attempt += 1
        stages, greens = [], []
        queues = [[float(v) for v in data['initial_queues']]]
        for k, (arrivals, routes, columns, parents, balanced) in enumerate(steps):
            sat = data['saturation_flows'][k]
            base = [x + a for x, a in zip(queues[-1], arrivals)]
            desired = balanced
            if mode == 1:
                desired = [max(target, x - cap, 0.0) for target, x, cap in zip(balanced, base, caps)]
            elif mode == 2:
                desired = [max(0.0, x - rng.random() * cap) for x, cap in zip(base, caps)]
            plan, available = _stage_plan(data, approaches, rights, desired, sat, rng)
            limits = [available[z] * sat[z] for z in range(links)]
            sent = _fit_cycle(base, caps, limits, routes, columns, parents, balanced, mode, vary, rng)
            if sent is None:
                break
            row = [sent[z] / sat[z] if sat[z] > 0 else rng.random() * available[z] for z in range(links)]
            stages.append(plan)
            greens.append(row)
            queues.append(_next_state(base, [row[z] * sat[z] for z in range(links)], routes))
        else:
            candidate = {'stage_green_seconds': stages, 'link_green_seconds': greens, 'link_queues': queues}
            if candidate not in results and not check_solution(data, candidate):
                results.append(candidate)
                misses = 0
                continue
        misses += 1
    return results
