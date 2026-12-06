import math
import random


OBJECTIVE_SENSE = 'maximize'


def _tol(a, b):
    return 1e-6 + 1e-6 * max(abs(a), abs(b))


def _leq(a, b):
    return a <= b or (math.isfinite(a) and math.isfinite(b) and a - b <= _tol(a, b))


def _number(value):
    if isinstance(value, (str, bytes)) or not math.isfinite(value):
        raise ValueError('a finite number is required')
    return float(value)


def _point(value):
    if len(value) != 2:
        raise ValueError('a point needs two coordinates')
    return (_number(value[0]), _number(value[1]))


def _cross(a, b, p):
    return (b[0] - a[0]) * (p[1] - a[1]) - (b[1] - a[1]) * (p[0] - a[0])


def _edges(ring):
    return zip(ring, ring[1:] + ring[:1])


def _area(ring):
    if len(ring) < 3:
        return 0.0
    a = ring[0]
    return 0.5 * math.fsum(_cross(a, ring[i], ring[i + 1]) for i in range(1, len(ring) - 1))


def _box(points):
    xs, ys = zip(*points)
    return min(xs), min(ys), max(xs), max(ys)


def _overlap(a, b, eps):
    return (a[0] <= b[2] + eps and b[0] <= a[2] + eps and
            a[1] <= b[3] + eps and b[1] <= a[3] + eps)


def _epsilon(box):
    return 32 * math.ulp(max(1.0, *(abs(v) for v in box)))


def _side(a, b, p, eps):
    value = _cross(a, b, p)
    return 0.0 if abs(value) <= eps * math.dist(a, b) else value


def _intersects(a, b, c, d, eps):
    if not _overlap(_box((a, b)), _box((c, d)), eps):
        return False
    u, v = _side(a, b, c, eps), _side(a, b, d, eps)
    w, z = _side(c, d, a, eps), _side(c, d, b, eps)
    return min(u, v) <= 0 <= max(u, v) and min(w, z) <= 0 <= max(w, z)


def _ring(raw):
    ring = []
    for value in raw:
        p = _point(value)
        if not ring or p != ring[-1]:
            ring.append(p)
    if len(ring) > 1 and ring[0] == ring[-1]:
        ring.pop()
    if len(ring) < 3:
        raise ValueError('the ring has fewer than three vertices')
    eps = _epsilon(_box(ring))
    changed = True
    while changed and len(ring) >= 3:
        changed = False
        for i, p in enumerate(ring):
            a, b = ring[i - 1], ring[(i + 1) % len(ring)]
            if _side(a, b, p, eps) == 0:
                if a == b or not _overlap(_box((a, b)), _box((p,)), eps):
                    raise ValueError('the ring doubles back on an edge')
                ring.pop(i)
                changed = True
                break
    area = _area(ring)
    if area == 0:
        raise ValueError('the ring has zero area')
    sides = list(_edges(ring))
    for i, (a, b) in enumerate(sides):
        for j in range(i + 2, len(sides)):
            if i == 0 and j == len(sides) - 1:
                continue
            if _intersects(a, b, *sides[j], eps):
                raise ValueError('the ring crosses or touches itself')
    return ring if area > 0 else ring[::-1]


def _covers(cell, p, eps):
    return all(_side(a, b, p, eps) >= 0 for a, b in _edges(cell))


def _convex_parts(ring, eps):
    if all(_side(ring[i - 1], p, ring[(i + 1) % len(ring)], eps) >= 0 for i, p in enumerate(ring)):
        return [ring]
    remaining = list(ring)
    parts = []
    while len(remaining) > 3:
        n = len(remaining)
        for i, p in enumerate(remaining):
            before, after = (i - 1) % n, (i + 1) % n
            ear = [remaining[before], p, remaining[after]]
            if _side(*ear, eps) <= 0:
                continue
            if any(_covers(ear, q, eps) for k, q in enumerate(remaining) if k not in (before, i, after)):
                continue
            parts.append(ear)
            remaining.pop(i)
            break
        else:
            raise ValueError('the footprint cannot be decomposed into polygon pieces')
    return parts + [remaining]


