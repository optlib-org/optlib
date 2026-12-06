import math
import random
from collections import defaultdict


OBJECTIVE_SENSE = None

_ARITY = {
    'block_membership': 4,
    'block_active': 3,
    'block_size': 3,
    'cell_flow': 5,
    'source_supply': 4,
    'translation_selected': 5,
}
_BINARY = ('block_membership', 'block_active', 'translation_selected')
_STATES = ('white', 'square', 'shaded')
_STEPS = ((-1, 0), (0, -1), (0, 1), (1, 0))


def _sequence(value):
    return isinstance(value, (list, tuple))


def _integer(value, binary=False):
    if isinstance(value, int):
        result = int(value)
    elif isinstance(value, float) and math.isfinite(value):
        result = round(value)
        if abs(value - result) > 1e-6 + 1e-6 * max(abs(value), abs(result)):
            return None
    else:
        return None
    if result < 0 or (binary and result > 1):
        return None
    return result


def check_objects(data):
    if not isinstance(data, dict):
        return ['Board cells and arrows require a board data object.']
    errors = []
    rows = data.get('num_rows')
    cols = data.get('num_columns')
    grid = type(rows) is int and rows > 0 and type(cols) is int and cols > 0
    if not grid:
        errors.append('The rectangular grid requires positive integer row and column counts.')
    states = data.get('cell_states')
    if not _sequence(states):
        errors.append('Board cells require an ordered cell_states sequence.')
        states = ()
    for i, state in enumerate(states, 1):
        if not grid or i > rows * cols:
            errors.append(f'Board cell {i} has no row-major position in the declared grid.')
        if state not in _STATES:
            errors.append(f'Board cell {i} lacks a valid white, pre-drawn square, or shaded state.')
    if grid:
        for i in range(len(states) + 1, rows * cols + 1):
            errors.append(f'Board cell {i} is missing its row-major clue entry.')
    paths = data.get('arrow_paths')
    if not _sequence(paths):
        return errors + ['Pre-drawn arrows require an ordered arrow_paths sequence.']
    for a, path in enumerate(paths, 1):
        if not _sequence(path) or not path:
            errors.append(f'Arrow {a} lacks a nonempty ordered path.')
            continue
        seen = set()
        previous = None
        for h, i in enumerate(path, 1):
            if type(i) is not int or not grid or not 1 <= i <= rows * cols:
                errors.append(f'Arrow {a} has no valid board cell at path position {h}.')
                previous = None
                continue
            if i > len(states) or states[i - 1] not in ('square', 'white'):
                errors.append(f'Arrow {a} at position {h} requires cell {i} to be white.')
            if i in seen:
                errors.append(f'Arrow {a} revisits cell {i} at position {h}.')
            seen.add(i)
            point = divmod(i - 1, cols)
            if previous is not None and sum(abs(x - y) for x, y in zip(previous, point)) != 1:
                errors.append(f'Arrow {a} has a nonorthogonal step ending at position {h}.')
            previous = point
    return errors


def _reach(seeds, allowed, neighbors):
    found = set(seeds) & allowed
    order = list(found)
    for i in order:
        for j in neighbors[i]:
            if j in allowed and j not in found:
                found.add(j)
                order.append(j)
    return found


def _layout(data):
    states = data['cell_states']
    cols = data['num_columns']
    points = {i: divmod(i - 1, cols) for i in range(1, len(states) + 1)}
    ids = {point: i for i, point in points.items()}
    neighbors = {i: [ids[v] for dr, dc in _STEPS if (v := (r + dr, c + dc)) in ids]
                 for i, (r, c) in points.items()}
    paths = {a: tuple(path) for a, path in enumerate(data['arrow_paths'], 1)}
    white = {i for i in points if states[i - 1] != 'shaded'}
    clues = {i for i in white if states[i - 1] == 'square'}
    fixed = {a: set(path) | _reach(path, clues, neighbors) for a, path in paths.items()}
    regions = {}
    for a, path in paths.items():
        foreign = set().union(*(cells for b, cells in fixed.items() if b != a))
        regions[a] = _reach(path, white - foreign, neighbors)
    return points, ids, neighbors, paths, regions, clues


