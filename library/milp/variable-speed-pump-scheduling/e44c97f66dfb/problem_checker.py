import math
import random
from collections import deque

OBJECTIVE_SENSE = 'minimize'


def _seq(x):
    return isinstance(x, (list, tuple))


def _number(x):
    try:
        return isinstance(x, (int, float)) and math.isfinite(x)
    except OverflowError:
        return False


def _vector(x, size):
    return _seq(x) and len(x) == size and all(_number(v) for v in x)


def _le(a, b):
    return math.isfinite(a) and math.isfinite(b) and a - b <= 1e-6 + 1e-6 * max(abs(a), abs(b))


def _eq(a, b):
    return _le(a, b) and _le(b, a)


def _between(x, lo, hi):
    return _le(lo, x) and _le(x, hi)


def _det(face):
    (x, y, _), (u, v, _), (p, r, _) = face
    return (u - x) * (r - y) - (v - y) * (p - x)


def _valid_face(face):
    if not _seq(face) or len(face) != 3 or not all(_vector(v, 3) for v in face):
        return False
    det = _det(face)
    return math.isfinite(det) and det != 0


def check_objects(data):
    errors = []
    nodes = [n for field in ('junctions', 'reservoirs', 'tanks') for n in data.get(field, []) if n is not None]
    for i, pipe in enumerate(data.get('pipes', [])):
        record = pipe if isinstance(pipe, dict) else {}
        missing = [key for key in ('origin', 'destination') if record.get(key) not in nodes]
        if missing:
            errors.append(f"Pipe {record.get('id', i)!r} lacks a valid {' and '.join(missing)} endpoint.")

    pumps = data.get('pumps', [])
    for g, group in enumerate(data.get('pump_groups', [])):
        reference = None
        seen = []
        reason = None
        if not _seq(group) or not group:
            reason = 'has no identifiable members'
        else:
            for member in group:
                rows = [i for i, p in enumerate(pumps) if isinstance(p, dict) and p.get('id') == member and member is not None]
                if len(rows) != 1 or member in seen:
                    reason = f'has an unknown, ambiguous, or repeated member {member!r}'
                    break
                seen.append(member)
                i = rows[0]
                ends = (pumps[i].get('suction'), pumps[i].get('discharge'))
                if any(n not in nodes for n in ends):
                    reason = f'cannot establish the station endpoints of {member!r}'
                    break
                try:
                    head = data['pump_head_coefficients'][i]
                    power = data['pump_power_coefficients'][i]
                    nominal = data['nominal_efficiency_flows'][i]
                    valid = _vector(head, 3) and _vector(power, 4) and _number(nominal)
                except (KeyError, TypeError, IndexError):
                    valid = False
                if not valid:
                    reason = f'lacks characteristic data for {member!r}'
                    break
                curve = [*head, *power, nominal]
                if reference is None:
                    reference = (ends, curve)
                elif ends != reference[0]:
                    reason = f'contains {member!r} with different suction or discharge endpoints'
                    break
                elif not all(_eq(a, b) for a, b in zip(reference[1], curve)):
                    reason = f'contains {member!r} with a different pump characteristic'
                    break
        if reason:
            errors.append(f'Parallel pump group {g} {reason}.')

    for i, tank in enumerate(data.get('tanks', [])):
        try:
            diameter = data['tank_diameters'][i]
            valid = _number(diameter) and diameter > 0 and 0 < math.pi * diameter * diameter / 4 < math.inf
        except (IndexError, KeyError, TypeError, OverflowError):
            valid = False
        if not valid:
            errors.append(f'Tank {tank!r} lacks a positive constant cross-sectional area from its diameter.')

    surface = data.get('pump_head_facets', [])
    if not _seq(surface):
        surface = []
    for i in range(max(len(surface), len(pumps))):
        name = pumps[i].get('id', i) if i < len(pumps) and isinstance(pumps[i], dict) else i
        if i >= len(surface) or not _seq(surface[i]):
            errors.append(f'Pump {name!r} lacks facet records for checking its projected triangles.')
            continue
        for f, face in enumerate(surface[i]):
            if not _valid_face(face):
                errors.append(f'Pump {name!r} facet {f} needs three finite vertices defining a plane over a nondegenerate projected triangle.')
    return errors