def _tree(entries):
    if not entries:
        return None
    box = (min(e[3][0] for e in entries), min(e[3][1] for e in entries),
           max(e[3][2] for e in entries), max(e[3][3] for e in entries))
    if len(entries) <= 12:
        return box, entries, None, None
    axis = int(box[3] - box[1] > box[2] - box[0])
    ordered = sorted(entries, key=lambda e: e[3][axis] + e[3][axis + 2])
    mid = len(ordered) // 2
    return box, None, _tree(ordered[:mid]), _tree(ordered[mid:])


def _query(node, box, eps):
    if node is None or not _overlap(node[0], box, eps):
        return
    if node[1] is not None:
        for entry in node[1]:
            if _overlap(entry[3], box, eps):
                yield entry
    else:
        yield from _query(node[2], box, eps)
        yield from _query(node[3], box, eps)


def _network(data, errors):
    entries = []
    raw = data.get('fuel_breaks', [])
    if not isinstance(raw, (list, tuple)):
        raw = []
    n = data['num_breaks']
    for i in range(max(n, len(raw))):
        try:
            if i >= n or len(raw[i]) != 2:
                raise ValueError('expected one indexed segment with two endpoints')
            a, b = map(_point, raw[i])
            if a == b:
                raise ValueError('the segment has zero length')
            entries.append((i, a, b, _box((a, b))))
        except (IndexError, KeyError, ValueError, TypeError, OverflowError) as exc:
            errors.append(f'fuel_breaks[{i}] is not an identifiable treatment segment ({exc}).')
    return _tree(entries)


def _hits(parts, a, b, eps):
    for cell in parts:
        if _covers(cell, a, eps) or _covers(cell, b, eps):
            return True
        if any(_intersects(a, b, c, d, eps) for c, d in _edges(cell)):
            return True
    return False


def _fire(data, j, tree):
    k = data['sample_fire_ids'][j]
    if type(k) is not int or not 0 <= k < data['num_simulated_fires']:
        raise ValueError('the simulated-fire index is invalid')
    footprint = _ring(data['fire_footprints'][k])
    box = _box(footprint)
    eps = _epsilon(box)
    parts = _convex_parts(footprint, eps)
    hits = [(i, a, b) for i, a, b, bounds in _query(tree, box, eps) if _hits(parts, a, b, eps)]
    return k, parts, hits, eps


def _edge_key(a, b):
    return (a, b) if a < b else (b, a)


def _crossing(a, b, u, v, start, end):
    if abs(u) > abs(v):
        a, b, u, v = b, a, v, u
    t = u / (u - v)
    x = a[0] + t * (b[0] - a[0])
    y = a[1] + t * (b[1] - a[1])
    if start[0] == end[0]:
        x = start[0]
    if start[1] == end[1]:
        y = start[1]
    return x, y


def _cut_cells(cells, a, b, eps):
    # Each shared edge gets one intersection, reused by both half-planes and all adjacent cells.
    crossings = {}
    result = []
    for cell in cells:
        distances = [_side(a, b, p, eps) for p in cell]
        if min(distances) >= 0 or max(distances) <= 0:
            result.append(cell)
            continue
        left, right = [], []
        for i, p in enumerate(cell):
            q = cell[i - 1]
            u, v = distances[i - 1], distances[i]
            if (u < 0 < v) or (v < 0 < u):
                key = _edge_key(q, p)
                if key not in crossings:
                    crossings[key] = _crossing(q, p, u, v, a, b)
                hit = crossings[key]
                left.append(hit)
                right.append(hit)
            if v >= 0:
                left.append(p)
            if v <= 0:
                right.append(p)
        result.extend((left, right))
    return result


def _barrier(p, q, hits, eps):
    length = math.dist(p, q)
    dx, dy = (q[0] - p[0]) / length, (q[1] - p[1]) / length
    intervals = []
    for i, a, b in hits:
        if _side(a, b, p, eps) or _side(a, b, q, eps):
            continue
        t = (a[0] - p[0]) * dx + (a[1] - p[1]) * dy
        u = (b[0] - p[0]) * dx + (b[1] - p[1]) * dy
        lo, hi = max(0.0, min(t, u)), min(length, max(t, u))
        if hi > lo + eps:
            intervals.append((lo, hi, i))
    covered = 0.0
    for lo, hi, i in sorted(intervals):
        if lo > covered + eps:
            return set()
        covered = max(covered, hi)
    if covered + eps < length:
        return set()
    return {i for lo, hi, i in intervals}


def _root(parent, i):
    while parent[i] != i:
        parent[i] = parent[parent[i]]
        i = parent[i]
    return i


