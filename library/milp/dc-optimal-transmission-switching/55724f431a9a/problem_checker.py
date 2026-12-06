import math
import random
import numpy as np

OBJECTIVE_SENSE = 'minimize'
ABS_TOL = 1e-6
REL_TOL = 1e-6


def _sequence(value):
    return isinstance(value, (list, tuple)) or (isinstance(value, np.ndarray) and value.ndim > 0)


def _integer(value):
    return isinstance(value, (int, np.integer)) and not isinstance(value, (bool, np.bool_))


def _number(value):
    if not isinstance(value, (int, float, np.integer, np.floating, np.bool_)):
        return None
    try:
        value = float(value)
    except (OverflowError, ValueError):
        return None
    return value if math.isfinite(value) else None


def _at(values, index):
    return values[index] if _sequence(values) and 0 <= index < len(values) else None


def _le(left, right):
    if not math.isfinite(left) or not math.isfinite(right):
        return False
    return left <= right or left - right <= ABS_TOL + REL_TOL * max(abs(left), abs(right))


def _equal(left, right):
    return _le(left, right) and _le(right, left)


def _layout(data):
    errors = []
    n, m = data.get('num_buses'), data.get('num_lines')
    if not _integer(n) or n < 1:
        errors.append('num_buses must be a positive integer.')
    if not _integer(m) or m < 0:
        errors.append('num_lines must be a nonnegative integer.')
    if errors:
        return 0, 0, [], [], errors
    n, m = int(n), int(m)
    buses = data.get('buses')
    present = set()
    if not _sequence(buses) or len(buses) != n:
        errors.append(f'buses must contain exactly {n} identifiers.')
    for k in range(n):
        bus = _at(buses, k)
        if _integer(bus) and 1 <= bus <= n:
            present.add(int(bus))
        if not _integer(bus) or bus != k + 1:
            errors.append(f'Bus position {k} must identify bus {k + 1}.')
    lines = data.get('lines')
    if not _sequence(lines) or len(lines) != m:
        errors.append(f'lines must contain exactly {m} oriented endpoint pairs.')
    edges = []
    for e in range(m):
        pair = _at(lines, e)
        if (_sequence(pair) and len(pair) == 2 and all(_integer(v) and v in present for v in pair) and pair[0] != pair[1]):
            edges.append((int(pair[0]) - 1, int(pair[1]) - 1))
        else:
            errors.append(f'Line {e} needs an ordered pair of distinct existing buses.')
            edges.append(None)
    switches = data.get('switchable_lines')
    ids = []
    seen = set()
    if not _sequence(switches):
        errors.append('The switchable line set is missing or malformed.')
    else:
        for k, e in enumerate(switches):
            if not _integer(e) or not 0 <= e < m:
                errors.append(f'Switchable line entry {k} must identify an existing line.')
            elif e in seen:
                errors.append(f'The switchable line set contains line {e} more than once.')
            else:
                ids.append(int(e))
                seen.add(int(e))
    return n, m, edges, ids, errors


def check_objects(data):
    n, m, edges, switches, errors = _layout(data)
    if not n:
        return errors
    for k in range(n):
        fields = ('min_generation', 'max_generation', 'marginal_cost')
        low, high, cost = [_number(_at(data.get(key), k)) for key in fields]
        if None in (low, high, cost):
            errors.append(f'Bus {k + 1} lacks a generator with finite output bounds and marginal cost.')
        elif not _le(low, high):
            errors.append(f'Bus {k + 1} has an empty generator output interval.')
        if _number(_at(data.get('demand'), k)) is None:
            errors.append(f'Bus {k + 1} lacks a finite modeled load.')
    for key in ('demand', 'min_generation', 'max_generation', 'marginal_cost'):
        values = data.get(key)
        if _sequence(values) and len(values) > n:
            errors.append(f'{key} contains entries without a corresponding bus.')
    for e in range(m):
        if _number(_at(data.get('susceptance'), e)) is None:
            errors.append(f'Line {e} lacks a finite DC coefficient for its oriented flow.')
        forward = _number(_at(data.get('forward_limit'), e))
        reverse = _number(_at(data.get('reverse_limit'), e))
        if forward is None or reverse is None or not _le(0.0, forward) or not _le(0.0, reverse):
            errors.append(f'Line {e} needs finite nonnegative rating magnitudes in both directions.')
        elif not _equal(forward, reverse):
            conductor = _at(data.get('conductor'), e)
            if not isinstance(conductor, str) or conductor not in ('standard', 'heavy'):
                errors.append(f'Line {e} has unequal directional limits and lacks the common conductor specification needed to verify its original thermal symmetry.')
    for key in ('susceptance', 'forward_limit', 'reverse_limit'):
        values = data.get(key)
        if _sequence(values) and len(values) > m:
            errors.append(f'{key} contains entries without a corresponding transmission line.')
    if _sequence(data.get('switchable_lines')):
        switch_set = set(switches)
        neighbors = [[] for _ in range(n)]
        for e, pair in enumerate(edges):
            if pair is not None and e not in switch_set:
                u, v = pair
                neighbors[u].append(v)
                neighbors[v].append(u)
        reached = {0}
        stack = [0]
        while stack:
            for v in neighbors[stack.pop()]:
                if v not in reached:
                    reached.add(v)
                    stack.append(v)
        if len(reached) != n:
            missing = ', '.join(str(k + 1) for k in range(n) if k not in reached)
            errors.append(f'The switchable line set leaves buses {missing} unreachable from bus 1 through fixed lines.')
    return errors