def _layout(d):
    rows = {}
    for entity, fields in [('pumps', ('pump_on', 'pump_speeds', 'pump_flows', 'pump_powers')), ('pipes', ('pipe_flows',)), ('junctions', ('junction_heads',)), ('tanks', ('tank_heads', 'tank_net_inflows'))]:
        for key in fields:
            rows[key] = [None] * len(d[entity])
    for key in ('pipe_segment_active', 'pipe_segment_flows'):
        rows[key] = [len(d['pipe_breakpoints'][i]) - 1 for i in range(len(d['pipes']))]
    for key in ('pump_facet_active', 'pump_facet_flows', 'pump_facet_speeds'):
        rows[key] = [len(d['pump_head_facets'][i]) for i in range(len(d['pumps']))]
    return rows


def _shape_errors(d, s):
    errors = []
    k = d['num_time_steps']
    for field, rows in _layout(d).items():
        value = s.get(field) if isinstance(s, dict) else None
        if not _seq(value) or len(value) != len(rows):
            errors.append(f'{field} must contain {len(rows)} entity rows.')
            continue
        for i, width in enumerate(rows):
            row = value[i]
            if width is None:
                if not _vector(row, k):
                    errors.append(f'{field}[{i}] must contain {k} finite period values.')
            elif not _seq(row) or len(row) != width:
                errors.append(f'{field}[{i}] must contain {width} component rows.')
            else:
                for j, series in enumerate(row):
                    if not _vector(series, k):
                        errors.append(f'{field}[{i}][{j}] must contain {k} finite period values.')
    return errors


def _bit(value, label, errors):
    if not (_eq(value, 0) or _eq(value, 1)):
        errors.append(f'{label} must be binary.')
    return int(value >= 0.5)


def _loss(r, lo, hi, q):
    left = r * abs(lo) * lo
    right = r * abs(hi) * hi
    return left + (right - left) * ((q - lo) / (hi - lo))


def _inside(face, q, speed):
    orientation = 1 if _det(face) > 0 else -1
    for i, (x, y, _) in enumerate(face):
        u, v, _ = face[(i + 1) % 3]
        dx, dy = u - x, v - y
        if abs(dx) >= abs(dy):
            value, edge = speed, y + dy * (q - x) / dx
            sign = orientation * dx
        else:
            value, edge = q, x + dx * (speed - y) / dy
            sign = -orientation * dy
        if not (_le(edge, value) if sign > 0 else _le(value, edge)):
            return False
    return True


def _height(face, q, speed):
    (x, y, h), (u, v, a), (p, r, b) = face
    det = _det(face)
    w1 = ((q - x) * (r - y) - (speed - y) * (p - x)) / det
    w2 = ((u - x) * (speed - y) - (v - y) * (q - x)) / det
    return h + w1 * (a - h) + w2 * (b - h)


def _power(d, i, q, speed):
    a, b, c, e = d['pump_power_coefficients'][i]
    n = d['nominal_efficiency_flows'][i]
    base = ((a * n + b) * n + c) * n + e
    dq = (3 * a * n + 2 * b) * n + c
    ds = (b * n + 2 * c) * n + 3 * e
    return base + dq * (q - n) + ds * (speed - 1)


