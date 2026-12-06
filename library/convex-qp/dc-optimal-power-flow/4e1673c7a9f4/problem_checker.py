import math
import random
import numpy as np


OBJECTIVE_SENSE = 'minimize'


def _integer(x):
    return isinstance(x, (int, np.integer)) and not isinstance(x, (bool, np.bool_))


def _count(data, key):
    value = data[key]
    if not _integer(value) or value < 0:
        raise ValueError(f'{key} must be a nonnegative integer.')
    return int(value)


def _sequence(value):
    return isinstance(value, (list, tuple)) or (isinstance(value, np.ndarray) and value.ndim > 0)


def _rows(mapping, key):
    value = mapping.get(key) if isinstance(mapping, dict) else None
    return value if _sequence(value) else ()


def check_objects(data):
    errors = []
    ids = _rows(data, 'bus_ids')
    endpoints = _rows(data, 'branch_endpoints')
    generators = _rows(data, 'generator_buses')
    assets = data.get('synthetic_assets', {})
    counts = {}
    for kind, key, rows in [('bus', 'num_buses', ids), ('branch', 'num_branches', endpoints), ('generator', 'num_generators', generators)]:
        try:
            counts[kind] = _count(data, key)
            if counts[kind] != len(rows):
                errors.append(f'The {kind} count is {counts[kind]}, but the object field contains {len(rows)} entries.')
        except (KeyError, ValueError) as exc:
            errors.append(str(exc))
            counts[kind] = len(rows)
    for i in range(max(counts['bus'], len(ids))):
        if i >= len(ids) or not _integer(ids[i]) or ids[i] != i + 1:
            errors.append(f'Bus entry {i + 1} must have internal identifier {i + 1}.')
    known = {int(v) for v in ids if _integer(v) and 1 <= v <= counts['bus']}
    for kind, entries, records in [('branch', endpoints, _rows(assets, 'circuits')), ('generator', generators, _rows(assets, 'units'))]:
        for k in range(max(counts[kind], len(entries))):
            entry = entries[k] if k < len(entries) else None
            if kind == 'branch':
                if not (_sequence(entry) and len(entry) == 2 and all(_integer(v) and v in known for v in entry)):
                    errors.append(f'Branch {k + 1} must have an ordered pair of existing bus terminals.')
            elif not (_integer(entry) and entry in known):
                errors.append(f'Generator {k + 1} must be connected to one existing bus.')
            record = records[k] if k < len(records) else None
            status = record.get('in_service') if isinstance(record, dict) else None
            if not isinstance(status, (bool, np.bool_)):
                errors.append(f'{kind.capitalize()} {k + 1} lacks a boolean in_service flag.')
            elif not status:
                errors.append(f'{kind.capitalize()} {k + 1} is out of service.')
    return errors


def _array(mapping, key, shape):
    if not isinstance(mapping, dict) or key not in mapping:
        raise ValueError(f'Missing field {key}.')
    a = np.asarray(mapping[key])
    if a.shape == (0,) and len(shape) == 2 and shape[0] == 0:
        a = a.reshape(shape)
    if a.shape != shape or a.dtype.kind not in 'iuf' or not np.all(np.isfinite(a)):
        raise ValueError(f'{key} must contain finite real numbers with shape {shape}.')
    return a


def _indices(data, key, shape, n):
    a = _array(data, key, shape)
    if a.size and (a.dtype.kind not in 'iu' or np.any(a < 1) or np.any(a > n)):
        raise ValueError(f'{key} must contain internal bus identifiers from 1 through {n}.')
    return a.astype(np.intp) - 1