def _partition(data, fire):
    k, parts, hits, eps = fire
    cells = parts
    for i, a, b in hits:
        cells = _cut_cells(cells, a, b, eps)
    parent = list(range(len(cells)))
    interfaces = {}
    walls = []
    for index, cell in enumerate(cells):
        for p, q in _edges(cell):
            if p == q:
                continue
            key = _edge_key(p, q)
            other = interfaces.pop(key, None)
            if other is None:
                interfaces[key] = index
                continue
            blockers = _barrier(p, q, hits, eps)
            if blockers:
                walls.append((index, other, blockers))
            else:
                parent[_root(parent, index)] = _root(parent, other)
    labels = [_root(parent, i) for i in range(len(cells))]
    if len(set(labels)) == 1:
        return cells, [], set()
    ignition = _point(data['ignition_points'][k])
    candidates = {label for cell, label in zip(cells, labels) if _covers(cell, ignition, eps)}
    if not candidates:
        raise ValueError('the ignition point lies outside the footprint')
    groups = {}
    for cell, label in zip(cells, labels):
        groups.setdefault(label, []).append(cell)
    selected = min(candidates, key=lambda label: (math.fsum(_area(c) for c in groups[label]), label))
    defining = set()
    for i, h, blockers in walls:
        if (labels[i] == selected) != (labels[h] == selected):
            defining.update(blockers)
    return cells, groups[selected], defining


def _required(data, k, defining):
    if not defining:
        return set()
    flames = data['fire_flame_lengths'][k]
    maximum = max(_number(flames[str(i)] if str(i) in flames else flames[i]) for i in defining)
    threshold = data['escape_flame_length']
    if threshold is None or _leq(maximum, float(threshold)):
        return defining
    return set()


def _clip_left(poly, a, b, eps):
    if not poly:
        return []
    result = []
    p = poly[-1]
    u = _side(a, b, p, eps)
    for q in poly:
        v = _side(a, b, q, eps)
        if (u < 0 < v) or (v < 0 < u):
            result.append(_crossing(p, q, u, v, a, b))
        if v >= 0:
            result.append(q)
        p, u = q, v
    return result


def _same_coverage(raw, selected, eps):
    if not selected or raw is None:
        return not selected and raw is None
    ring = _ring(raw)
    pieces = _convex_parts(ring, eps)
    supplied = _area(ring)
    expected = math.fsum(_area(cell) for cell in selected)
    tolerance = _tol(supplied, expected)
    if abs(supplied - expected) > tolerance:
        return False
    common_areas = []
    for cell in selected:
        bounds = _box(cell)
        for piece in pieces:
            if not _overlap(bounds, _box(piece), eps):
                continue
            overlap = piece
            for a, b in _edges(cell):
                overlap = _clip_left(overlap, a, b, eps)
                if len(overlap) < 3:
                    break
            common_areas.append(abs(_area(overlap)))
    return supplied + expected - 2 * math.fsum(common_areas) <= tolerance


def _id_set(row, n):
    if not isinstance(row, (list, tuple)):
        return None
    if any(type(i) is not int or not 0 <= i < n for i in row):
        return None
    result = set(row)
    return result if len(result) == len(row) else None