def _max_flow(d, i):
    a, b, c = d['pump_head_coefficients'][i]
    if a == 0:
        roots = [-c / b] if b else []
    else:
        disc = b * b - 4 * a * c
        if disc < 0:
            roots = []
        else:
            t = -0.5 * (b + math.copysign(math.sqrt(disc), b))
            roots = [t / a, c / t] if t else [0.0]
    roots = [r for r in roots if r >= 0 and math.isfinite(r)]
    if not roots:
        raise ValueError(f'Pump {i} has no defined nonnegative zero-head intercept.')
    return d['pump_speed_bounds'][i][1] * max(roots)


def _check(d, s):
    errors = _shape_errors(d, s)
    if errors:
        return errors
    periods = range(d['num_time_steps'])
    heads = dict(zip(d['reservoirs'], d['reservoir_heads']))
    heads.update(zip(d['tanks'], s['tank_heads']))
    heads.update(zip(d['junctions'], s['junction_heads']))
    balance = {n: [0.0] * len(periods) for n in heads}
    for i, pipe in enumerate(d['pipes']):
        src, dst = pipe['origin'], pipe['destination']
        points = d['pipe_breakpoints'][i]
        for k in periods:
            label = f"Pipe {pipe['id']!r}, period {k + 1}"
            q = s['pipe_flows'][i][k]
            balance[src][k] -= q
            balance[dst][k] += q
            active, parts = [], []
            for j, (lo, hi) in enumerate(zip(points, points[1:])):
                flag = _bit(s['pipe_segment_active'][i][j][k], f'{label} segment {j} indicator', errors)
                part = s['pipe_segment_flows'][i][j][k]
                parts.append(part)
                if flag:
                    active.append(j)
                    if not (_between(part, lo, hi) and _between(q, lo, hi)):
                        errors.append(f'{label} is outside selected segment {j}.')
                elif not _eq(part, 0):
                    errors.append(f'{label} inactive segment {j} carries flow.')
            if not _eq(math.fsum(parts), q):
                errors.append(f'{label} segment contributions do not sum to pipe flow.')
            if len(active) != 1:
                errors.append(f'{label} must select exactly one segment.')
            else:
                j = active[0]
                expected = _loss(d['pipe_resistances'][i], points[j], points[j + 1], q)
                if not _eq(heads[src][k] - heads[dst][k], expected):
                    errors.append(f'{label} endpoint head loss disagrees with segment {j}.')

    for i, pump in enumerate(d['pumps']):
        src, dst = pump['suction'], pump['discharge']
        faces = d['pump_head_facets'][i]
        lo, hi = d['pump_speed_bounds'][i]
        cap = _max_flow(d, i)
        for k in periods:
            label = f"Pump {pump['id']!r}, period {k + 1}"
            on = _bit(s['pump_on'][i][k], f'{label} status', errors)
            q, speed, power = (s[key][i][k] for key in ('pump_flows', 'pump_speeds', 'pump_powers'))
            balance[src][k] -= q
            balance[dst][k] += q
            if not _between(q, 0, on * cap):
                errors.append(f'{label} discharge violates its status-dependent bounds.')
            if not _between(speed, on * lo, on * hi) or not _le(0, speed):
                errors.append(f'{label} speed violates its status-dependent bounds.')
            if not _le(0, power):
                errors.append(f'{label} has negative power.')
            active, flows, speeds = [], [], []
            for f in range(len(faces)):
                flag = _bit(s['pump_facet_active'][i][f][k], f'{label} facet {f} indicator', errors)
                flow_part = s['pump_facet_flows'][i][f][k]
                speed_part = s['pump_facet_speeds'][i][f][k]
                flows.append(flow_part)
                speeds.append(speed_part)
                if flag:
                    active.append(f)
                if not _between(flow_part, 0, flag * cap):
                    errors.append(f'{label} facet {f} discharge violates its activation bounds.')
                if not _between(speed_part, flag * lo, flag * hi) or not _le(0, speed_part):
                    errors.append(f'{label} facet {f} speed violates its activation bounds.')
            if not _eq(math.fsum(flows), q):
                errors.append(f'{label} facet flows do not sum to discharge.')
            if not _eq(math.fsum(speeds), speed):
                errors.append(f'{label} facet speeds do not sum to pump speed.')
            if len(active) != on:
                errors.append(f'{label} selected facet count disagrees with on/off status.')
            if on and len(active) == 1:
                f = active[0]
                face = faces[f]
                if not _valid_face(face):
                    errors.append(f'{label} selected facet {f} has undefined geometry.')
                else:
                    if not _inside(face, q, speed):
                        errors.append(f'{label} operating point is outside facet {f}.')
                    if not _eq(heads[dst][k] - heads[src][k], _height(face, q, speed)):
                        errors.append(f'{label} endpoint head gain disagrees with facet {f}.')
            if on and not _eq(power, _power(d, i, q, speed)):
                errors.append(f'{label} power disagrees with its nominal-point tangent.')
            if not on and not _le(power, 0):
                errors.append(f'{label} consumes power while off.')

    for i, node in enumerate(d['junctions']):
        for k in periods:
            if not _eq(balance[node][k], d['nodal_demands'][i][k]):
                errors.append(f'Junction {node!r}, period {k + 1} does not meet its prescribed withdrawal.')
    for i, tank in enumerate(d['tanks']):
        h = s['tank_heads'][i]
        z = d['tank_elevations'][i]
        area = math.pi * d['tank_diameters'][i] ** 2 / 4
        if not _eq(h[0], z + d['initial_tank_levels'][i]):
            errors.append(f'Tank {tank!r} has an incorrect initial head.')
        for k in periods:
            label = f'Tank {tank!r}, period {k + 1}'
            net = s['tank_net_inflows'][i][k]
            if not _eq(net, balance[tank][k]):
                errors.append(f'{label} net inflow disagrees with incident flows.')
            if not _between(h[k] - z, d['minimum_tank_levels'][i][k], d['maximum_tank_levels'][i][k]):
                errors.append(f'{label} depth violates its bounds.')
            if k and not _eq(area * (h[k] - h[k - 1]), 3.6 * d['step_hours'] * net):
                errors.append(f'{label} volume change disagrees with backward-step inflow.')
        change = h[-1] - h[0]
        if not _le(change, d['terminal_change_limits'][i]):
            errors.append(f'Tank {tank!r} exceeds its signed terminal change limit.')
        target = d['target_terminal_changes'][i]
        if target is not None and not _eq(change, target):
            errors.append(f'Tank {tank!r} misses its prescribed terminal change.')
    pump_index = {p['id']: i for i, p in enumerate(d['pumps'])}
    for group in d['pump_groups']:
        for low, high in zip(group, group[1:]):
            for k in periods:
                if not _le(s['pump_on'][pump_index[low]][k], s['pump_on'][pump_index[high]][k]):
                    errors.append(f'Period {k + 1} activates {low!r} ahead of higher-priority pump {high!r}.')
    return errors