def _vector(record, key, size, errors):
    raw = record.get(key) if isinstance(record, dict) else None
    if not _sequence(raw):
        errors.append(f'{key} must be a vector with {size} entries.')
        return [None] * size
    if len(raw) != size:
        errors.append(f'{key} has {len(raw)} entries and requires {size}.')
    values = [_number(_at(raw, k)) for k in range(size)]
    for k in range(min(len(raw), size)):
        if values[k] is None:
            errors.append(f'{key}[{k}] must be a finite real number.')
    return values


def check_solution(data, solution):
    n, m, edges, switches, errors = _layout(data)
    if errors:
        return errors
    p = _vector(solution, 'dispatch', n, errors)
    theta = _vector(solution, 'voltage_angle', n, errors)
    flow = _vector(solution, 'flow', m, errors)
    statuses = _vector(solution, 'line_in_service', len(switches), errors)
    demand = _vector(data, 'demand', n, errors)
    low = _vector(data, 'min_generation', n, errors)
    high = _vector(data, 'max_generation', n, errors)
    b = _vector(data, 'susceptance', m, errors)
    forward = _vector(data, 'forward_limit', m, errors)
    reverse = _vector(data, 'reverse_limit', m, errors)
    active = [1] * m
    for e, x in zip(switches, statuses):
        if x is None:
            active[e] = None
        elif _equal(x, 0.0):
            active[e] = 0
        elif _equal(x, 1.0):
            active[e] = 1
        else:
            errors.append(f'Line {e} has nonbinary status {x}.')
            active[e] = None
    if theta[0] is not None and not _equal(theta[0], 0.0):
        errors.append(f'Bus 1 has reference angle {theta[0]} instead of zero.')
    net = [0.0] * n
    complete = [True] * n
    for e, (u, v) in enumerate(edges):
        f = flow[e]
        if f is None:
            complete[u] = complete[v] = False
            continue
        net[u] += f
        net[v] -= f
        if active[e] == 0:
            if not _equal(f, 0.0):
                errors.append(f'Open line {e} carries {f} MW.')
        elif active[e] == 1:
            if None not in (theta[u], theta[v], b[e]):
                expected = b[e] * (theta[u] - theta[v])
                if not _equal(f, expected):
                    errors.append(f'Line {e} carries {f} MW but its oriented DC flow is {expected} MW.')
            if forward[e] is not None and not _le(f, forward[e]):
                errors.append(f'Line {e} exceeds its forward limit of {forward[e]} MW.')
            if reverse[e] is not None and not _le(-reverse[e], f):
                errors.append(f'Line {e} exceeds its reverse limit of {reverse[e]} MW.')
    for k in range(n):
        if p[k] is None:
            continue
        if low[k] is not None and not _le(low[k], p[k]):
            errors.append(f'Bus {k + 1} dispatch is below its minimum of {low[k]} MW.')
        if high[k] is not None and not _le(p[k], high[k]):
            errors.append(f'Bus {k + 1} dispatch exceeds its maximum of {high[k]} MW.')
        if complete[k] and demand[k] is not None:
            injection = p[k] - demand[k]
            if not _equal(net[k], injection):
                errors.append(f'Bus {k + 1} has net outflow {net[k]} MW and dispatch minus demand {injection} MW.')
    return errors


def solution_objective(data, solution):
    n = data['num_buses']
    errors = []
    cost = _vector(data, 'marginal_cost', n, errors)
    dispatch = _vector(solution, 'dispatch', n, errors)
    if errors:
        raise ValueError(' '.join(errors))
    return float(math.fsum(cost[k] * dispatch[k] for k in range(n)))


