import math
import random
from bisect import bisect_right

OBJECTIVE_SENSE = 'minimize'
ABS_TOL = 1e-6
REL_TOL = 1e-9


def _seq(x):
    return isinstance(x, (list, tuple))


def _finite(x):
    return isinstance(x, (int, float)) and math.isfinite(x)


def _close(x, y):
    return math.isclose(x, y, rel_tol=REL_TOL, abs_tol=ABS_TOL)


def _above(x, y):
    return x > y and not _close(x, y)


def _vector(x, size):
    return _seq(x) and len(x) == size and all(_finite(v) and not isinstance(v, bool) for v in x)


def _grid(x):
    return _seq(x) and len(x) >= 2 and _vector(x, len(x)) and all(a < b for a, b in zip(x, x[1:]))


def _entry(data, key, i):
    values = data.get(key)
    return values[i] if _seq(values) and i < len(values) else None


def _vertex(data, t, q, w):
    a, b, c = data['head_coefficients'][t]
    d, e, f, g = data['power_coefficients'][t]
    head = (a*q + b*w)*q + c*w*w
    power = ((d*q + e*w)*q + f*w*w)*q + g*w**3
    return (q, w, head, power)


def _interval(knots, value):
    value = min(knots[-1], max(knots[0], value))
    i = max(0, min(len(knots)-2, bisect_right(knots, value)-1))
    return i, (value-knots[i]) / (knots[i+1]-knots[i])


def _performance(data, t, q, w):
    flows = data['flow_knots'][t]
    speeds = data['speed_knots'][t]
    i, x = _interval(flows, q)
    k, y = _interval(speeds, w)
    low = _vertex(data, t, flows[i], speeds[k])
    high = _vertex(data, t, flows[i+1], speeds[k+1])
    if x >= y:
        side = _vertex(data, t, flows[i+1], speeds[k])
        weights = (1-x, x-y, y)
    else:
        side = _vertex(data, t, flows[i], speeds[k+1])
        weights = (1-y, y-x, x)
    return tuple(math.fsum(a*v[j] for a, v in zip(weights, (low, side, high))) for j in (2, 3))


def _mix(a, b, fraction):
    return tuple(x + fraction*(y-x) for x, y in zip(a, b))


def _clip(polygon, row):
    # Intersect a triangle or its surviving polygon with a closed half-space.
    if not polygon:
        return []
    result = []
    prev = polygon[-1]
    prev_slack = row[4] - sum(a*x for a, x in zip(row, prev))
    for point in polygon:
        slack = row[4] - sum(a*x for a, x in zip(row, point))
        if (prev_slack < 0) != (slack < 0):
            result.append(_mix(prev, point, prev_slack / (prev_slack-slack)))
        if slack >= 0:
            result.append(point)
        prev, prev_slack = point, slack
    return result


def _patches(data, t):
    # Coordinates are individual flow, speed, available head and individual power.
    rows = [(-1, 0, 0, 0, 0), (0, -1, 0, 0, -data['minimum_speeds'][t]), (0, 1, 0, 0, 1), (0, 0, 0, -1, 0)]
    lower = [(0.0, 0.0)]
    upper = []
    for a, b, c in data['operating_envelope_rows'][t]:
        if b == 0:
            rows.append((a, 0, 0, 0, c))
        else:
            bounds = lower if b < 0 else upper
            bounds.append((-a/b, c/b))
    # A delivered head exists if every lower bound fits under every upper bound.
    for slope, offset in lower:
        rows.append((slope, 0, -1, 0, -offset))
        for upper_slope, upper_offset in upper:
            rows.append((slope-upper_slope, 0, 0, 0, upper_offset-offset))
    flows = data['flow_knots'][t]
    speeds = data['speed_knots'][t]
    for q0, q1 in zip(flows, flows[1:]):
        for w0, w1 in zip(speeds, speeds[1:]):
            low = _vertex(data, t, q0, w0)
            high = _vertex(data, t, q1, w1)
            for side in (_vertex(data, t, q1, w0), _vertex(data, t, q0, w1)):
                polygon = [low, side, high]
                for row in rows:
                    polygon = _clip(polygon, row)
                    if not polygon:
                        break
                if polygon:
                    yield polygon