def check_solution(data, solution):
    try:
        return _check(data, solution)
    except (KeyError, IndexError, TypeError, ValueError, ArithmeticError) as error:
        return [f'The hydraulic requirements cannot be evaluated with the supplied records ({error}).']


def solution_objective(data, solution):
    return float(data['step_hours'] * math.fsum(data['electricity_tariffs'][k] * solution['pump_powers'][i][k] for k in range(data['num_time_steps']) for i in range(len(data['pumps']))))


def _routing(d):
    nodes = list(d['reservoirs']) + list(d['junctions']) + list(d['tanks'])
    graph = {n: [] for n in nodes}
    for i, e in enumerate(d['pipes']):
        a, b = e['origin'], e['destination']
        graph[a].append((b, i, 1))
        graph[b].append((a, i, -1))
    offset = len(d['pipes'])
    for i, p in enumerate(d['pumps']):
        graph[p['suction']].append((p['discharge'], offset + i, 1))
    distance = {n: 0 for n in d['reservoirs']}
    parents = {n: [] for n in nodes}
    queue = deque(distance)
    order = []
    while queue:
        a = queue.popleft()
        order.append(a)
        for b, edge, sign in graph[a]:
            if b not in distance:
                distance[b] = distance[a] + 1
                queue.append(b)
            if distance[b] == distance[a] + 1:
                parents[b].append((a, edge, sign))
    return order, parents