def _index_valid(field, key, paths, regions, neighbors, points, ids):
    a, k, *tail = key
    if a not in paths or not 1 <= k <= (len(paths[a]) + 1) // 2:
        return False
    if field == 'block_membership':
        return tail[0] in regions[a]
    if field == 'source_supply':
        return tail[0] in paths[a]
    if field == 'cell_flow':
        i, j = tail
        return i in regions[a] and j in regions[a] and j in neighbors[i]
    if field == 'translation_selected':
        p, q = tail
        if k < 2 or abs(p) + abs(q) <= 1:
            return False
        for i in paths[a]:
            r, c = points[i]
            if ids.get((r + p, c + q)) in regions[a]:
                return True
        return False
    return True


def _read_records(solution, paths, regions, neighbors, points, ids, errors):
    tables = {}
    for field, width in _ARITY.items():
        table = defaultdict(dict)
        tables[field] = table
        records = solution.get(field)
        if not _sequence(records):
            errors.append(f'{field} requires a sequence of sparse records.')
            continue
        seen = set()
        for h, record in enumerate(records, 1):
            if not _sequence(record) or len(record) != width:
                errors.append(f'{field} record {h} requires {width} entries.')
                continue
            key = tuple(record[:-1])
            if any(type(i) is not int for i in key) or not _index_valid(field, key, paths, regions, neighbors, points, ids):
                errors.append(f'{field} record {h} has an index outside its variable domain.')
                continue
            if key in seen:
                errors.append(f'{field} repeats the variable indexed by {key}.')
                continue
            seen.add(key)
            value = _integer(record[-1], field in _BINARY)
            if value is None:
                domain = 'binary' if field in _BINARY else 'a nonnegative integer'
                errors.append(f'{field} at {key} must be {domain}.')
            elif value:
                table[key[:2]][key[2:]] = value
    return tables


def check_solution(data, solution):
    errors = check_objects(data)
    if errors:
        return errors
    if not isinstance(solution, dict):
        return ['The solution must contain the named square and witness fields.']
    points, ids, near, paths, regions, clues = _layout(data)
    vector = solution.get('square_present')
    if not _sequence(vector):
        errors.append('square_present requires an ordered binary vector.')
        vector = ()
    if len(vector) != len(points):
        errors.append(f'square_present requires exactly {len(points)} cell decisions.')
    occupied = set()
    for i, value in enumerate(vector[:len(points)], 1):
        bit = _integer(value, True)
        if bit is None:
            errors.append(f'Cell {i} requires a binary square decision.')
        elif bit:
            occupied.add(i)
    for i in sorted(clues - occupied):
        errors.append(f'Pre-drawn square {i} must be occupied.')
    for i in sorted(occupied):
        if data['cell_states'][i - 1] == 'shaded':
            errors.append(f'Shaded cell {i} must be empty.')

    tables = _read_records(solution, paths, regions, near, points, ids, errors)
    owners = defaultdict(set)
    track = set().union(*paths.values())
    for a, path in paths.items():
        positions = {i: h for h, i in enumerate(path)}
        for i, j in zip(path, path[1:]):
            if i in occupied and j in occupied:
                errors.append(f'Arrow {a} has consecutive occupied cells {i} and {j}.')
        limit = (len(path) + 1) // 2
        previous_shape = set()
        previous_active = False
        previous_anchor = None
        active_count = 0
        for k in range(1, limit + 1):
            key = (a, k)
            label = f'Arrow {a} block {k}'
            active = bool(tables['block_active'][key])
            active_count += int(active)
            shape = {i for (i,) in tables['block_membership'][key]}
            for i in shape:
                owners[i].add(key)
            if k <= 2 and not active:
                errors.append(f'{label} must be active.')
            if k > 1 and active and not previous_active:
                errors.append(f'{label} requires an active immediate predecessor.')
            if not active and shape:
                errors.append(f'{label} is inactive and contains cells.')
            if tables['block_size'][key].get((), 0) != len(shape):
                errors.append(f'{label} reports a size different from its member count {len(shape)}.')
            if active and (not shape or _reach([min(shape)], shape, near) != shape):
                errors.append(f'{label} must be a nonempty orthogonally connected block.')
            hits = shape & track
            anchor = next(iter(hits)) if len(hits) == 1 else None
            if anchor not in positions:
                anchor = None
            if active and anchor is None:
                errors.append(f'{label} requires exactly one arrow square, on its assigned arrow.')
            if active and anchor is not None and previous_anchor is not None and positions[anchor] <= positions[previous_anchor]:
                errors.append(f'{label} must occur after its predecessor along the directed path.')

            shifts = tables['translation_selected'][key]
            if k > 1:
                if len(shifts) != int(active):
                    errors.append(f'{label} requires {int(active)} selected translations.')
                if active and len(shape) != len(previous_shape) + 1:
                    errors.append(f'{label} must add exactly one square to its predecessor.')
                for p, q in shifts:
                    if any(ids.get((points[i][0] + p, points[i][1] + q)) not in shape for i in previous_shape):
                        errors.append(f'{label} shift {(p, q)} fails to embed every predecessor square.')

            supply = tables['source_supply'][key]
            expected = {(anchor,): len(shape)} if active and anchor is not None else {}
            for index in sorted(supply.keys() | expected.keys()):
                if supply.get(index, 0) != expected.get(index, 0):
                    errors.append(f'{label} has incorrect source supply at cell {index[0]}.')
            balance = defaultdict(int, {i: value for (i,), value in supply.items()})
            for (i, j), amount in tables['cell_flow'][key].items():
                if i not in shape or j not in shape:
                    errors.append(f'{label} sends flow on edge {i} to {j} outside its members.')
                balance[i] -= amount
                balance[j] += amount
            for i in sorted(shape):
                if balance[i] != 1:
                    errors.append(f'{label} cell {i} retains {balance[i]} flow units and requires one.')
            previous_shape, previous_active, previous_anchor = shape, active, anchor
        if not 2 <= active_count <= limit:
            errors.append(f'Arrow {a} requires between two and {limit} active blocks and has {active_count}.')

    for i in points:
        if len(owners[i]) != int(i in occupied):
            errors.append(f'Cell {i} has {len(owners[i])} memberships for occupancy {int(i in occupied)}.')
        if i in occupied:
            for j in near[i]:
                if j > i and j in occupied and len(owners[i] | owners[j]) > 1:
                    errors.append(f'Orthogonally adjacent squares {i} and {j} belong to distinct blocks.')
    return errors


