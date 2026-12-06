import random
from pyscipopt import Model, quicksum


parameter_schema = [
    {'name': 'num_rows', 'type': 'integer', 'default': 5, 'minimum': 3, 'maximum': 40, 'role': 'size', 'description': 'Board height in cells.'},
    {'name': 'num_columns', 'type': 'integer', 'default': 15, 'minimum': 3, 'maximum': 40, 'role': 'size', 'description': 'Board width in cells.'},
    {'name': 'clue_removal', 'type': 'number', 'default': 0.6, 'minimum': 0.1, 'maximum': 0.9, 'role': 'difficulty', 'description': 'Probability of erasing each planted square clue on larger boards or proposing each cell for the first uniqueness-carving pass on boards up to 14 by 14.'}
]
DATA_FIELDS = {
    'num_rows': 'Board height in cells, counted from top to bottom.',
    'num_columns': 'Board width in cells, counted from left to right.',
    'cell_states': 'Entry i-1 gives the clue for one-based row-major cell i. Shaded cells have value shaded, white cells with a pre-drawn square have value square, and other white cells have value white.',
    'arrow_paths': 'Entry a-1 lists the one-based row-major cell IDs of arrow a in orthogonal steps from tail to tip.'
}
SOLUTION_FIELDS = {
    'square_present': 'Entry i-1 is 1 for an occupied cell i and 0 for an empty cell, in row-major order.',
    'block_membership': 'Nonzero [a,k,i,1] records place cell i in block k of arrow a. Arrow IDs, block positions and cell IDs start at one.',
    'block_active': 'Nonzero [a,k,1] records identify existing block positions k on arrow a.',
    'block_size': 'Nonzero [a,k,n] records give the number of cells in block k of arrow a.',
    'cell_flow': 'Nonzero [a,k,i,j,v] records give the integer flow units sent from cell i to adjacent cell j in block k of arrow a.',
    'source_supply': 'Nonzero [a,k,i,v] records give the integer flow units generated at cell i on arrow a for block k.',
    'translation_selected': 'Nonzero [a,k,p,q,1] records embed block k-1 in block k of arrow a by shifting p rows down and q columns right, with signed offsets.'
}
_FIELDS = {'y': 'block_membership', 'b': 'block_active', 'N': 'block_size', 'f': 'cell_flow', 'F': 'source_supply', 't': 'translation_selected'}
_DIR = ((-1, 0), (0, -1), (0, 1), (1, 0))


def _near(cell):
    r, c = cell
    return [(r + dr, c + dc) for dr, dc in _DIR]


def _halo(cells):
    return set(cells).union(v for u in cells for v in _near(u))


def _reach(seeds, allowed):
    found = set(seeds).intersection(allowed)
    queue = list(found)
    for u in queue:
        for v in _near(u):
            if v in allowed and v not in found:
                found.add(v)
                queue.append(v)
    return found


def _regions(paths, free, marked):
    anchored = [set(path) | _reach(path, marked) for path in paths]
    regions = []
    for a, path in enumerate(paths):
        foreign = set().union(*(s for j, s in enumerate(anchored) if j != a))
        regions.append(_reach(path, free - foreign))
    return regions


def _ordered(items, rng):
    items = sorted(items)
    if rng is not None:
        rng.shuffle(items)
    return items


def _transforms(shape, anchor, room, grow, rng=None):
    # Alignment happens after editing, so template coordinates can cross a board edge.
    edits = _halo(shape) - shape if grow else shape
    seen = set()
    for u in _ordered(edits, rng):
        template = shape | {u} if grow else shape - {u}
        if not template:
            continue
        if not grow and len(_reach([min(template)], template)) != len(template):
            continue
        for r, c in _ordered(template, rng):
            p, q = anchor[0] - r, anchor[1] - c
            if abs(p) + abs(q) <= 1:
                continue
            placed = frozenset((i + p, j + q) for i, j in template)
            if placed <= room and placed not in seen:
                seen.add(placed)
                yield placed, (p, q)