def _operating_point(d, i, q, lift, rng):
    lo, hi = d['pump_speed_bounds'][i]
    faces = d['pump_head_facets'][i]
    indices = list(range(len(faces)))
    rng.shuffle(indices)
    for f in indices:
        face = faces[f]
        cuts = []
        for j, (x, y, h) in enumerate(face):
            u, v, z = face[(j + 1) % 3]
            if x == u:
                if _eq(q, x):
                    cuts.extend([(y, h), (v, z)])
            elif _between(q, min(x, u), max(x, u)):
                t = (q - x) / (u - x)
                cuts.append((y + t * (v - y), h + t * (z - h)))
        if not cuts:
            continue
        s1, h1 = min(cuts)
        s2, h2 = max(cuts)
        if h1 == h2:
            if not _eq(h1, lift):
                continue
            speed = rng.uniform(s1, s2)
        else:
            speed = s1 + (s2 - s1) * (lift - h1) / (h2 - h1)
        power = _power(d, i, q, speed)
        if _between(speed, lo, hi) and _inside(face, q, speed) and _eq(_height(face, q, speed), lift) and _le(0, power):
            return f, speed, power
    return None


def _dispatch(d, group, total, heads, rng, baseline):
    if _eq(total, 0):
        return []
    if total < 0:
        return None
    counts = list(range(1, len(group) + 1))
    if baseline:
        counts.reverse()
    else:
        rng.shuffle(counts)
    for count in counts:
        active = group[-count:]
        for attempt in range(1 if baseline else 4):
            equal = baseline or attempt == 3
            weights = [1.0 if equal else rng.uniform(0.65, 1.35) for i in active]
            denom = sum(weights)
            running = []
            for i, weight in zip(active, weights):
                q = total * weight / denom
                p = d['pumps'][i]
                lift = heads[p['discharge']] - heads[p['suction']]
                point = _operating_point(d, i, q, lift, rng)
                if point is None or not _le(q, _max_flow(d, i)):
                    break
                running.append((i, q, *point))
            else:
                return running
    return None