def _network(data):
    n = _count(data, 'num_buses')
    m = _count(data, 'num_branches')
    g = _count(data, 'num_generators')
    ids = _indices(data, 'bus_ids', (n,), n)
    if not np.array_equal(ids, np.arange(n)):
        raise ValueError('The bus identifiers must be in consecutive internal order.')
    send, receive = _indices(data, 'branch_endpoints', (m, 2), n).T
    units = _indices(data, 'generator_buses', (g,), n)
    nr = len(data['reference_buses'])
    refs = _indices(data, 'reference_buses', (nr,), n)
    angles = _array(data, 'reference_angles_rad', (nr,)).astype(float)
    base = float(_array(data, 'base_mva', ()))
    x = _array(data, 'branch_reactance_pu', (m,)).astype(float)
    tap = _array(data, 'branch_tap_ratio', (m,)).astype(float)
    if np.any(x == 0) or np.any(tap == 0):
        raise ValueError('Branch flow requires nonzero reactance and effective tap magnitude.')
    gain = base / (x * tap)
    shift = _array(data, 'branch_shift_rad', (m,)).astype(float)
    rating = _array(data, 'branch_rating_mw', (m,)).astype(float)
    load = _array(data, 'demand_mw', (n,)).astype(float) + _array(data, 'shunt_demand_mw', (n,))
    low = _array(data, 'generator_min_mw', (g,)).astype(float)
    high = _array(data, 'generator_max_mw', (g,)).astype(float)
    return send, receive, gain, shift, rating, load, units, low, high, refs, angles


def _tol(a, b):
    return 1e-6 + 1e-6 * np.maximum(np.abs(a), np.abs(b))


def _power(net, theta):
    send, receive, gain, shift, rating, load = net[:6]
    flow = gain * (theta[send] - theta[receive] - shift)
    outgoing = np.bincount(send, weights=flow, minlength=len(load))
    incoming = np.bincount(receive, weights=flow, minlength=len(load))
    return flow, load + (outgoing - incoming)


def check_solution(data, solution):
    try:
        net = _network(data)
    except (TypeError, ValueError, KeyError, OverflowError) as exc:
        return [f'Cannot evaluate the network. {exc}']
    send, receive, gain, shift, rating, load, units, low, high, refs, specified = net
    errors = []
    p = theta = None
    try:
        p = _array(solution, 'generator_output_mw', (len(units),)).astype(float)
    except (TypeError, ValueError, OverflowError) as exc:
        errors.append(str(exc))
    try:
        theta = _array(solution, 'bus_angle_rad', (len(load),)).astype(float)
    except (TypeError, ValueError, OverflowError) as exc:
        errors.append(str(exc))
    if p is not None:
        for k in np.flatnonzero((low - p > _tol(low, p)) | (p - high > _tol(p, high))):
            errors.append(f'Generator {k + 1} produces {p[k]:.12g} MW outside [{low[k]:.12g}, {high[k]:.12g}] MW.')
    if theta is not None:
        for r in np.flatnonzero(np.abs(theta[refs] - specified) > _tol(theta[refs], specified)):
            errors.append(f'Reference entry {r + 1} requires {specified[r]:.12g} radians at bus {refs[r] + 1}, which has {theta[refs[r]]:.12g}.')
        flow, required = _power(net, theta)
        for k in np.flatnonzero((rating > 0) & (~np.isfinite(flow) | (np.abs(flow) - rating > _tol(flow, rating)))):
            errors.append(f'Branch {k + 1} carries {flow[k]:.12g} MW with a rating of {rating[k]:.12g} MW.')
        if p is not None:
            actual = np.bincount(units, weights=p, minlength=len(load))
            bad = ~np.isfinite(actual) | ~np.isfinite(required) | (np.abs(actual - required) > _tol(actual, required))
            for i in np.flatnonzero(bad):
                errors.append(f'Bus {i + 1} generates {actual[i]:.12g} MW and requires {required[i]:.12g} MW including net exports.')
    return errors


def solution_objective(data, solution):
    g = _count(data, 'num_generators')
    p = _array(solution, 'generator_output_mw', (g,)).astype(float)
    quadratic, linear, constant = _array(data, 'generator_cost_coefficients', (g, 3)).astype(float).T
    return math.fsum((quadratic * p + linear) * p + constant)