def check_objects(data):
    errors = []
    tree = _network(data, errors)
    incomplete_network = bool(errors)
    n, m = data['num_breaks'], data['num_fires']
    fields = ('sample_fire_ids', 'ignition_polygons', 'required_breaks')
    for field in fields:
        rows = data.get(field)
        if isinstance(rows, (list, tuple)):
            for j in range(m, len(rows)):
                errors.append(f'{field}[{j}] has no corresponding modeled fire.')
    for j in range(m):
        try:
            fire = _fire(data, j, tree)
            if not fire[2]:
                errors.append(f'sample_fire_ids[{j}] has no verifiable encounter with a candidate segment.')
        except (KeyError, IndexError, ValueError, TypeError, OverflowError) as exc:
            errors.append(f'sample_fire_ids[{j}] cannot establish a footprint encounter ({exc}).')
            fire = None
        try:
            if fire is None or incomplete_network:
                raise ValueError('incomplete footprint or network geometry')
            cells, selected, defining = _partition(data, fire)
        except (KeyError, IndexError, ValueError, TypeError, OverflowError) as exc:
            errors.append(f'ignition_polygons[{j}] cannot establish the smallest enclosing piece ({exc}).')
            errors.append(f'required_breaks[{j}] cannot establish the defining breaks ({exc}).')
            continue
        try:
            if not _same_coverage(data['ignition_polygons'][j], selected, fire[3]):
                raise ValueError('coverage differs from the ignition-containing piece of the split footprint')
        except (KeyError, IndexError, ValueError, TypeError, OverflowError) as exc:
            errors.append(f'ignition_polygons[{j}] violates the split-footprint condition ({exc}).')
        if 'ignition_polygon_breaks' in data:
            try:
                if _id_set(data['ignition_polygon_breaks'][j], n) != defining:
                    raise ValueError('segment membership differs from the geometric cut boundary')
            except (KeyError, IndexError, ValueError, TypeError) as exc:
                errors.append(f'ignition_polygon_breaks[{j}] misidentifies the defining segments ({exc}).')
        try:
            required = _required(data, fire[0], defining)
            if _id_set(data['required_breaks'][j], n) != required:
                raise ValueError('expected distinct qualifying segments ' + str(sorted(required)))
            if 'required_break_counts' in data and data['required_break_counts'][j] != len(required):
                raise ValueError('the recorded cardinality differs from the number of qualifying segments')
        except (KeyError, IndexError, ValueError, TypeError, OverflowError) as exc:
            errors.append(f'required_breaks[{j}] violates the boundary and flame-length condition ({exc}).')
    return errors


def _bits(solution, field, size, errors):
    row = solution.get(field) if isinstance(solution, dict) else None
    if not isinstance(row, (list, tuple)) or len(row) != size:
        errors.append(f'{field} must contain {size} ordered binary decisions.')
        return None
    result = []
    for i, value in enumerate(row):
        try:
            v = _number(value)
            bit = int(v > 0.5)
            if abs(v - bit) > _tol(v, bit):
                raise ValueError('nonbinary value')
            result.append(bit)
        except (ValueError, TypeError, OverflowError):
            errors.append(f'{field}[{i}] must be binary.')
            result.append(None)
    return result


def check_solution(data, solution):
    errors = []
    n, m = data['num_breaks'], data['num_fires']
    x = _bits(solution, 'treat_break', n, errors)
    y = _bits(solution, 'contain_fire', m, errors)
    if x is not None:
        investment = math.fsum(data['treatment_costs'][i] for i in range(n) if x[i] == 1)
        if not _leq(investment, data['treatment_budget']):
            errors.append(f'Selected treatment costs {investment} exceed budget {data["treatment_budget"]}.')
    if y is None or 1 not in y:
        return errors
    network_errors = []
    tree = _network(data, network_errors)
    for j, credit in enumerate(y):
        if credit != 1:
            continue
        try:
            if network_errors:
                raise ValueError('incomplete candidate network')
            fire = _fire(data, j, tree)
            cells, selected, defining = _partition(data, fire)
            if not selected:
                errors.append(f'Fire {j} receives credit although its footprint is unsplit.')
                continue
            required = _required(data, fire[0], defining)
            if not required:
                errors.append(f'Fire {j} receives credit although its boundary fails the flame-length condition.')
            elif x is not None:
                missing = sorted(i for i in required if x[i] != 1)
                if missing:
                    errors.append(f'Fire {j} receives credit with untreated defining segments {missing}.')
        except (KeyError, IndexError, ValueError, TypeError, OverflowError) as exc:
            errors.append(f'Containment credit for fire {j} cannot be established ({exc}).')
    return errors


def _columns(cells, y, eps):
    intervals = []
    for cell in cells:
        xs = []
        for a, b in _edges(cell):
            if abs(a[1] - y) <= eps:
                xs.append(a[0])
            if min(a[1], b[1]) < y < max(a[1], b[1]):
                t = (y - a[1]) / (b[1] - a[1])
                xs.append(a[0] + t * (b[0] - a[0]))
        if xs:
            lo = math.ceil((min(xs) - eps - 15) / 30)
            hi = math.floor((max(xs) + eps - 15) / 30)
            if lo <= hi:
                intervals.append((lo, hi))
    merged = []
    for lo, hi in sorted(intervals):
        if merged and lo <= merged[-1][1] + 1:
            merged[-1] = (merged[-1][0], max(hi, merged[-1][1]))
        else:
            merged.append((lo, hi))
    return merged


def _run_count(intervals, first, last):
    return sum(max(0, min(hi, last) - max(lo, first) + 1) for lo, hi in intervals)