def solution_objective(data, solution):
    return 0.0


def _shuffled(values, rng):
    result = sorted(values)
    rng.shuffle(result)
    return result


def _encode(layout, occupied, rng):
    points, ids, near, paths, regions, clues = layout
    track = set().union(*paths.values())
    components = {}
    remaining = set(occupied)
    while remaining:
        shape = _reach([min(remaining)], remaining, near)
        hits = shape & track
        if len(hits) != 1:
            return None
        components[next(iter(hits))] = shape
        remaining -= shape
    sol = {name: [] for name in _ARITY}
    sol['square_present'] = [int(i in occupied) for i in points]
    for a, path in paths.items():
        previous = None
        anchors = [i for i in path if i in components]
        if len(anchors) < 2:
            return None
        for k, anchor in enumerate(anchors, 1):
            shape = components[anchor]
            if previous is not None:
                if len(shape) != len(previous) + 1:
                    return None
                r, c = points[min(previous)]
                shifts = [(points[i][0] - r, points[i][1] - c) for i in sorted(shape)]
                shifts = [(p, q) for p, q in shifts if abs(p) + abs(q) > 1 and all(
                    ids.get((points[i][0] + p, points[i][1] + q)) in shape for i in previous)]
                if not shifts:
                    return None
                p, q = rng.choice(shifts)
                sol['translation_selected'].append([a, k, p, q, 1])
            previous = shape
            sol['block_active'].append([a, k, 1])
            sol['block_size'].append([a, k, len(shape)])
            sol['source_supply'].append([a, k, anchor, len(shape)])
            sol['block_membership'].extend([a, k, i, 1] for i in sorted(shape))
            parent = {anchor: None}
            order = [anchor]
            for i in order:
                for j in _shuffled(near[i], rng):
                    if j in shape and j not in parent:
                        parent[j] = i
                        order.append(j)
            subtree = dict.fromkeys(order, 1)
            for j in reversed(order[1:]):
                i = parent[j]
                amount = subtree[j]
                subtree[i] += amount
                # A circulation preserves the one-unit balance at both endpoints.
                extra = rng.randint(0, len(points) - amount) if rng.randrange(2) else 0
                sol['cell_flow'].append([a, k, i, j, amount + extra])
                if extra:
                    sol['cell_flow'].append([a, k, j, i, extra])
    for field in _ARITY:
        sol[field].sort()
    return sol