def _split_output(required, groups, low, high, rng):
    p = low.copy()
    for i, group in enumerate(groups):
        if not group:
            continue
        order = rng.sample(group, len(group))
        remaining = math.fsum(high[k] - low[k] for k in order)
        needed = min(remaining, max(0.0, required[i] - math.fsum(low[k] for k in order)))
        for k in order:
            width = high[k] - low[k]
            remaining = max(0.0, remaining - width)
            upper = min(width, needed)
            lower = min(upper, max(0.0, needed - remaining))
            take = rng.uniform(lower, upper)
            p[k] += take
            needed = max(0.0, needed - take)
    return p


def _restrict(left, right, value, slope, low, high):
    if slope == 0:
        return left, right
    a, b = (low - value) / slope, (high - value) / slope
    return max(left, min(a, b)), min(right, max(a, b))


def _move_angles(net, start, incident, bus_low, bus_high, free, rng):
    send, receive, gain, shift, rating = net[:5]
    theta = start.copy()
    flow, required = _power(net, theta)
    for i in rng.sample(free, len(free)):
        left, right = -1.0, 1.0
        slope = {}
        for k, j, sign in incident[i]:
            slope[j] = slope.get(j, 0.0) - gain[k]
            if rating[k] > 0:
                left, right = _restrict(left, right, flow[k], sign * gain[k], -rating[k], rating[k])
        slope[i] = -math.fsum(slope.values())
        for j, derivative in slope.items():
            left, right = _restrict(left, right, required[j], derivative, bus_low[j], bus_high[j])
        if left >= right:
            continue
        step = rng.uniform(left, right)
        theta[i] += step
        for j, derivative in slope.items():
            required[j] += derivative * step
        for k, j, sign in incident[i]:
            flow[k] += sign * gain[k] * step
    return theta


def _projection_samples(net, start, rng, attempts):
    # Coordinates are scaled bus angles, MW outputs, and signed MW flows.
    send, receive, gain, shift, rating, load, units, low, high, refs, specified = net
    n, g, m = len(load), len(units), len(gain)
    size = n + g + m
    if not size:
        return
    scale = max(1.0, float(np.median(np.abs(gain)))) if m else 1.0
    limits = np.where(rating > 0, rating, np.inf)
    lower = np.concatenate((np.full(n, -np.inf), low, -limits))
    upper = np.concatenate((np.full(n, np.inf), high, limits))
    lower[refs] = specified * scale
    upper[refs] = specified * scale
    line = np.arange(m)
    flow_col = n + g + line
    rows = np.concatenate((units, send, receive, n + line, n + line, n + line))
    cols = np.concatenate((n + np.arange(g), flow_col, flow_col, flow_col, send, receive))
    coeff = np.concatenate((np.ones(g), -np.ones(m), np.ones(m), np.ones(m), -gain / scale, gain / scale))
    rhs = np.concatenate((load, -gain * shift))
    dense = max(size, len(rhs)) <= 450
    if dense:
        matrix = np.zeros((len(rhs), size))
        np.add.at(matrix, (rows, cols), coeff)
        norm = np.linalg.norm(matrix, axis=1)
        norm[norm == 0] = 1.0
        matrix /= norm[:, None]
        target = rhs / norm
        inverse = np.linalg.pinv(matrix)
    else:
        # Each occurrence of a variable has a local copy. The box projection
        # averages its copies. The other projection enforces each row locally.
        orphan = np.flatnonzero(np.bincount(cols, minlength=size) == 0)
        rows = np.concatenate((rows, np.full(len(orphan), len(rhs), dtype=int)))
        cols = np.concatenate((cols, orphan))
        coeff = np.concatenate((coeff, np.zeros(len(orphan))))
        target = np.append(rhs, 0.0)
        frequency = np.bincount(cols, minlength=size)
        norm2 = np.bincount(rows, weights=coeff * coeff, minlength=len(target))
        norm2[norm2 == 0] = 1.0
    magnitude = max(1.0, float(np.mean(np.abs(load))) if n else 0.0)
    center = np.concatenate((start * scale, 0.5 * low + 0.5 * high, _power(net, start)[0]))
    for attempt in range(attempts):
        noise = np.fromiter((rng.uniform(-1.0, 1.0) for _ in range(size)), dtype=float, count=size)
        initial = center + magnitude * noise
        z = initial if dense else initial[cols]
        for iteration in range(4096):
            mean = z if dense else np.bincount(cols, weights=z, minlength=size) / frequency
            point = np.clip(mean, lower, upper)
            if iteration % 24 == 0 or iteration == 4095:
                theta = point[:n] / scale
                p = point[n:n + g]
                flow, required = _power(net, theta)
                actual = np.bincount(units, weights=p, minlength=n)
                factor = 1.0 if iteration == 4095 else 0.0001
                if np.all(np.abs(actual - required) <= factor * _tol(actual, required)) and np.all((rating <= 0) | (np.abs(flow) - rating <= factor * _tol(flow, rating))):
                    yield theta.copy(), p.copy()
                    break
            if dense:
                reflected = 2.0 * point - z
                z += reflected + inverse @ (target - matrix @ reflected) - point
            else:
                common = point[cols]
                reflected = 2.0 * common - z
                residual = target - np.bincount(rows, weights=coeff * reflected, minlength=len(target))
                z += reflected + coeff * (residual / norm2)[rows] - common


