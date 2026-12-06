import math
import random
import numpy as np

OBJECTIVE_SENSE = 'maximize'


def _sequence(value):
    return isinstance(value, (list, tuple)) or (isinstance(value, np.ndarray) and value.ndim > 0)


def _number(value):
    return isinstance(value, (int, float, np.integer, np.floating, np.bool_)) and math.isfinite(value)


def _integer(value):
    return isinstance(value, (int, np.integer)) and not isinstance(value, (bool, np.bool_))


def _bit(value):
    return _number(value) and value in (0, 1)


def _point(value):
    return _sequence(value) and len(value) == 3 and all(_number(v) for v in value)


def _radius(value):
    return _number(value) and value > 0


def _on_radius(point, radius):
    return _point(point) and _radius(radius) and math.isclose(math.hypot(*point), radius, rel_tol=1e-10, abs_tol=1e-7)


def _coarse_point(radius, panel, slot):
    azimuth = math.pi * (0.75 + 0.5 * panel)
    latitude = math.radians(18)
    c, s = math.cos(azimuth), math.sin(azimuth)
    h, v = math.cos(latitude), math.sin(latitude)
    east = 17.0 * (slot % 4 - 1.5)
    north = 17.0 * (slot // 4 - 1)
    vector = ((radius*h - north*v)*c - east*s, (radius*h - north*v)*s + east*c, radius*v + north*h)
    scale = radius / math.hypot(*vector)
    return tuple(scale * a for a in vector)


def _registered(i, points, parents, coarse, radius):
    if not _radius(radius) or not _sequence(parents) or i >= len(parents) or not _sequence(parents[i]):
        return False
    pair = parents[i]
    if i in coarse:
        if len(pair) != 0 or len(coarse[i]) != 1:
            return False
        panel, slot = coarse[i][0]
        return slot < 12 and math.dist(points[i], _coarse_point(radius, panel, slot)) <= 1e-7
    if len(pair) != 2 or not all(_integer(j) and 0 <= j < len(points) and len(coarse.get(j, ())) == 1 for j in pair):
        return False
    p, q = pair
    panel, a = coarse[p][0]
    other_panel, b = coarse[q][0]
    if panel != other_panel or max(a, b) >= 12:
        return False
    delta = (b // 4 - a // 4, b % 4 - a % 4)
    if delta not in ((0, 1), (0, -1), (1, 0), (-1, 0), (1, 1), (-1, -1)):
        return False
    for j, slot in ((p, a), (q, b)):
        if not _point(points[j]) or math.dist(points[j], _coarse_point(radius, panel, slot)) > 1e-7:
            return False
    direction = tuple(u + v for u, v in zip(points[p], points[q]))
    length = math.hypot(*direction)
    return length > 0 and math.dist(points[i], tuple(radius * u / length for u in direction)) <= 1e-7


def check_objects(data):
    errors = []
    head = data.get('head_model')
    head = head if isinstance(head, dict) else {}
    radius = head.get('scalp_radius_mm')
    points = data.get('scalp_positions')
    if not _sequence(points):
        errors.append('Candidate optode positions lack scalp coordinates.')
        points = ()
    n = data.get('position_count')
    if not _integer(n) or n != len(points):
        errors.append('The number of scalp positions disagrees with position_count.')
    coarse = {}
    panels = head.get('coarse_sites_by_panel')
    if _sequence(panels):
        for panel, sites in enumerate(panels):
            if _sequence(sites):
                for slot, j in enumerate(sites):
                    if _integer(j) and 0 <= j < len(points):
                        coarse.setdefault(j, []).append((panel, slot))
    for i, point in enumerate(points):
        if not _on_radius(point, radius):
            errors.append(f'Candidate optode position {i} cannot be located on the supplied scalp surface.')
        elif not _registered(i, points, head.get('midpoint_parents'), coarse, radius):
            errors.append(f'Candidate optode position {i} cannot be located in the supplied scalp reference grid.')

    nodes, mask = data.get('cortical_nodes'), data.get('roi_mask')
    if not _sequence(nodes) or not _sequence(mask) or len(nodes) != len(mask):
        errors.append('The cortical ROI requires one mask entry per gray-matter surface node.')
    nodes = nodes if _sequence(nodes) else ()
    mask = mask if _sequence(mask) else ()
    phase = head.get('fold_phase_rad')
    center, roi_radius = head.get('roi_center_mm'), head.get('roi_radius_mm')
    surface_known = _radius(radius) and _number(phase)
    sphere_known = _point(center) and _radius(roi_radius)
    if not surface_known:
        errors.append('The cortical ROI lacks the geometry needed to locate its gray-matter surface.')
    if not sphere_known:
        errors.append('The cortical ROI lacks the center or radius needed to check membership.')
    for i, point in enumerate(nodes):
        if not _point(point):
            errors.append(f'Cortical ROI node {i} lacks finite three-dimensional coordinates.')
            continue
        if surface_known:
            x, y, z = point
            longitude = math.atan2(y, x)
            latitude = math.atan2(z, math.hypot(x, y))
            gray = radius - 15.0 - 4.0 * math.sin(18.0 * longitude + phase) * math.cos(12.0 * latitude)
            if not _on_radius(point, gray):
                errors.append(f'Cortical ROI mask entry {i} refers to a node off the gray-matter surface.')
        if i < len(mask) and _bit(mask[i]) and sphere_known:
            if bool(mask[i]) != (math.dist(point, center) <= roi_radius):
                errors.append(f'Cortical ROI mask entry {i} disagrees with membership in its sphere.')
    for i, value in enumerate(mask):
        if not _bit(value):
            errors.append(f'Cortical ROI mask entry {i} is not binary.')
    if not _integer(data.get('roi_node_count')) or data['roi_node_count'] != sum(_bit(v) and v == 1 for v in mask):
        errors.append('The cortical ROI node count disagrees with the mask.')

    channels = data.get('channels')
    if not _sequence(channels):
        errors.append('The viable measurement channel field is missing or malformed.')
        return errors
    low, high = data.get('min_channel_distance'), data.get('max_channel_distance')
    for i, pair in enumerate(channels):
        if not _sequence(pair) or len(pair) != 2 or not all(_integer(j) and 0 <= j < len(points) for j in pair):
            errors.append(f'Measurement channel {i} lacks two valid position indices.')
            continue
        p, q = pair
        if p == q or not _point(points[p]) or not _point(points[q]):
            errors.append(f'Measurement channel {i} lacks distinct endpoints with valid coordinates.')
        elif not (_number(low) and _number(high) and low <= math.dist(points[p], points[q]) <= high):
            errors.append(f'Measurement channel {i} at ({p}, {q}) fails the viable separation condition.')
    return errors


def _prepare(data):
    n, points = data['position_count'], data['scalp_positions']
    if not _integer(n) or not _sequence(points) or len(points) != n or not all(_point(p) for p in points):
        raise ValueError('Scalp coordinates must identify every declared position.')
    mask, nodes = data['roi_mask'], data['cortical_nodes']
    if not _sequence(mask) or not _sequence(nodes) or len(mask) != len(nodes) or not all(_bit(v) for v in mask):
        raise ValueError('A binary ROI mask is required over all cortical nodes.')
    m = sum(int(v) for v in mask)
    if m == 0 or not _integer(data['roi_node_count']) or data['roi_node_count'] != m:
        raise ValueError('The objective requires a positive ROI count equal to the mask population.')
    for field in ('source_count', 'detector_count'):
        if not _integer(data[field]) or data[field] < 0:
            raise ValueError(f'{field} must be a nonnegative integer.')
    physical = data['min_optode_distance']
    low, high = data['min_channel_distance'], data['max_channel_distance']
    if not all(_number(v) for v in (physical, low, high)):
        raise ValueError('Optode and channel separation bounds must be finite.')
    physical_ok, cross_ok = [0] * n, [0] * n
    row_index = {}
    for p, start in enumerate(points):
        for q, end in enumerate(points):
            if p == q:
                continue
            distance = math.dist(start, end)
            if distance >= physical:
                physical_ok[p] |= 1 << q
            if low <= distance <= high:
                row_index[p, q] = len(row_index)
                if distance >= physical:
                    cross_ok[p] |= 1 << q
    if len(data['channel_sensitivity']) != len(row_index):
        raise ValueError('The PMDF table requires one sparse row per geometrically viable ordered channel.')
    return n, m, physical_ok, cross_ok, row_index


def _signal(data, m, row_index, sources, detectors):
    terms = [[] for _ in range(m)]
    for p in sources:
        for q in detectors:
            i = row_index.get((p, q))
            if i is None:
                continue
            row = data['channel_sensitivity'][i]
            seen = set()
            for v, sensitivity in row:
                if not _integer(v) or not 0 <= v < m or v in seen or not _number(sensitivity) or sensitivity < 0:
                    raise ValueError(f'Invalid sparse sensitivity entry for channel ({p}, {q}).')
                seen.add(v)
                terms[v].append(sensitivity)
    return [math.fsum(values) for values in terms]


def _vector(value, name, size, binary, errors):
    if not _sequence(value) or len(value) != size:
        errors.append(f'{name} must have {size} entries.')
        return None
    for i, v in enumerate(value):
        if binary and not _bit(v):
            errors.append(f'{name}[{i}] must be binary.')
            return None
        if not binary and (not _number(v) or v < 0):
            errors.append(f'{name}[{i}] must be finite and nonnegative.')
            return None
    return value


def check_solution(data, solution):
    try:
        n, m, physical_ok, _, row_index = _prepare(data)
    except (KeyError, TypeError, ValueError, OverflowError) as exc:
        return [f'Placement data cannot be evaluated ({exc}).']
    if not isinstance(solution, dict):
        return ['The solution must supply the placement, pair, sensitivity, and coverage fields.']
    errors = []
    x = _vector(solution.get('source_at'), 'source_at', n, True, errors)
    y = _vector(solution.get('detector_at'), 'detector_at', n, True, errors)
    signal = _vector(solution.get('node_sensitivity'), 'node_sensitivity', m, False, errors)
    credit = _vector(solution.get('node_covered'), 'node_covered', m, True, errors)
    sources = [] if x is None else [p for p in range(n) if x[p]]
    detectors = [] if y is None else [q for q in range(n) if y[q]]
    if x is not None and len(sources) != data['source_count']:
        errors.append(f'Placed {len(sources)} sources, but {data["source_count"]} are required.')
    if y is not None and len(detectors) != data['detector_count']:
        errors.append(f'Placed {len(detectors)} detectors, but {data["detector_count"]} are required.')
    for p in sorted(set(sources).intersection(detectors)):
        errors.append(f'Position {p} holds both a source and a detector.')
    occupied = sorted(set(sources).union(detectors))
    for i, p in enumerate(occupied):
        for q in occupied[i + 1:]:
            if not (physical_ok[p] & (1 << q)):
                errors.append(f'Optodes at {p} and {q} violate the minimum physical separation.')
    for p in sources:
        for q in detectors:
            if p != q and (p, q) not in row_index:
                errors.append(f'Source {p} and detector {q} violate the permitted channel separation.')
    pairs = solution.get('pair_selected')
    if not _sequence(pairs) or len(pairs) != n:
        errors.append(f'pair_selected must have {n} source rows.')
    else:
        for p, row in enumerate(pairs):
            row = _vector(row, f'pair_selected[{p}]', n, True, errors)
            if row is not None and x is not None and y is not None:
                for q, z in enumerate(row):
                    if z != int(x[p]) * int(y[q]):
                        errors.append(f'pair_selected[{p}][{q}] disagrees with the endpoint product.')
    expected = None
    if x is not None and y is not None:
        try:
            expected = _signal(data, m, row_index, sources, detectors)
        except (TypeError, ValueError, OverflowError) as exc:
            errors.append(f'Channel sensitivities cannot be evaluated ({exc}).')
    for v in range(m):
        if expected is not None and signal is not None and not math.isclose(expected[v], signal[v], rel_tol=1e-8, abs_tol=1e-9):
            errors.append(f'node_sensitivity[{v}] disagrees with the sum over placed channels.')
        if credit is not None and credit[v]:
            threshold = data['coverage_threshold']
            if any(values is not None and values[v] < threshold for values in (expected, signal)):
                errors.append(f'ROI node {v} receives credit below the coverage threshold.')
    return errors


def solution_objective(data, solution):
    _, m, _, _, row_index = _prepare(data)
    sources = [p for p, value in enumerate(solution['source_at']) if value == 1]
    detectors = [q for q, value in enumerate(solution['detector_at']) if value == 1]
    signal = _signal(data, m, row_index, sources, detectors)
    sensitivity_term = math.fsum(signal) / data['sensitivity_normalizer']
    return float(sensitivity_term + data['coverage_weight'] * math.fsum(solution['node_covered']) / m)


def _placements(n, ns, nd, physical_ok, cross_ok, rng):
    order = list(range(n))
    rng.shuffle(order)
    full = (1 << n) - 1

    def select(available, need, chosen, other, other_need):
        if available.bit_count() < need or other.bit_count() < other_need:
            return
        if need == 0:
            yield chosen, other
            return
        for p in order:
            bit = 1 << p
            if available & bit:
                available ^= bit
                yield from select(available & physical_ok[p], need - 1, chosen | bit, other & cross_ok[p], other_need)
                if available.bit_count() < need:
                    break

    sources_first = bool(rng.getrandbits(1))
    first, second = (ns, nd) if sources_first else (nd, ns)
    for a, remaining in select(full, first, 0, full, second):
        for b, _ in select(remaining, second, 0, 0, 0):
            yield (a, b) if sources_first else (b, a)


def random_solutions(data, seed, count):
    if count <= 0:
        return []
    n, m, physical_ok, cross_ok, row_index = _prepare(data)
    rng = random.Random(seed)
    answers = []
    for source_bits, detector_bits in _placements(n, data['source_count'], data['detector_count'], physical_ok, cross_ok, rng):
        x = [(source_bits >> p) & 1 for p in range(n)]
        y = [(detector_bits >> q) & 1 for q in range(n)]
        signal = _signal(data, m, row_index, [p for p in range(n) if x[p]], [q for q in range(n) if y[q]])
        credit = [int(v >= data['coverage_threshold']) for v in signal]
        answers.append({'source_at': x, 'detector_at': y, 'pair_selected': [[a*b for b in y] for a in x], 'node_sensitivity': signal, 'node_covered': credit})
        if len(answers) == count:
            return answers

    # Once all placements have been used, enumerate distinct legal credit choices.
    for base in tuple(answers):
        eligible = [v for v, bit in enumerate(base['node_covered']) if bit]
        full = (1 << len(eligible)) - 1
        bits = rng.getrandbits(len(eligible))
        step = rng.getrandbits(len(eligible)) | 1
        for _ in range(full + 1):
            if bits != full:
                credit = [0] * m
                for j, v in enumerate(eligible):
                    credit[v] = (bits >> j) & 1
                answers.append({'source_at': base['source_at'].copy(), 'detector_at': base['detector_at'].copy(), 'pair_selected': [row.copy() for row in base['pair_selected']], 'node_sensitivity': base['node_sensitivity'].copy(), 'node_covered': credit})
                if len(answers) == count:
                    return answers
            bits = (bits + step) & full
    return answers