def _root_shapes(base, required, room, size):
    # Excluding earlier frontier choices enumerates each connected extension once.
    def walk(shape, frontier, excluded):
        if len(shape | required) > size or len(room) - len(excluded) < size:
            return
        if len(shape) == size:
            yield frozenset(shape)
            return
        frontier = set(frontier)
        excluded = set(excluded)
        while frontier:
            u = min(frontier)
            frontier.remove(u)
            fresh = (set(_near(u)) & room) - shape - excluded
            yield from walk(shape | {u}, frontier | fresh, excluded)
            if u in required:
                return
            excluded.add(u)
    yield from walk(base, (_halo(base) & room) - base, set())


def _plant(path, available, rng, unique):
    off = available.difference(path)

    def extend(seq, h, room):
        if len(seq) >= 2 and rng.random() < 0.55:
            return seq
        for j in _ordered(range(h + 2, len(path)), rng):
            anchor = path[j]
            if anchor not in room:
                continue
            allowed = (room & off) | {anchor}
            for shape, shift in _transforms(seq[-1][0], anchor, allowed, True, rng):
                result = extend(seq + [(shape, shift)], j, room - _halo(shape))
                if result is not None:
                    return result
        return None

    starts = sorted(range(len(path) - 2), key=lambda h: rng.random() ** (h + 1), reverse=True)
    for h in starts:
        anchor = path[h]
        if anchor not in available:
            continue
        if unique:
            sizes = _ordered([1, 2] if h < 2 else [1], rng)
        else:
            sizes = range(rng.randint(2, 3), 0, -1)
        for size in sizes:
            if size == 1:
                first = [{anchor}]
            elif size == 2:
                first = [{anchor, v} for v in _ordered(set(_near(anchor)) & off, rng)]
            else:
                first = list(_root_shapes({anchor}, {anchor}, off | {anchor}, size))
                rng.shuffle(first)
            for shape in first:
                result = extend([(frozenset(shape), (0, 0))], h, available - _halo(shape))
                if result is not None:
                    return result
    return None


def _walk(start, free, rng, stop_probability):
    path = [start]
    visited = {start}
    heading = None
    while True:
        u = path[-1]
        options = [v for v in _near(u) if v in free and v not in visited]
        if not options:
            return path
        weights = [3 if (v[0] - u[0], v[1] - u[1]) == heading else 1 for v in options]
        v = rng.choices(options, weights=weights, k=1)[0]
        heading = (v[0] - u[0], v[1] - u[1])
        path.append(v)
        visited.add(v)
        if rng.random() < stop_probability:
            return path


def _populate(cells, rng, unique):
    target, budget, minimum, stop = (0.55, 12, 3, 0.22) if unique else (0.80, 24, 6, 0.10)
    board = []
    fill = failures = 0
    while fill < target * len(cells) and failures < budget:
        squares = set().union(*(shape for _, seq in board for shape, _ in seq))
        free = cells.difference(squares, *(path for path, _ in board))
        starts = sorted(u for u in free if any(v in free for v in _near(u)))
        if starts:
            path = _walk(rng.choice(starts), free, rng, stop)
            if len(path) >= minimum:
                seq = _plant(path, free - _halo(squares), rng, unique)
                if seq is not None:
                    board.append((path, seq))
                    fill += len(path) + sum(len(shape) for shape, _ in seq)
                    continue
        failures += 1
        if board:
            path, seq = board.pop()
            fill -= len(path) + sum(len(shape) for shape, _ in seq)
    return board