def _wui_rows(data):
    rows = {}
    for row, first, last, value in data['wui_area_grid']:
        rows.setdefault(row, []).append((first, last, value))
    return rows


def _protected_wui(parts, selected, rows, eps):
    west, bottom, east, top = _box([p for cell in parts for p in cell])
    contributions = []
    for row, runs in rows.items():
        y = 30 * row + 15
        if not bottom - eps <= y <= top + eps:
            continue
        active = [(lo, hi, value) for lo, hi, value in runs
                  if 30 * hi + 15 >= west - eps and 30 * lo + 15 <= east + eps]
        if not active:
            continue
        whole, inside = _columns(parts, y, eps), _columns(selected, y, eps)
        for first, last, value in active:
            count = _run_count(whole, first, last) - _run_count(inside, first, last)
            contributions.append(value * count)
    return math.fsum(contributions)


def solution_objective(data, solution):
    metric = data['objective_metric']
    if metric not in ('AFB', 'AWB'):
        raise ValueError('unknown protected-area metric')
    rows = _wui_rows(data) if metric == 'AWB' else None
    errors = []
    tree = _network(data, errors)
    if errors:
        raise ValueError(errors[0])
    terms = []
    for j in range(data['num_fires']):
        credit = _number(solution['contain_fire'][j])
        if credit == 0:
            continue
        fire = _fire(data, j, tree)
        cells, selected, defining = _partition(data, fire)
        if not _required(data, fire[0], defining):
            continue
        if metric == 'AFB':
            value = math.fsum([_area(c) for c in cells] + [-_area(c) for c in selected]) / 10000
        else:
            value = _protected_wui(fire[1], selected, rows, fire[3])
        terms.append(credit * value)
    return math.fsum(terms)


def _treatment_subsets(order, costs, budget):
    # Iterative depth-first traversal prunes a branch as soon as it exceeds the budget.
    chosen, totals = [], [0.0]
    pos = 0
    yield set()
    while True:
        while pos < len(order):
            total = totals[-1] + costs[order[pos]]
            if _leq(total, budget):
                chosen.append(pos)
                totals.append(total)
                pos += 1
                yield {order[h] for h in chosen}
            else:
                pos += 1
        if not chosen:
            return
        pos = chosen.pop() + 1
        totals.pop()


def random_solutions(data, seed, count):
    if count <= 0:
        return []
    rng = random.Random(seed)
    n, m = data['num_breaks'], data['num_fires']
    costs, budget = data['treatment_costs'], data['treatment_budget']
    errors = []
    tree = _network(data, errors)
    if errors:
        raise ValueError(errors[0])
    needed = []
    for j in range(m):
        fire = _fire(data, j, tree)
        cells, selected, defining = _partition(data, fire)
        needed.append(_required(data, fire[0], defining))
    bundles = [s for s in needed if s and _leq(math.fsum(costs[i] for i in s), budget)]
    order = list(range(n))
    result, seen = [], set()

    def record(chosen, credited):
        key = frozenset(chosen), frozenset(credited)
        if key in seen or not _leq(math.fsum(costs[i] for i in chosen), budget):
            return
        seen.add(key)
        result.append({'treat_break': [int(i in chosen) for i in range(n)],
                       'contain_fire': [int(j in credited) for j in range(m)]})

    for attempt in range(12 + 3 * count):
        chosen = set()
        if bundles and rng.random() < 0.6:
            chosen.update(rng.choice(bundles))
        total = math.fsum(costs[i] for i in chosen)
        rng.shuffle(order)
        density = rng.random()
        for i in order:
            if i not in chosen and rng.random() < density and _leq(total + costs[i], budget):
                chosen.add(i)
                total += costs[i]
        eligible = [j for j, s in enumerate(needed) if s and s <= chosen]
        rate = rng.choice((0.25, 0.75, 1.0))
        record(chosen, {j for j in eligible if rng.random() < rate})
        if len(result) == count:
            return result
    rng.shuffle(order)
    for chosen in _treatment_subsets(order, costs, budget):
        eligible = [j for j, s in enumerate(needed) if s and s <= chosen]
        rng.shuffle(eligible)
        for mask in range(1 << len(eligible)):
            credited = {j for h, j in enumerate(eligible) if (mask >> h) & 1}
            record(chosen, credited)
            if len(result) == count:
                return result
    return result