def random_solutions(data, seed, count):
    if count <= 0:
        return []
    rng = random.Random(seed)
    net = _network(data)
    send, receive, gain, shift, rating, load, units, low, high, refs, specified = net
    n = len(load)
    results = []
    vectors = []

    def record(theta, p):
        candidate = {'bus_angle_rad': theta.tolist(), 'generator_output_mw': p.tolist()}
        if check_solution(data, candidate):
            return False
        vector = np.concatenate((theta, p))
        if any(np.allclose(vector, old, rtol=1e-11, atol=1e-11) for old in vectors):
            return False
        results.append(candidate)
        vectors.append(vector)
        return True

    groups = [[] for _ in range(n)]
    incident = [[] for _ in range(n)]
    for k, i in enumerate(units):
        groups[i].append(k)
    for k, (i, j) in enumerate(zip(send, receive)):
        if i != j:
            incident[i].append((k, j, 1))
            incident[j].append((k, i, -1))
    bus_low = np.bincount(units, weights=low, minlength=n)
    bus_high = np.bincount(units, weights=high, minlength=n)
    free = sorted(set(range(n)).difference(refs))
    start = np.zeros(n)
    sites = _rows(data.get('synthetic_assets', {}), 'sites')
    if len(sites) == n:
        try:
            angles = np.array([math.radians(site['planted_angle_deg']) for site in sites])
            if np.all(np.isfinite(angles)):
                start = angles
        except (KeyError, TypeError, ValueError, OverflowError):
            pass
    start[refs] = specified
    p = _split_output(_power(net, start)[1], groups, low, high, rng)
    initial = {'bus_angle_rad': start.tolist(), 'generator_output_mw': p.tolist()}
    if not check_solution(data, initial):
        current = start
        for _ in range(count + 2):
            theta = _move_angles(net, current, incident, bus_low, bus_high, free, rng)
            dispatch = _split_output(_power(net, theta)[1], groups, low, high, rng)
            if record(theta, dispatch):
                current = theta
                if len(results) == count:
                    return results
            elif len(results) >= 2:
                break
            elif np.array_equal(current, theta) and all(len(group) <= 1 for group in groups):
                break
        record(start, p)
    if len(results) < count:
        for theta, dispatch in _projection_samples(net, start, rng, min(count + 2, 6)):
            record(theta, dispatch)
            if len(results) == count:
                return results
    # Convex combinations preserve the linear DC equations and all interval bounds.
    if len(vectors) >= 2:
        for _ in range(3 * (count - len(results))):
            a, b = rng.sample(vectors, 2)
            weight = rng.uniform(0.05, 0.95)
            mixed = a + weight * (b - a)
            record(mixed[:n], mixed[n:])
            if len(results) == count:
                break
    return results