def _chains(anchors, path, room, must, local):
    roots = set(anchors)
    bases = [_reach([u], must | roots) for u in anchors]
    if any(len(s & roots) != 1 for s in bases):
        return
    domains = []
    for j, u in enumerate(anchors):
        other = set().union(*(s for k, s in enumerate(bases) if k != j))
        domain = _reach([u], ((room - path) | {u}) - _halo(other))
        if not bases[j] <= domain:
            return
        domains.append(domain)
    if not local <= set().union(*domains):
        return
    required = [s | (local - set().union(*(d for k, d in enumerate(domains) if k != j))) for j, s in enumerate(bases)]
    count = len(anchors)
    extra = count * (count - 1) // 2
    lower = max(1, max(len(s) - j for j, s in enumerate(required)), (len(local) - extra + count - 1) // count)
    upper = min(min(len(d) - j for j, d in enumerate(domains)), (len(room) - extra) // count)

    def complete(parts, used, blocked):
        if len(parts) == count:
            if local <= used:
                yield frozenset(used)
            return
        candidates = [(j, k) for k in parts for j in (k - 1, k + 1) if 0 <= j < count and j not in parts]
        j, k = min(candidates, key=lambda pair: len(domains[pair[0]] - blocked))
        for s, _ in _transforms(parts[k], anchors[j], domains[j] - blocked, j > k):
            halo = _halo(s)
            if required[j] <= s and not ((halo - s) & must):
                parts[j] = s
                yield from complete(parts, used | s, blocked | halo)
                del parts[j]

    for first_size in range(lower, upper + 1):
        pivot = min(range(count), key=lambda j: (min(first_size + j - len(bases[j]), len(domains[j]) - first_size - j), len(domains[j]), j))
        for s in _root_shapes(bases[pivot], required[pivot], domains[pivot], first_size + pivot):
            halo = _halo(s)
            if not ((halo - s) & must):
                yield from complete({pivot: s}, s, halo)


def _plans(path, room, must, local, plant):
    path_set = set(path)

    def visit(h, anchors, blocked):
        if len(anchors) + (len(path) - h + 1) // 2 < 2:
            return
        if h == len(path):
            yield from _chains(anchors, path_set, room, must, local)
            return
        u = path[h]
        for take in ((True, False) if u in plant else (False, True)):
            if take and u in room and u not in blocked:
                yield from visit(h + 1, anchors + [u], blocked | _halo({u}))
            if not take and u not in must:
                yield from visit(h + 1, anchors, blocked)
    yield from visit(0, [], set())


def _possible(paths, free, must, plant):
    base = _regions(paths, free, must)

    def search(left, need, blocked):
        if not left:
            return not need
        rooms = {a: _reach(paths[a], base[a] - blocked) for a in left}
        if not need <= set().union(*rooms.values()):
            return False
        a = min(left, key=lambda j: (len(rooms[j]), len(paths[j]), j))
        rest = [j for j in left if j != a]
        local = need - set().union(*(rooms[j] for j in rest))
        seen = set()
        for used in _plans(paths[a], rooms[a], need, local, plant):
            if used not in seen:
                if search(rest, need - used, blocked | _halo(used)):
                    return True
                seen.add(used)
        return False
    return search(list(range(len(paths))), must, set())


def _clues(cells, paths, plant, unique, removal, rng):
    track = set().union(*paths)
    proposed, deferred = [], []
    for u in sorted(cells):
        if rng.random() < removal:
            proposed.append(u)
        else:
            deferred.append(u)
    rng.shuffle(proposed)
    rng.shuffle(deferred)
    order = proposed + deferred
    if not unique:
        marked = plant.intersection(deferred)
        free = plant | track
        shade = 0.14 + 0.44 * max(0.0, 1.0 - 75.0 / len(cells))
        for u in order:
            if u not in free and rng.random() >= shade:
                free.add(u)
        return free, marked

    free, marked = plant | track, set(plant)
    for u in order:
        # Any alternative admitted by erasing this clue must flip its cell.
        if u in marked:
            trial = marked - {u}
            if not _possible(paths, free - {u}, trial, plant):
                marked = trial
        elif u not in free:
            trial = free | {u}
            if not _possible(paths, trial, marked | {u}, plant):
                free = trial
    return free, marked


def _id(u, columns):
    return 1 + u[0] * columns + u[1]


def _layout(data):
    r, c = data['num_rows'], data['num_columns']
    cells = [(i, j) for i in range(r) for j in range(c)]
    board = set(cells)
    free = {u for u, state in zip(cells, data['cell_states']) if state != 'shaded'}
    marked = {u for u, state in zip(cells, data['cell_states']) if state == 'square'}
    paths = [[cells[i - 1] for i in path] for path in data['arrow_paths']]
    neighbors = [[]] + [[_id(v, c) for v in _near(u) if v in board] for u in cells]
    arrows = []
    for path, region in zip(paths, _regions(paths, free, marked)):
        ids = sorted(_id(u, c) for u in region)
        inside = set(ids)
        near = {i: [j for j in neighbors[i] if j in inside] for i in ids}
        shifts = {(x - h, y - w) for h, w in path for x, y in region if abs(x - h) + abs(y - w) > 1}
        arrows.append(([_id(u, c) for u in path], ids, near, sorted(shifts)))
    return neighbors, arrows


def _variables(data, arrows):
    area = data['num_rows'] * data['num_columns']
    for i, state in enumerate(data['cell_states'], 1):
        yield 'x', (i,), 'B', int(state == 'square'), int(state != 'shaded')
    for a, (path, cells, near, shifts) in enumerate(arrows, 1):
        for k in range(1, (len(path) + 1) // 2 + 1):
            yield 'b', (a, k), 'B', int(k <= 2), 1
            yield 'N', (a, k), 'I', 0, len(cells)
            for i in cells:
                yield 'y', (a, k, i), 'B', 0, 1
                for j in near[i]:
                    yield 'f', (a, k, i, j), 'I', 0, area
            for i in path:
                yield 'F', (a, k, i), 'I', 0, area
            if k >= 2:
                for p, q in shifts:
                    yield 't', (a, k, p, q), 'B', 0, 1


def _name(family, *ix):
    return '_'.join([family] + [str(i) for i in ix])


def _varname(data, family, ix):
    if family == 't':
        a, k, p, q = ix
        return _name(family, a, k, p + data['num_rows'] - 1, q + data['num_columns'] - 1)
    return _name(family, *ix)


def solution_from_model(data, values) -> dict:
    solution = {field: [] for field in SOLUTION_FIELDS}
    solution['square_present'] = [0] * len(data['cell_states'])
    for name, value in values.items():
        value = int(round(value))
        if not value:
            continue
        family, *tokens = name.split('_')
        ix = [int(token) for token in tokens]
        if family == 'x':
            solution['square_present'][ix[0] - 1] = value
        else:
            if family == 't':
                ix[2] -= data['num_rows'] - 1
                ix[3] -= data['num_columns'] - 1
            solution[_FIELDS[family]].append(ix + [value])
    for field in _FIELDS.values():
        solution[field].sort()
    return solution


def model_from_solution(data, solution) -> dict:
    _, arrows = _layout(data)
    values = {_varname(data, f, ix): 0 for f, ix, _, _, _ in _variables(data, arrows)}
    for i, value in enumerate(solution['square_present'], 1):
        values[_name('x', i)] = int(value)
    for f, field in _FIELDS.items():
        for record in solution[field]:
            values[_varname(data, f, record[:-1])] = int(record[-1])
    return values


def _witness(data, board, occupancy):
    c = data['num_columns']
    sol = {field: [] for field in SOLUTION_FIELDS}
    sol['square_present'] = occupancy
    for a, (path, seq) in enumerate(board, 1):
        for k, (shape, shift) in enumerate(seq, 1):
            anchor = next(u for u in path if u in shape)
            sol['block_active'].append([a, k, 1])
            sol['block_size'].append([a, k, len(shape)])
            sol['source_supply'].append([a, k, _id(anchor, c), len(shape)])
            if k > 1:
                sol['translation_selected'].append([a, k, *shift, 1])
            parent = {anchor: None}
            order = [anchor]
            for u in order:
                sol['block_membership'].append([a, k, _id(u, c), 1])
                for v in _near(u):
                    if v in shape and v not in parent:
                        parent[v] = u
                        order.append(v)
            size = {u: 1 for u in order}
            for v in reversed(order[1:]):
                u = parent[v]
                sol['cell_flow'].append([a, k, _id(u, c), _id(v, c), size[v]])
                size[u] += size[v]
    return model_from_solution(data, sol)


def generate_data(seed: int, profile: dict) -> dict:
    r, c = int(profile['num_rows']), int(profile['num_columns'])
    removal = float(profile['clue_removal'])
    rng = random.Random(seed)
    cells = [(i, j) for i in range(r) for j in range(c)]
    rectangle = set(cells)
    unique = max(r, c) <= 14
    board = _populate(rectangle, rng, unique)
    paths = [path for path, _ in board]
    plant = set().union(*(shape for _, seq in board for shape, _ in seq))
    free, marked = _clues(rectangle, paths, plant, unique, removal, rng)
    data = {
        'num_rows': r,
        'num_columns': c,
        'cell_states': ['square' if u in marked else 'white' if u in free else 'shaded' for u in cells],
        'arrow_paths': [[_id(u, c) for u in path] for path in paths]
    }
    data['feasibility_witness'] = _witness(data, board, [int(u in plant) for u in cells])
    return data


def _sum(terms):
    return quicksum(terms) if terms else 0


def build_model(data: dict) -> Model:
    r, c = data['num_rows'], data['num_columns']
    area = r * c
    neighbors, arrows = _layout(data)
    model = Model('Evolomino')
    v = {}
    for family, ix, kind, lb, ub in _variables(data, arrows):
        v[(family, *ix)] = model.addVar(name=_varname(data, family, ix), vtype=kind, lb=lb, ub=ub)

    def row(family, ix, expr):
        model.addCons(expr, name=_name(family, *ix))

    members = [[] for _ in range(area + 1)]
    for a, (path, cells, near, shifts) in enumerate(arrows, 1):
        for h, (i, j) in enumerate(zip(path, path[1:]), 1):
            row('spacing', (a, h), v['x', i] + v['x', j] <= 1)
        for k in range(1, (len(path) + 1) // 2 + 1):
            ak = (a, k)
            b, n = v['b', a, k], v['N', a, k]
            row('count', ak, n == _sum([v['y', a, k, i] for i in cells]))
            row('activation', ak, n <= len(cells) * b)
            row('anchor', ak, b == _sum([v['y', a, k, i] for i in path if i in near]))
            row('supply', ak, n == _sum([v['F', a, k, i] for i in path]))
            for i in path:
                row('source', (*ak, i), v['F', a, k, i] <= area * v.get(('y', a, k, i), 0))
            for i in cells:
                y = v['y', a, k, i]
                members[i].append(y)
                for j in neighbors[i]:
                    row('separation', (*ak, i, j), y + v['x', j] <= 1 + v.get(('y', a, k, j), 0))
                for j in near[i]:
                    for e in (i, j):
                        row('capacity', (*ak, i, j, e), v['f', a, k, i, j] <= area * v['y', a, k, e])
                incoming = [v['f', a, k, j, i] for j in near[i]]
                outgoing = [v['f', a, k, i, j] for j in near[i]]
                row('balance', (*ak, i), v.get(('F', a, k, i), 0) + _sum(incoming) - _sum(outgoing) == y)
            if k == 1:
                continue
            row('prefix', ak, b <= v['b', a, k - 1])
            for h in range(1, len(path)):
                terms = [v['y', a, k, j] for j in path[:h] if j in near]
                if path[h] in near:
                    terms.append(v['y', a, k - 1, path[h]])
                if terms:
                    row('order', (*ak, h + 1), quicksum(terms) <= 1)
            for side, sign in enumerate((-1, 1)):
                row('growth', (*ak, side), sign * (n - v['N', a, k - 1] - 1) <= (area + 1) * (1 - b))
            row('choice', ak, b == _sum([v['t', a, k, p, q] for p, q in shifts]))
            for p, q in shifts:
                t = v['t', a, k, p, q]
                for i in cells:
                    h, w = divmod(i - 1, c)
                    dst = 0
                    if 0 <= h + p < r and 0 <= w + q < c:
                        dst = v.get(('y', a, k, i + p * c + q), 0)
                    row('embedding', (*ak, p + r - 1, q + c - 1, i), v['y', a, k - 1, i] + t <= 1 + dst)
    for i in range(1, area + 1):
        row('partition', (i,), v['x', i] == _sum(members[i]))
    model.setObjective(0, 'minimize')
    return model