def _balanced_target(rng, demand, low, high, start_near_load):
    if start_near_load:
        target = [min(h, max(l, d)) for d, l, h in zip(demand, low, high)]
    else:
        target = [rng.uniform(l, h) for l, h in zip(low, high)]
    gap = math.fsum(demand) - math.fsum(target)
    order = list(range(len(target)))
    rng.shuffle(order)
    for k in order:
        if gap == 0.0:
            break
        movement = min(gap, high[k] - target[k]) if gap > 0 else max(gap, low[k] - target[k])
        target[k] += movement
        gap -= movement
    return target


def _dispatch_direction(edges, coeff, target, demand):
    n = len(target)
    injection = [p - d for p, d in zip(target, demand)]
    theta = [0.0] * n
    if n > 1 and any(injection):
        laplacian = np.zeros((n, n), dtype=float)
        for (u, v), b in zip(edges, coeff):
            laplacian[u, u] += b
            laplacian[v, v] += b
            laplacian[u, v] -= b
            laplacian[v, u] -= b
        try:
            theta[1:] = np.linalg.solve(laplacian[1:, 1:], injection[1:]).tolist()
        except np.linalg.LinAlgError:
            return None, None
    return theta, injection


def _step_interval(rows):
    left, right = 0.0, 1.0
    for slope, low, high in rows:
        if slope == 0.0:
            if not (_le(low, 0.0) and _le(0.0, high)):
                return None
        else:
            a, b = low / slope, high / slope
            left, right = max(left, min(a, b)), min(right, max(a, b))
    if left > right:
        if not _le(left, right):
            return None
        return max(0.0, min(1.0, left)), max(0.0, min(1.0, left))
    return left, right


def random_solutions(data, seed, count):
    if count <= 0:
        return []
    n, m, edges, switches, errors = _layout(data)
    if errors:
        return []
    demand = _vector(data, 'demand', n, errors)
    low = _vector(data, 'min_generation', n, errors)
    high = _vector(data, 'max_generation', n, errors)
    b = _vector(data, 'susceptance', m, errors)
    forward = _vector(data, 'forward_limit', m, errors)
    reverse = _vector(data, 'reverse_limit', m, errors)
    if errors:
        return []
    rng = random.Random(seed)
    interior = all(l < d < h for l, d, h in zip(low, demand, high))
    local = all(_le(l, d) and _le(d, h) for l, d, h in zip(low, demand, high))
    solutions = []
    seen = set()
    width = len(switches)
    mask_limit = (1 << width) - 1
    first_mask = rng.getrandbits(width)
    stride = rng.getrandbits(width) | 1
    for trial in range(max(32, 8 * count)):
        if len(solutions) == count:
            break
        mask = (first_mask + trial * stride) & mask_limit
        if not local and trial < 2:
            mask = mask_limit if trial == 0 else 0
        status = [(mask >> k) & 1 for k in range(width)]
        coeff = list(b)
        for e, x in zip(switches, status):
            if x == 0:
                coeff[e] = 0.0
        if interior:
            theta = [0.0] + [rng.uniform(-1.0, 1.0) for _ in range(n - 1)]
            injection = None
        else:
            target = _balanced_target(rng, demand, low, high, trial % 2 == 0 and not local)
            theta, injection = _dispatch_direction(edges, coeff, target, demand)
            if theta is None:
                if not local:
                    continue
                theta, injection = [0.0] * n, [0.0] * n
        flows = [c * (theta[u] - theta[v]) for (u, v), c in zip(edges, coeff)]
        if injection is None:
            injection = [0.0] * n
            for (u, v), f in zip(edges, flows):
                injection[u] += f
                injection[v] -= f
        rows = [(f, -r, h) for f, r, h in zip(flows, reverse, forward)]
        rows.extend((delta, l - d, h - d) for delta, d, l, h in zip(injection, demand, low, high))
        interval = _step_interval(rows)
        if interval is None:
            if not local:
                continue
            step = 0.0
        else:
            left, right = interval
            step = left + (right - left) * rng.uniform(0.05, 0.95)
        candidate = {'line_in_service': status,
                     'dispatch': [d + step * delta for d, delta in zip(demand, injection)],
                     'flow': [step * f for f in flows],
                     'voltage_angle': [step * angle for angle in theta]}
        signature = (mask, tuple(candidate['voltage_angle']))
        if signature not in seen and not check_solution(data, candidate):
            seen.add(signature)
            solutions.append(candidate)
    return solutions