def check_objects(data):
    errors = []
    n = data.get('num_zones')
    valid_n = type(n) is int and n >= 0
    pipes = data.get('candidate_pipes')
    if not _seq(pipes):
        errors.append('Candidate pipe collection is missing or malformed.')
    else:
        for i, pair in enumerate(pipes):
            if not (valid_n and _seq(pair) and len(pair) == 2 and all(type(v) is int and 0 <= v <= n for v in pair) and pair[0] != pair[1]):
                errors.append(f'Candidate pipe {i} needs distinct upstream and downstream nodes in the building graph.')
    count = data.get('num_pump_types')
    heads = data.get('head_coefficients')
    if type(count) is not int or count < 0:
        errors.append('The number of catalog pump types is missing or invalid.')
        count = len(heads) if _seq(heads) else 0
    if not _seq(heads) and count == 0:
        errors.append('Pump type collection is missing or malformed.')
    for t in range(max(count, len(heads) if _seq(heads) else 0)):
        if t >= count:
            errors.append(f'Pump type {t} lies outside the declared catalog.')
        good_curves = _vector(_entry(data, 'head_coefficients', t), 3) and _vector(_entry(data, 'power_coefficients', t), 4)
        if not good_curves:
            errors.append(f'Pump type {t} needs finite head and electrical power characteristics with three and four coefficients respectively.')
        rows = _entry(data, 'operating_envelope_rows', t)
        speed = _entry(data, 'minimum_speeds', t)
        valid_rows = _seq(rows) and len(rows) > 0 and all(_vector(row, 3) for row in rows)
        if valid_rows and t == 0:
            valid_rows = sum(a != 0 or b != 0 for a, b, c in rows) >= 2
        good_domain = valid_rows and _finite(speed) and not isinstance(speed, bool) and 0 <= speed <= 1
        good_domain = good_domain and _grid(_entry(data, 'flow_knots', t)) and _grid(_entry(data, 'speed_knots', t))
        if not good_domain:
            errors.append(f'Pump type {t} needs flow–head bounds, running-speed bounds and usable characteristic grids.')
        elif good_curves and next(_patches(data, t), None) is None:
            errors.append(f'Pump type {t} has no admissible operating point on its characteristic grid.')
    return errors


def _inspect(values, shape, name, errors):
    if not shape:
        if not _finite(values):
            errors.append(f'{name} must be a finite number.')
        return
    if not _seq(values) or len(values) != shape[0]:
        errors.append(f'{name} requires {shape[0]} entries.')
        return
    for i, part in enumerate(values):
        _inspect(part, shape[1:], f'{name}[{i}]', errors)