def _candidate(d, routing, groups, rng, baseline):
    K = d['num_time_steps']
    s = {key: [[0.0] * K if width is None else [[0.0] * K for _ in range(width)] for width in rows] for key, rows in _layout(d).items()}
    order, parents = routing
    # Shared perturbations preserve compatible trajectories for tanks on a common header.
    amplitude = 0.0 if baseline else rng.uniform(-0.08, 0.08) * min(1.0, (K - 1) / 8)
    frequency = rng.choice((1, 2))
    first_fill = 0.0 if baseline else rng.uniform(-2.0, 2.0)
    for i in range(len(d['tanks'])):
        depth = d['initial_tank_levels'][i]
        target = d['target_terminal_changes'][i]
        if target is None:
            low = d['minimum_tank_levels'][i][-1] - depth
            high = min(d['maximum_tank_levels'][i][-1] - depth, d['terminal_change_limits'][i])
            if not _le(low, high):
                return None
            target = min(high, max(low, 0.0)) if baseline else rng.uniform(low, high)
        area = math.pi * d['tank_diameters'][i] ** 2 / 4
        for k in range(K):
            t = k / max(1, K - 1)
            wave = 0.0 if k in (0, K - 1) else amplitude * math.sin(frequency * math.pi * t)
            h = d['tank_elevations'][i] + depth + target * t + wave
            s['tank_heads'][i][k] = h
            s['tank_net_inflows'][i][k] = area * (h - s['tank_heads'][i][k - 1]) / (3.6 * d['step_hours']) if k else first_fill
    offset = len(d['pipes'])
    for k in range(K):
        need = {n: 0.0 for n in parents}
        need.update((n, d['nodal_demands'][i][k]) for i, n in enumerate(d['junctions']))
        need.update((n, s['tank_net_inflows'][i][k]) for i, n in enumerate(d['tanks']))
        flows = [0.0] * (offset + len(d['pumps']))
        for n in reversed(order):
            if parents[n]:
                share = need[n] / len(parents[n])
                for parent, edge, sign in parents[n]:
                    flows[edge] += sign * share
                    need[parent] += share
        adjacency = {n: [] for n in parents}
        for i, pipe in enumerate(d['pipes']):
            q = flows[i]
            points = d['pipe_breakpoints'][i]
            options = [j for j in range(len(points) - 1) if _between(q, points[j], points[j + 1])]
            if not options:
                return None
            j = rng.choice(options)
            drop = _loss(d['pipe_resistances'][i], points[j], points[j + 1], q)
            a, b = pipe['origin'], pipe['destination']
            adjacency[a].append((b, -drop))
            adjacency[b].append((a, drop))
            s['pipe_flows'][i][k] = q
            s['pipe_segment_active'][i][j][k] = 1
            s['pipe_segment_flows'][i][j][k] = q
        heads = {n: d['reservoir_heads'][i][k] for i, n in enumerate(d['reservoirs'])}
        heads.update((n, s['tank_heads'][i][k]) for i, n in enumerate(d['tanks']))
        queue = deque(heads)
        while len(heads) < len(adjacency) or queue:
            if not queue:
                # Anchor a free pipe component through an incident running pump where possible.
                for i, p in enumerate(d['pumps']):
                    a, b = p['suction'], p['discharge']
                    if (a in heads) == (b in heads) or flows[offset + i] <= 0:
                        continue
                    q = flows[offset + i]
                    face = next((v for v in d['pump_head_facets'][i] if _inside(v, q, 1.0)), None)
                    if face is None:
                        continue
                    lift = _height(face, q, 1.0)
                    n = b if a in heads else a
                    heads[n] = heads[a] + lift if n == b else heads[b] - lift
                    break
                else:
                    n = next(n for n in adjacency if n not in heads)
                    heads[n] = 0.0
                queue.append(n)
            n = queue.popleft()
            for other, delta in adjacency[n]:
                if other not in heads:
                    heads[other] = heads[n] + delta
                    queue.append(other)
                elif not _eq(heads[other] - heads[n], delta):
                    return None
        for i, n in enumerate(d['junctions']):
            s['junction_heads'][i][k] = heads[n]
        for group in groups:
            running = _dispatch(d, group, sum(flows[offset + i] for i in group), heads, rng, baseline)
            if running is None:
                return None
            for i, q, f, speed, power in running:
                s['pump_on'][i][k] = 1
                s['pump_flows'][i][k] = q
                s['pump_speeds'][i][k] = speed
                s['pump_powers'][i][k] = power
                s['pump_facet_active'][i][f][k] = 1
                s['pump_facet_flows'][i][f][k] = q
                s['pump_facet_speeds'][i][f][k] = speed
    return s


def random_solutions(data, seed, count):
    if count <= 0:
        return []
    rng = random.Random(seed)
    ids = {p['id']: i for i, p in enumerate(data['pumps'])}
    groups = [[ids[name] for name in group] for group in data['pump_groups']]
    grouped = {i for group in groups for i in group}
    groups.extend([i] for i in range(len(ids)) if i not in grouped)
    routing = _routing(data)
    result = []
    for attempt in range(12 + 6 * count):
        candidate = _candidate(data, routing, groups, rng, baseline=(attempt == 1))
        if candidate is not None and not check_solution(data, candidate) and candidate not in result:
            result.append(candidate)
            if len(result) == count:
                break
    return result
