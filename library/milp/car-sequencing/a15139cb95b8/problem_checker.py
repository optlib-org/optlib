import random
import numpy as np


OBJECTIVE_SENSE = None


def _array_like(value):
    return isinstance(value, (list, tuple, np.ndarray)) and (not isinstance(value, np.ndarray) or value.ndim > 0)


def check_objects(data):
    classes = data.get('num_classes')
    options = data.get('num_options')
    rows = data.get('class_option_requirements')
    available = len(rows) if _array_like(rows) else 0
    if not isinstance(classes, (int, np.integer)) or classes < 0:
        return ['Cannot identify the declared car classes from num_classes.']
    errors = []
    for c in range(max(classes, available)):
        if c >= classes:
            errors.append(f'Car class row {c} has no corresponding declared class.')
            continue
        if c >= available:
            errors.append(f'Car class {c} is missing its option requirements.')
            continue
        row = rows[c]
        if not isinstance(options, (int, np.integer)) or options < 0 or not _array_like(row) or len(row) != options:
            errors.append(f'Car class {c} must specify one yes-or-no requirement for each declared option.')
            continue
        bad = [o for o, v in enumerate(row) if not isinstance(v, (bool, int, float, np.bool_, np.integer, np.floating)) or v not in (0, 1)]
        if bad:
            errors.append(f'Car class {c} lacks a binary installation requirement for options {bad}.')
    return errors


def _tolerance(target):
    return 1e-6 + 1e-6 * abs(target)


def check_solution(data, solution):
    n = data['num_cars']
    k = data['num_classes']
    m = data['num_options']
    if not isinstance(solution, dict) or 'class_at_position' not in solution:
        return ['The solution is missing class_at_position.']
    try:
        x = np.asarray(solution['class_at_position'])
    except (TypeError, ValueError, OverflowError):
        return ['class_at_position must be a rectangular numeric matrix.']
    if k == 0 and x.shape == (0,):
        x = x.reshape(0, n)
    if x.shape != (k, n):
        return [f'class_at_position has shape {x.shape}, expected ({k}, {n}).']
    if x.dtype.kind not in 'biuf':
        return ['class_at_position must contain numeric binary assignments.']
    x = x.astype(float, copy=False)
    if not np.isfinite(x).all():
        return [f'Assignment for class {c} at position {t} is nonfinite.' for c, t in np.argwhere(~np.isfinite(x))]
    errors = []
    binary = (np.abs(x) <= _tolerance(0)) | (np.abs(x - 1) <= _tolerance(1))
    for c, t in np.argwhere(~binary):
        errors.append(f'Assignment for class {c} at position {t} must be binary, found {x[c, t]:.12g}.')
    for t, total in enumerate(x.sum(axis=0)):
        if abs(total - 1) > _tolerance(1):
            errors.append(f'Position {t} contains {total:.12g} cars, expected one.')
    for c, total in enumerate(x.sum(axis=1)):
        demand = data['class_demands'][c]
        if abs(total - demand) > _tolerance(demand):
            errors.append(f'Class {c} has {total:.12g} cars, expected {demand}.')
    object_errors = check_objects(data)
    if object_errors:
        return errors + object_errors
    requirements = np.asarray(data['class_option_requirements'], dtype=float).reshape(k, m)
    for o in range(m):
        q = int(data['option_window_sizes'][o])
        p = int(data['option_capacities'][o])
        if q > n:
            continue
        loads = x[requirements[:, o] == 1].sum(axis=0)
        prefix = np.empty(n + 1, dtype=float)
        prefix[0] = 0.0
        np.cumsum(loads, out=prefix[1:])
        totals = prefix[q:] - prefix[:n - q + 1]
        for start in np.flatnonzero(totals > p + _tolerance(p)):
            errors.append(f'Option {o} has {totals[start]:.12g} cars in positions {start} through {start + q - 1}, exceeding {p}.')
    return errors


def solution_objective(data, solution):
    return 0.0


def _orders(left, right, inventory, masks, stations, rng, budget):
    # Fill the interval between two fixed pieces, using exactly its inventory.
    remaining = list(inventory)
    size = sum(remaining)
    if size == 0:
        yield list(left) + list(right)
        return
    start = len(left)
    stop = start + size
    uses = [[o for o in range(len(stations)) if mask & (1 << o)] for mask in masks]
    history = []
    outstanding = []
    deadlines = []
    for o, (p, q) in enumerate(stations):
        bit = 1 << o
        history.append([t for t, c in enumerate(left) if masks[c] & bit])
        need = sum(amount for c, amount in enumerate(remaining) if masks[c] & bit)
        outstanding.append(need)
        # Pack occurrences as late as possible against the fixed right boundary.
        # Occurrences p places apart in occurrence order must be q positions apart.
        future = [stop + i for i, c in enumerate(right) if masks[c] & bit][:p][::-1]
        latest = [stop]
        for _ in range(need):
            t = latest[-1] - 1
            if len(future) >= p:
                t = min(t, future[-p] - q)
            if t < start:
                return
            latest.append(t)
            future.append(t)
        deadlines.append(latest)

    def choices(t):
        forced = 0
        blocked = 0
        urgency = [0.0] * len(stations)
        for o, (p, q) in enumerate(stations):
            if outstanding[o] == 0:
                continue
            slack = deadlines[o][outstanding[o]] - t
            if slack < 0:
                return []
            if slack == 0:
                forced |= 1 << o
            if len(history[o]) >= p and t - history[o][-p] < q:
                blocked |= 1 << o
            urgency[o] = 1.0 / (1 + slack)
        if forced & blocked:
            return []
        ranked = []
        for c, amount in enumerate(remaining):
            if amount and not (masks[c] & blocked) and masks[c] & forced == forced:
                score = rng.random() + amount / (stop - t) + sum(urgency[o] for o in uses[c])
                ranked.append((score, c))
        ranked.sort(reverse=True)
        return [c for _, c in ranked]

    path = []
    stack = [iter(choices(start))]
    while stack and budget > 0:
        c = next(stack[-1], None)
        if c is None:
            stack.pop()
            if path:
                old = path.pop()
                remaining[old] += 1
                for o in uses[old]:
                    history[o].pop()
                    outstanding[o] += 1
            continue
        budget -= 1
        t = start + len(path)
        path.append(c)
        remaining[c] -= 1
        for o in uses[c]:
            outstanding[o] -= 1
            history[o].append(t)
        if len(path) == size:
            yield list(left) + path + list(right)
            stack.append(iter(()))
        else:
            stack.append(iter(choices(t + 1)))


