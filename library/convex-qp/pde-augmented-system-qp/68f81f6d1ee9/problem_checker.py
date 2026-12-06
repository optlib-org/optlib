import math
import random
import numpy as np

OBJECTIVE_SENSE = 'minimize'
AXES = ('X', 'Y', 'Z')


def _sequence(value):
    return isinstance(value, (list, tuple)) or (isinstance(value, np.ndarray) and value.ndim > 0)


def _integer(value):
    return isinstance(value, (int, np.integer)) and not isinstance(value, (bool, np.bool_))


def _number(value):
    if isinstance(value, (bool, np.bool_)) or not isinstance(value, (int, float, np.integer, np.floating)):
        return math.nan
    try:
        return float(value)
    except OverflowError:
        return math.nan


def _shape(data):
    sizes = tuple(data.get(key) for key in ('nx', 'ny', 'nz'))
    if not all(_integer(n) and n >= 1 for n in sizes):
        raise ValueError('The grid needs three positive integer dimensions.')
    return tuple(map(int, sizes))


def _point(raw, sizes):
    if sizes is None or not _sequence(raw) or len(raw) != 3:
        return None
    if not all(_integer(v) and 1 <= v <= n for v, n in zip(raw, sizes)):
        return None
    return tuple(map(int, raw))


def _geometry(label, sizes):
    if not _sequence(label) or len(label) != 4 or not isinstance(label[0], str) or label[0] not in AXES:
        raise ValueError('Expected an axis label and three integer coordinates.')
    if not all(_integer(v) for v in label[1:]):
        raise ValueError('The column coordinates must be integers.')
    if sizes is None:
        raise ValueError('The grid dimensions are needed to locate the incident nodes.')
    axis = AXES.index(label[0])
    point = tuple(map(int, label[1:]))
    outside = [a for a in range(3) if not 1 <= point[a] <= sizes[a]]
    if outside:
        if len(outside) != 1:
            raise ValueError('A boundary column must identify exactly one exterior face.')
        normal = outside[0]
        if normal == axis or point[normal] not in (0, sizes[normal] + 1):
            raise ValueError('A boundary label must be tangential and exactly one index outside its face.')
        face_node = list(point)
        face_node[normal] = 1 if point[normal] == 0 else sizes[normal]
        return tuple(face_node), None
    if point[axis] >= sizes[axis]:
        raise ValueError('The node one index higher along the column axis must lie in the grid.')
    if sum(v == n for v, n in zip(point, sizes)) > 1:
        raise ValueError('The SIF has no two-node column starting on two intersecting high faces.')
    end = list(point)
    end[axis] += 1
    return point, tuple(end)


def check_objects(data):
    issues = []
    try:
        sizes = _shape(data)
    except ValueError as exc:
        sizes = None
        issues.append(str(exc))
    nodes = data.get('nodes')
    if not _sequence(nodes):
        issues.append('The grid node records are missing or malformed.')
        nodes = []
    points = [_point(node, sizes) for node in nodes]
    for r, point in enumerate(points):
        if point is None:
            issues.append(f'Grid node {r} must have three integer coordinates within the grid dimensions.')
    columns = data.get('columns')
    if not _sequence(columns):
        return issues + ['The column records are missing or malformed.']
    incidence = [[] for _ in columns]
    rows = data.get('a')
    if _sequence(rows):
        for r, row in enumerate(rows):
            if not _sequence(row):
                issues.append(f'Matrix row {r} has no readable incidence entries.')
                continue
            for entry in row:
                if not _sequence(entry) or len(entry) != 2 or not _integer(entry[0]) or not 0 <= entry[0] < len(columns):
                    issues.append(f'Matrix row {r} contains an entry without a valid column and coefficient.')
                    continue
                c, sign = entry
                incidence[c].append((points[r] if r < len(points) else None, _number(sign)))
    for c, label in enumerate(columns):
        name = f'Column {c} {label!r}'
        try:
            start, end = _geometry(label, sizes)
        except ValueError as exc:
            issues.append(f'{name}. {exc}')
            continue
        entries = incidence[c]
        if end is None:
            if entries != [(start, 1.0)]:
                issues.append(f'{name} must have exactly one entry, +1 at face node {start}.')
        elif len(entries) != 2 or (start, 1.0) not in entries or (end, -1.0) not in entries:
            issues.append(f'{name} must have exactly +1 at {start} and -1 at its axial neighbor {end}.')
    return issues


def _row(point, sizes):
    i, j, k = point
    return i - 1 + sizes[0] * (j - 1 + sizes[1] * (k - 1))