def check_solution(data, solution):
    errors = []
    if not isinstance(solution, dict):
        return ['The solution must contain the named decision fields.']
    n, states, types = data['num_zones'], data['num_scenarios'], data['num_pump_types']
    pipes = data['candidate_pipes']
    m = len(pipes)
    group_shape = (states, m, types)
    shapes = {'installed_pipes': (m,), 'installed_pump_counts': (m, types), 'running_pump_counts': group_shape, 'pump_speeds': group_shape, 'pipe_flows': (states, m), 'pump_head_gains': group_shape, 'pump_group_powers': group_shape, 'node_heads': (states, n+1)}
    for name, shape in shapes.items():
        _inspect(solution.get(name), shape, name, errors)
    if errors:
        return errors
    installed = solution['installed_pipes']
    bought = solution['installed_pump_counts']
    active = []
    children = [[] for _ in range(n+1)]
    indegree = [0]*(n+1)
    for a, (u, v) in enumerate(pipes):
        x = installed[a]
        if not (_close(x, 0) or _close(x, 1)):
            errors.append(f'Pipe {a} installation must be binary.')
        active.append(_close(x, 1))
        if active[a]:
            indegree[v] += 1
            children[u].append(v)
        for t, value in enumerate(bought[a]):
            if abs(value-round(value)) > ABS_TOL or value < -ABS_TOL:
                errors.append(f'Pipe {a}, type {t} needs a nonnegative integer purchase count.')
            if _above(value, data['max_parallel_pumps'] if active[a] else 0):
                errors.append(f'Pipe {a}, type {t} exceeds its installation capacity.')
    if indegree[0]:
        errors.append('The supply has an incoming installed pipe.')
    reachable = {0}
    stack = [0]
    while stack:
        for v in children[stack.pop()]:
            if v not in reachable:
                reachable.add(v)
                stack.append(v)
    for v in range(1, n+1):
        if indegree[v] != 1:
            errors.append(f'Zone {v} requires exactly one incoming installed pipe.')
        if v not in reachable:
            errors.append(f'Zone {v} is unreachable from the supply.')
    elevations = data['zone_elevations']
    for s in range(states):
        heads = solution['node_heads'][s]
        demands = data['zone_demands'][s]
        if not _close(heads[0], data['supply_head']):
            errors.append(f'Scenario {s} has an incorrect municipal supply head.')
        balances = [0.0]*(n+1)
        for a, (u, v) in enumerate(pipes):
            flow = solution['pipe_flows'][s][a]
            gains = solution['pump_head_gains'][s][a]
            where = f'Scenario {s}, pipe {a}'
            if flow < -ABS_TOL:
                errors.append(f'{where} has negative flow.')
            if not active[a] and _above(flow, 0):
                errors.append(f'{where} carries water without installation.')
            balances[u] -= flow
            balances[v] += flow
            if active[a]:
                expected = heads[u] + math.fsum(gains) - (elevations[v]-elevations[u]) - data['pipe_friction_head_losses'][a]
                if not _close(heads[v], expected):
                    errors.append(f'{where} violates the pressure-head balance.')
            for t in range(types):
                label = f'{where}, type {t}'
                running = solution['running_pump_counts'][s][a][t]
                j = round(running)
                w = solution['pump_speeds'][s][a][t]
                h = gains[t]
                power = solution['pump_group_powers'][s][a][t]
                if abs(j-running) > ABS_TOL or running < -ABS_TOL:
                    errors.append(f'{label} needs a nonnegative integer running count.')
                if _above(running, bought[a][t]):
                    errors.append(f'{label} runs more pumps than were purchased.')
                if h < -ABS_TOL or power < -ABS_TOL:
                    errors.append(f'{label} requires nonnegative delivered head and power.')
                if j <= 0:
                    if j == 0 and any(not _close(x, 0) for x in (w, h, power)):
                        errors.append(f'{label} must have zero speed, gain and power while off.')
                    continue
                q = flow / j
                if _above(data['minimum_speeds'][t], w) or _above(w, 1):
                    errors.append(f'{label} violates the running-speed limits.')
                for r, (aa, bb, cc) in enumerate(data['operating_envelope_rows'][t]):
                    if _above(aa*q + bb*h, cc):
                        errors.append(f'{label} violates individual flow–head bound {r}.')
                qs, ws = data['flow_knots'][t], data['speed_knots'][t]
                if _above(qs[0], q) or _above(q, qs[-1]) or _above(ws[0], w) or _above(w, ws[-1]):
                    errors.append(f'{label} lies outside its piecewise-linear characteristic grid.')
                    continue
                cap, watts = _performance(data, t, q, w)
                if _above(h, cap):
                    errors.append(f'{label} exceeds the interpolated individual pump head.')
                if not _close(power, j*watts):
                    errors.append(f'{label} has incorrect interpolated group power.')
        if not _close(-balances[0], math.fsum(demands)):
            errors.append(f'Scenario {s} supply flow does not match total withdrawal.')
        for v in range(1, n+1):
            if not _close(balances[v], demands[v-1]):
                errors.append(f'Scenario {s}, zone {v} violates withdrawal balance.')
            if _above(data['minimum_zone_heads'][v-1], heads[v]):
                errors.append(f'Scenario {s}, zone {v} receives insufficient pressure.')
    return errors


def solution_objective(data, solution):
    pipes = math.fsum(x*c for x, c in zip(solution['installed_pipes'], data['pipe_costs']))
    pumps = math.fsum(j*c for row in solution['installed_pump_counts'] for j, c in zip(row, data['pump_costs']))
    watt_hours = math.fsum(hours*math.fsum(p for row in scenario for p in row) for hours, scenario in zip(data['scenario_hours'], solution['pump_group_powers']))
    return float(pipes + pumps + data['electricity_price']*watt_hours/1000.0)


def _section(polygon, q):
    points = []
    prev = polygon[-1]
    for point in polygon:
        if point[0] == q:
            points.append(point)
        if min(prev[0], point[0]) < q < max(prev[0], point[0]):
            points.append(_mix(prev, point, (q-prev[0])/(point[0]-prev[0])))
        prev = point
    if points:
        return min(points, key=lambda p: p[1]), max(points, key=lambda p: p[1])
    return None


def _modes(data, patches, t, flow, rng):
    # Entries give running count, speed, minimum gain, maximum gain and group power.
    modes = [(0, 0.0, 0.0, 0.0, 0.0)]
    for j in range(1, data['max_parallel_pumps']+1):
        q = flow/j
        low, high = 0.0, math.inf
        for a, b, c in data['operating_envelope_rows'][t]:
            if b < 0:
                low = max(low, (c-a*q)/b)
            elif b > 0:
                high = min(high, (c-a*q)/b)
            elif _above(a*q, c):
                high = -math.inf
        if high < low-ABS_TOL:
            continue
        for polygon in patches:
            segment = _section(polygon, q)
            if segment is None:
                continue
            start, end = segment
            for point in (start, end, _mix(start, end, rng.random())):
                _, w, head, watts = point
                cap = min(high, head)
                if cap >= low-1e-10 and watts >= -1e-10:
                    modes.append((j, w, low, max(low, cap), j*max(0.0, watts)))
    return modes