def _valid_order(order, demands, masks, stations):
    counts = [0] * len(demands)
    positions = [[] for _ in stations]
    for t, c in enumerate(order):
        if c < 0 or c >= len(counts):
            return False
        counts[c] += 1
        for o, (p, q) in enumerate(stations):
            if masks[c] & (1 << o):
                hits = positions[o]
                if len(hits) >= p and t - hits[-p] < q:
                    return False
                hits.append(t)
    return counts == demands


def random_solutions(data, seed, count):
    if count <= 0 or check_objects(data):
        return []
    rng = random.Random(seed)
    n = int(data['num_cars'])
    k = int(data['num_classes'])
    demands = list(map(int, data['class_demands']))
    if len(demands) != k or any(d < 0 for d in demands) or sum(demands) != n:
        return []
    rows = data['class_option_requirements']
    stations = []
    masks = [0] * k
    for o in range(data['num_options']):
        p = int(data['option_capacities'][o])
        q = int(data['option_window_sizes'][o])
        if q > n or p >= q:
            continue
        if p == 0:
            if any(demands[c] and rows[c][o] for c in range(k)):
                return []
            continue
        bit = 1 << len(stations)
        stations.append((p, q))
        for c in range(k):
            if rows[c][o]:
                masks[c] |= bit
    pool = []
    seen = set()

    def add(order):
        candidate = tuple(order)
        if candidate in seen or not _valid_order(candidate, demands, masks, stations):
            return
        reverse = candidate[::-1]
        pair = (candidate, reverse) if rng.randrange(2) else (reverse, candidate)
        for entry in pair:
            if len(pool) < count and entry not in seen:
                seen.add(entry)
                pool.append(entry)

    # Construct directly from demands, station capacities and class options.
    budget = 40000 if n <= 18 else max(2400, 8 * n)
    for order in _orders([], [], demands, masks, stations, rng, budget):
        add(order)
        if len(pool) >= count or n > 18:
            break

    # A supplied witness can seed interval reconstruction on hard instances.
    # Decode it only after checking its assignment against the primitive data.
    if not pool and n and k:
        witness = data.get('feasibility_witness')
        if isinstance(witness, dict):
            matrix = [[witness.get(f'x_{c}_{t}') for t in range(n)] for c in range(k)]
            if not check_solution(data, {'class_at_position': matrix}):
                add(np.argmax(matrix, axis=0).tolist())
    for _ in range(6):
        if pool:
            break
        order = next(_orders([], [], demands, masks, stations, rng, budget), None)
        if order is not None:
            add(order)

    stalls = 0
    while pool and len(pool) < count and n >= 2 and sum(d > 0 for d in demands) > 1 and stalls < 14:
        before = len(pool)
        base = list(rng.choice(pool))
        for _ in range(16):
            a, b = sorted(rng.sample(range(n), 2))
            move = rng.randrange(3)
            candidate = base.copy()
            if move == 0:
                candidate[a], candidate[b] = candidate[b], candidate[a]
            elif move == 1:
                candidate[a:b + 1] = reversed(candidate[a:b + 1])
            else:
                car = candidate.pop(b)
                candidate.insert(a, car)
            add(candidate)
            if len(pool) >= count:
                break
        if len(pool) < count:
            width = rng.randint(2, min(n, 32))
            a = rng.randrange(n - width + 1)
            b = a + width
            inventory = [0] * k
            for c in base[a:b]:
                inventory[c] += 1
            origin = len(pool)
            for order in _orders(base[:a], base[b:], inventory, masks, stations, rng, 1800):
                add(order)
                if len(pool) >= count or len(pool) >= origin + 4:
                    break
        if len(pool) == before and stalls in (0, 5):
            offsets = list(range(1, n))
            rng.shuffle(offsets)
            for offset in offsets:
                add(base[offset:] + base[:offset])
                if len(pool) >= count:
                    break
        stalls = stalls + 1 if len(pool) == before else 0
    return [{'class_at_position': [[int(chosen == c) for chosen in order] for c in range(k)]} for order in pool]