def _placements(layout, rng, budget):
    points, ids, near, paths, regions, clues = layout
    arrow_order = _shuffled(paths, rng)
    arrow_order.sort(key=lambda a: (len(regions[a]), len(paths[a])))
    track = set().union(*paths.values())
    remaining_regions = [set() for _ in range(len(arrow_order) + 1)]
    for h in reversed(range(len(arrow_order))):
        remaining_regions[h] = remaining_regions[h + 1] | regions[arrow_order[h]]

    def spend():
        nonlocal budget
        budget -= 1
        return budget >= 0

    def fringe(shape):
        return {j for i in shape for j in near[i]} - shape

    def first_shapes(root, room, size):
        stack = [frozenset([root])]
        seen = set(stack)
        while stack and spend():
            shape = stack.pop()
            if len(shape) == size:
                yield shape
                continue
            for i in _shuffled(fringe(shape) & room, rng):
                child = shape | {i}
                if child not in seen:
                    seen.add(child)
                    stack.append(child)

    def successors(previous, root, room):
        # The current anchor is either a translated member or the added cell.
        old = {points[i] for i in previous}
        align = old | {(r + dr, c + dc) for r, c in old for dr, dc in _STEPS}
        r, c = points[root]
        seen = set()
        for x, y in _shuffled(align, rng):
            if not spend():
                return
            p, q = r - x, c - y
            if abs(p) + abs(q) <= 1:
                continue
            copy = frozenset(ids.get((u + p, v + q)) for u, v in old)
            if not copy <= room:
                continue
            extras = fringe(copy) & room
            if root not in copy:
                extras &= {root}
            for j in _shuffled(extras, rng):
                shape = copy | {j}
                if shape not in seen:
                    seen.add(shape)
                    yield shape

    def place_arrow(h, used, blocked):
        if not spend() or not (clues - used) <= (remaining_regions[h] - blocked):
            return
        if h == len(arrow_order):
            yield frozenset(used)
            return
        a = arrow_order[h]
        path = paths[a]
        region = regions[a]

        def extend(start, previous, count, used_now, blocked_now, size):
            if not spend():
                return
            if count >= 2 and not ((set(path[start:]) & clues) - used_now):
                yield from place_arrow(h + 1, used_now, blocked_now)
            stop = len(path) - 2 if count == 0 else len(path)
            for pos in _shuffled(range(start, stop), rng):
                if budget <= 0:
                    return
                root = path[pos]
                if root not in region or root in blocked_now or clues.intersection(path[start:pos]):
                    continue
                room = ((region - track) | {root}) - blocked_now
                if size > len(room):
                    continue
                options = first_shapes(root, room, size) if previous is None else successors(previous, root, room)
                for shape in options:
                    border = fringe(shape)
                    if border & clues:
                        continue
                    yield from extend(pos + 2, shape, count + 1, used_now | shape, blocked_now | shape | border, size + 1)
                    if budget <= 0:
                        return

        available = region - blocked
        for size in range(1, (len(available) - 1) // 2 + 1):
            if budget <= 0:
                return
            yield from extend(0, None, 0, used, blocked, size)

    yield from place_arrow(0, set(), set())


def random_solutions(data, seed, count):
    if count <= 0 or check_objects(data):
        return []
    rng = random.Random(seed)
    layout = _layout(data)
    points, ids, near, paths, regions, clues = layout
    results = []
    placements = []
    tried = set()
    signatures = set()

    def add(occupied):
        candidate = _encode(layout, occupied, rng)
        if candidate is None or check_solution(data, candidate):
            return False
        signature = (occupied, tuple(map(tuple, candidate['cell_flow'])), tuple(map(tuple, candidate['translation_selected'])))
        if signature in signatures:
            return False
        signatures.add(signature)
        results.append(candidate)
        return True

    def try_placement(cells):
        occupied = frozenset(cells)
        if occupied not in tried:
            tried.add(occupied)
            if add(occupied):
                placements.append(occupied)

    try_placement(clues)
    # Only the occupancy can serve as a starting guess. Rebuild every witness.
    hint = data.get('feasibility_witness')
    if len(results) < count and isinstance(hint, dict):
        bits = [_integer(hint.get(f'x_{i}'), True) for i in points]
        if None not in bits:
            try_placement(i for i, bit in zip(points, bits) if bit)
    if len(results) < count:
        for occupied in _placements(layout, rng, 10000 + min(count, 20) * 500):
            try_placement(occupied)
            if len(results) == count:
                break
    if paths and placements:
        for _ in range(20 * count):
            if len(results) == count:
                break
            add(rng.choice(placements))
    return results