def _tree(data, rng, attempt):
    n = data['num_zones']
    pipes = data['candidate_pipes']
    reached = {0}
    order = []
    while len(reached) < n+1:
        options = [a for a, (u, v) in enumerate(pipes) if u in reached and v not in reached]
        if not options:
            return None
        if attempt % 4 == 0:
            elevations = data['zone_elevations']
            a = min(options, key=lambda k: abs(elevations[pipes[k][1]]-elevations[pipes[k][0]]))
        elif attempt % 4 == 1:
            direct = [k for k in options if pipes[k][0] == 0]
            a = rng.choice(direct or options)
        else:
            a = rng.choice(options)
        reached.add(pipes[a][1])
        order.append(a)
    return order


def _construct(data, patches, order, rng):
    pipes = data['candidate_pipes']
    n, m, types = data['num_zones'], len(pipes), data['num_pump_types']
    selected = set(order)
    bought = [[0]*types for _ in pipes]
    result = {'installed_pipes': [int(a in selected) for a in range(m)], 'installed_pump_counts': bought, 'running_pump_counts': [], 'pump_speeds': [], 'pipe_flows': [], 'pump_head_gains': [], 'pump_group_powers': [], 'node_heads': []}
    elevations = data['zone_elevations']
    loss = [elevations[v]-elevations[u]+data['pipe_friction_head_losses'][a] for a, (u, v) in enumerate(pipes)]
    for s in range(data['num_scenarios']):
        subtree = [0.0] + list(data['zone_demands'][s])
        need = [data['supply_head']] + list(data['minimum_zone_heads'])
        flows = [0.0]*m
        choices = {}
        for a in reversed(order):
            u, v = pipes[a]
            flows[a] = subtree[v]
            subtree[u] += flows[a]
            groups = [_modes(data, patches[t], t, flows[a], rng) for t in range(types)]
            choices[a] = groups
            capacity = math.fsum(max(mode[3] for mode in group) for group in groups)
            need[u] = max(need[u], need[v] + loss[a] - capacity)
        if _above(need[0], data['supply_head']):
            return None
        heads = [data['supply_head']] + [0.0]*n
        running, speeds, gains, powers = ([[0]*types for _ in pipes] for _ in range(4))
        for a in order:
            u, v = pipes[a]
            base = heads[u] - loss[a]
            target = need[v] - base
            groups = choices[a]
            sequence = list(range(types))
            rng.shuffle(sequence)
            capacity = [max(mode[3] for mode in group) for group in groups]
            for k, t in enumerate(sequence):
                reserve = math.fsum(capacity[i] for i in sequence[k+1:])
                threshold = target - reserve
                options = [mode for mode in groups[t] if mode[3] >= threshold-1e-9]
                if not options:
                    return None
                if threshold <= 0 and rng.random() < 0.5:
                    mode = groups[t][0]
                else:
                    mode = rng.choice(options)
                j, w, low, high, watts = mode
                lower_gain = min(high, max(low, threshold))
                gain = rng.uniform(lower_gain, high)
                running[a][t], speeds[a][t], gains[a][t], powers[a][t] = j, w, gain, watts
                bought[a][t] = max(bought[a][t], j)
                target -= gain
            heads[v] = base + math.fsum(gains[a])
        for key, value in (('running_pump_counts', running), ('pump_speeds', speeds), ('pipe_flows', flows), ('pump_head_gains', gains), ('pump_group_powers', powers), ('node_heads', heads)):
            result[key].append(value)
    for a in order:
        for t in range(types):
            if rng.random() < 0.2:
                bought[a][t] = rng.randint(bought[a][t], data['max_parallel_pumps'])
    return result


def random_solutions(data, seed, count):
    if count <= 0:
        return []
    rng = random.Random(seed)
    patches = [list(_patches(data, t)) for t in range(data['num_pump_types'])]
    results = []
    for attempt in range(max(24, 6*count)):
        order = _tree(data, rng, attempt)
        if order is None:
            break
        solution = _construct(data, patches, order, rng)
        if solution is not None and not check_solution(data, solution) and solution not in results:
            results.append(solution)
            if len(results) == count:
                break
    return results