def _layout(data):
    sizes = _shape(data)
    nx, ny, nz = sizes
    u, v, w = nx - 1, ny - 1, nz - 1
    edge_count = 3 * u * v * w + 2 * (u * v + u * w + v * w)
    face_count = 4 * (nx * ny + nx * nz + ny * nz)
    columns = data.get('columns')
    if not _sequence(columns) or len(columns) != edge_count + face_count:
        raise ValueError(f'The grid requires {edge_count + face_count} column labels.')
    seen = set()
    layout = []
    for c, label in enumerate(columns):
        try:
            start, end = _geometry(label, sizes)
        except ValueError as exc:
            raise ValueError(f'Column {c}. {exc}') from exc
        key = tuple(label)
        if key in seen:
            raise ValueError(f'Column {c} repeats the label {key}.')
        seen.add(key)
        high_face = end is not None and any(p == n for p, n in zip(start, sizes))
        layout.append((_row(start, sizes), None if end is None else _row(end, sizes), high_face))
    return sizes, layout


def _bounds(data, layout):
    raw = data.get('lower_bounds')
    if not _sequence(raw) or len(raw) != len(layout):
        raise ValueError('Expected one lower bound or null per column.')
    bounds = []
    for c, (_, _, high_face) in enumerate(layout):
        bound = None if raw[c] is None else _number(raw[c])
        if bound is not None and not math.isfinite(bound):
            raise ValueError(f'Column {c} needs a finite lower bound or null.')
        if high_face:
            bound = 1.0 if bound is None else max(1.0, bound)
        bounds.append(bound)
    return bounds


def _values(solution, count):
    raw = solution.get('x') if isinstance(solution, dict) else None
    if not _sequence(raw) or len(raw) != count:
        raise ValueError(f'Expected x to contain exactly {count} column values.')
    return [_number(v) for v in raw]


def _close(a, b):
    return math.isfinite(a) and abs(a - b) <= 1e-6 + 1e-6 * max(abs(a), abs(b))


def _balance(terms):
    try:
        return math.fsum(terms)
    except OverflowError:
        # Large opposite-signed terms can cancel after an intermediate overflow.
        ratios = [v.as_integer_ratio() for v in terms]
        denominator = max(d for _, d in ratios)
        numerator = sum(n * (denominator // d) for n, d in ratios)
        try:
            return numerator / denominator
        except OverflowError:
            return math.inf if numerator > 0 else -math.inf


def check_solution(data, solution):
    try:
        sizes, layout = _layout(data)
        bounds = _bounds(data, layout)
        x = _values(solution, len(layout))
    except ValueError as exc:
        return [str(exc)]
    issues = []
    terms = [[] for _ in range(math.prod(sizes))]
    undefined = set()
    for c, (start, end, _) in enumerate(layout):
        value = x[c]
        if not math.isfinite(value):
            issues.append(f'x[{c}] must be a finite real value.')
            undefined.add(start)
            if end is not None:
                undefined.add(end)
            continue
        bound = bounds[c]
        if bound is not None and value < bound and not _close(value, bound):
            issues.append(f'x[{c}] is {value!r}, below its lower bound of {bound!r}.')
        terms[start].append(value)
        if end is not None:
            terms[end].append(-value)
    nx, ny, _ = sizes
    for r, row in enumerate(terms):
        if r in undefined:
            continue
        total = _balance(row)
        if not _close(total, 1.0):
            node = (1 + r % nx, 1 + (r // nx) % ny, 1 + r // (nx * ny))
            issues.append(f'Grid node {node} has signed balance {total!r} and requires 1.')
    return issues


def solution_objective(data, solution):
    _, layout = _layout(data)
    x = _values(solution, len(layout))
    if not all(math.isfinite(value) for value in x):
        raise ValueError('The objective requires a finite real vector x.')
    try:
        return math.fsum((0.5 * x[c]) * x[c] for c, (_, end, _) in enumerate(layout) if end is not None)
    except OverflowError:
        return math.inf


def random_solutions(data, seed, count):
    if count <= 0:
        return []
    sizes, layout = _layout(data)
    bounds = _bounds(data, layout)
    node_count = math.prod(sizes)
    outgoing = [[] for _ in range(node_count)]
    boundary = [[] for _ in range(node_count)]
    for c, (start, end, _) in enumerate(layout):
        if end is None:
            boundary[start].append(c)
        else:
            outgoing[start].append(c)
    rng = random.Random(seed)
    result = []
    for _ in range(count):
        x = []
        balance = [0.0] * node_count
        for c, (start, end, _) in enumerate(layout):
            if end is None:
                value = rng.uniform(-1.0, 1.0)
            else:
                floor = bounds[c] if bounds[c] is not None else 0.0
                value = floor + 0.25 * rng.random()
                balance[end] -= value
            balance[start] += value
            x.append(value)
        # Every interior arc goes to a later row. Initially the three outgoing
        # values at an interior node sum to at most 0.75. Earlier repairs only
        # increase its incoming flow, so its remaining deficit is positive.
        for r in range(node_count):
            if not boundary[r]:
                c = rng.choice(outgoing[r])
                deficit = 1.0 - balance[r]
                x[c] += deficit
                balance[layout[c][1]] -= deficit
        # A free one-node column can absorb either sign of boundary residual.
        for r, choices in enumerate(boundary):
            if choices:
                x[rng.choice(choices)] += 1.0 - balance[r]
        result.append({'x': x})
    return result
