import math
import random

OBJECTIVE_SENSE = 'minimize'


def _number(value):
    if isinstance(value, (bool, str, bytes)) or not math.isfinite(value):
        raise ValueError('Expected a finite real number.')
    return float(value)


def _integer(value):
    if isinstance(value, bool) or int(value) != value:
        raise ValueError('Expected an integer.')
    return int(value)


def _tolerance(x, y):
    return 1e-6 + 1e-6 * max(abs(x), abs(y))


def _below(x, y):
    return x < y and y - x > _tolerance(x, y)


def _vector(values, n, nullable=False):
    if isinstance(values, (dict, str, bytes)) or len(values) != n:
        raise ValueError(f'Expected a vector of length {n}.')
    return [None if nullable and x is None else _number(x) for x in values]


def _row(entries, n):
    terms = {}
    for cell, coefficient in entries:
        i = _integer(cell) - 1
        if not 0 <= i < n:
            raise ValueError(f'Cell {cell} is outside the table.')
        terms[i] = terms.get(i, 0.0) + _number(coefficient)
    return [(i, coefficient) for i, coefficient in terms.items() if coefficient != 0.0]


def _matrix(data, n):
    m = _integer(data['num_relations'])
    raw = data['additivity_matrix']
    if m < 0 or len(raw) != m:
        raise ValueError('The number of supplied equations differs from num_relations.')
    return [_row(entries, n) for entries in raw]


def _shape(data, n):
    try:
        r, c, k = map(_integer, data['table_shape'])
        if min(r, c, k) > 0 and r * c * k == n:
            return r, c, k
    except (KeyError, TypeError, ValueError, OverflowError):
        pass
    return None


def _slices(r, c, k):
    for region in range(r):
        start = region * c * k
        for period in range(k):
            yield range(start + period, start + c * k, k)
    for industry in range(c):
        for period in range(k):
            yield range(industry * k + period, r * c * k, c * k)
    for pair in range(r * c):
        yield range(pair * k, (pair + 1) * k)


def check_objects(data):
    try:
        n = _integer(data['num_cells'])
        a = _vector(data['cell_values'], n)
        m = _integer(data['num_relations'])
        raw = data['additivity_matrix']
        if m < 0 or len(raw) != m:
            return ['Original statistical table: the declared marginal relations are incomplete or inconsistent in number.']
    except (KeyError, IndexError, TypeError, ValueError, OverflowError) as exc:
        return [f'Original statistical table: its marginal sums cannot be checked ({exc}).']
    totals = data.get('marginal_totals')
    shape = _shape(data, n)
    slices = None
    if shape is not None:
        r, c, k = shape
        if m == (r + c) * k + r * c:
            slices = _slices(r, c, k)
    errors = []
    for j, entries in enumerate(raw):
        members = next(slices) if slices is not None else None
        label = f'Original statistical table, marginal relation {j + 1}'
        try:
            row = _row(entries, n)
            signed = any(v < 0.0 for _, v in row) and any(v > 0.0 for _, v in row)
            if totals is None and signed:
                # An adjustable marginal is on the opposite side from its contributors.
                lhs = math.fsum(v * a[i] for i, v in row if v > 0.0)
                rhs = math.fsum(-v * a[i] for i, v in row if v < 0.0)
            else:
                rhs = _number(totals[j])
                lhs = math.fsum(v * a[i] for i, v in row)
            if abs(lhs - rhs) > _tolerance(lhs, rhs):
                errors.append(f'{label}: the original cells give {lhs}, but the marginal requires {rhs}.')
            elif members is not None and all(v == 1.0 for _, v in row):
                total = math.fsum(a[i] for i in members)
                if abs(total - rhs) > _tolerance(total, rhs):
                    errors.append(f'{label}: the corresponding original slice sums to {total}, but its stored marginal is {rhs}.')
        except (KeyError, IndexError, TypeError, ValueError, OverflowError) as exc:
            errors.append(f'{label}: the marginal sum cannot be checked ({exc}).')
    return errors


def _problem(data):
    n = _integer(data['num_cells'])
    a = _vector(data['cell_values'], n)
    rows = _matrix(data, n)
    lower = _vector(data['release_lower_bounds'], n, True)
    upper = _vector(data['release_upper_bounds'], n, True)
    cells = data['sensitive_cells']
    signs = data['protection_directions']
    levels = data['protection_levels']
    if len(signs) != len(cells) or len(levels) != len(cells):
        raise ValueError('Protection data are incomplete.')
    protected = []
    for cell, direction, level in zip(cells, signs, levels):
        i = _integer(cell) - 1
        direction = _integer(direction)
        level = _number(level)
        if not 0 <= i < n or direction not in (-1, 1) or level < 0.0:
            raise ValueError(f'Invalid protection data for cell {cell}.')
        protected.append((i, direction, level))
    return a, rows, lower, upper, protected


def _violations(problem, z):
    a, rows, lower, upper, protected = problem
    errors = []
    for j, row in enumerate(rows, 1):
        residual = math.fsum(v * z[i] for i, v in row)
        if abs(residual) > _tolerance(residual, 0.0):
            errors.append(f'Additivity relation {j} has perturbation sum {residual}, expected zero.')
    for i, change in enumerate(z):
        released = a[i] + change
        if lower[i] is not None and _below(released, lower[i]):
            errors.append(f'Cell {i + 1} releases {released}, below its lower bound {lower[i]}.')
        if upper[i] is not None and _below(upper[i], released):
            errors.append(f'Cell {i + 1} releases {released}, above its upper bound {upper[i]}.')
    for i, direction, level in protected:
        if _below(direction * z[i], level):
            errors.append(f'Sensitive cell {i + 1} has signed displacement {direction * z[i]} in its prescribed direction, below {level}.')
    return errors


def check_solution(data, solution):
    try:
        n = _integer(data['num_cells'])
        z = _vector(solution['cell_perturbations'], n)
    except (KeyError, IndexError, TypeError, ValueError, OverflowError):
        return ['cell_perturbations must contain one finite real displacement per modeled cell.']
    try:
        return _violations(_problem(data), z)
    except (KeyError, IndexError, TypeError, ValueError, OverflowError) as exc:
        return [f'The supplied requirements could not be evaluated ({exc}).']


def solution_objective(data, solution):
    n = _integer(data['num_cells'])
    z = _vector(solution['cell_perturbations'], n)
    weights = _vector(data['distance_weights'], n)
    return math.fsum(w * change * change for w, change in zip(weights, z))


def _intervals(problem):
    a, _, lower, upper, protected = problem
    lo = [bound - x if bound is not None else -math.inf for x, bound in zip(a, lower)]
    hi = [bound - x if bound is not None else math.inf for x, bound in zip(a, upper)]
    for i, direction, level in protected:
        if direction == 1:
            lo[i] = max(lo[i], level)
        else:
            hi[i] = min(hi[i], -level)
    for i in range(len(a)):
        if lo[i] > hi[i]:
            if _below(hi[i], lo[i]):
                return None
            lo[i] = hi[i] = 0.5 * lo[i] + 0.5 * hi[i]
    return lo, hi


def _finite_box(lo, hi):
    # A finite sampling window also permits draws on one-sided and free cells.
    size = 1.0 + math.fsum(max(0.0, l, -u) for l, u in zip(lo, hi))
    size = max(size, max((abs(x) for side in (lo, hi) for x in side if math.isfinite(x)), default=0.0))
    return [max(x, -size) for x in lo], [min(x, size) for x in hi]


def _edge(graph, u, v, forward, reverse=0.0):
    j = len(graph[u])
    k = len(graph[v])
    graph[u].append([v, k, forward])
    graph[v].append([u, j, reverse])
    return j


def _balance_flow(graph, source, sink):
    # Dinic blocking flows. Each augmentation exhausts an arc in the level graph.
    nodes = len(graph)
    arcs = sum(map(len, graph))
    for _ in range(nodes):
        level = [-1] * nodes
        level[source] = 0
        queue = [source]
        for u in queue:
            for v, _, cap in graph[u]:
                if cap > 0.0 and level[v] == -1:
                    level[v] = level[u] + 1
                    queue.append(v)
        if level[sink] == -1:
            return
        cursor = [0] * nodes
        for _ in range(arcs + 1):
            u = source
            path = []
            for _ in range(2 * arcs + 2):
                if u == sink:
                    amount = min(graph[p][j][2] for p, j in path)
                    for p, j in path:
                        edge = graph[p][j]
                        edge[2] -= amount
                        graph[edge[0]][edge[1]][2] += amount
                    break
                for j in range(cursor[u], len(graph[u])):
                    v, _, cap = graph[u][j]
                    if cap > 0.0 and level[v] == level[u] + 1:
                        cursor[u] = j
                        path.append((u, j))
                        u = v
                        break
                    cursor[u] = j + 1
                else:
                    level[u] = -1
                    if not path:
                        break
                    u, j = path.pop()
                    cursor[u] = j + 1
            if not path:
                break


def _paired_box(r, c, lo, hi):
    low = []
    high = []
    for p in range(r * c):
        i = 2 * p
        l = max(lo[i], -hi[i + 1])
        u = min(hi[i], -lo[i + 1])
        if l > u:
            if _below(u, l):
                return None
            l = u = 0.5 * l + 0.5 * u
        low.append(l)
        high.append(u)
    return _finite_box(low, high)


def _flow_draw(r, c, box, rng):
    low, high = box
    source = r + c
    sink = source + 1
    graph = [[] for _ in range(sink + 1)]
    excess = [0.0] * source
    locations = [None] * (r * c)
    order = list(range(r * c))
    rng.shuffle(order)
    for p in order:
        u, industry = divmod(p, c)
        v = r + industry
        x = rng.uniform(low[p], high[p])
        j = _edge(graph, u, v, max(0.0, high[p] - x), max(0.0, x - low[p]))
        locations[p] = (u, j)
        excess[u] -= x
        excess[v] += x
    for v, balance in enumerate(excess):
        if balance > 0.0:
            _edge(graph, source, v, balance)
        elif balance < 0.0:
            _edge(graph, v, sink, -balance)
    _balance_flow(graph, source, sink)
    z = []
    for p, (u, j) in enumerate(locations):
        x = high[p] - graph[u][j][2]
        z.extend((x, -x))
    return z


def _other_draw(rows, lo, hi, rng, centered):
    # Bounded sparse projections for relation structures outside the two-period construction.
    z = [min(h, max(l, 0.0)) if centered else rng.uniform(l, h) for l, h in zip(lo, hi)]
    if not rows:
        return z
    work = []
    for row in rows:
        movable = [(i, v) for i, v in row if lo[i] != hi[i]]
        norm = math.fsum(v * v for _, v in movable)
        if norm > 0.0:
            fixed = math.fsum(v * lo[i] for i, v in row if lo[i] == hi[i])
            work.append((movable, norm, fixed))
    rng.shuffle(work)
    terms = sum(len(row) for row, _, _ in work)
    for _ in range(min(512, max(2, 500000 // max(1, terms)))):
        worst = 0.0
        for row, norm, fixed in work:
            residual = fixed + math.fsum(v * z[i] for i, v in row)
            worst = max(worst, abs(residual))
            if residual != 0.0:
                step = residual / norm
                for i, v in row:
                    z[i] = min(hi[i], max(lo[i], z[i] - step * v))
        if worst < 1e-9:
            break
    return z


def random_solutions(data, seed, count):
    if count <= 0:
        return []
    rng = random.Random(seed)
    problem = _problem(data)
    a, rows, _, _, _ = problem
    intervals = _intervals(problem)
    if intervals is None:
        return []
    lo, hi = intervals
    shape = _shape(data, len(a))
    paired = False
    if shape is not None and shape[2] == 2:
        r, c, k = shape
        if len(rows) == (r + c) * k + r * c:
            paired = all(len(row) == len(members) and all(i in members and v == 1.0 for i, v in row) for row, members in zip(rows, _slices(r, c, k)))
    anchors = []
    if paired:
        box = _paired_box(r, c, lo, hi)
        if box is None:
            return []
    else:
        lo, hi = _finite_box(lo, hi)
    for trial in range(min(count + 2, 6)):
        if paired:
            z = _flow_draw(r, c, box, rng)
        else:
            z = _other_draw(rows, lo, hi, rng, centered=(trial == 1))
        if not _violations(problem, z) and not any(all(abs(x - y) <= 1e-12 for x, y in zip(z, old)) for old in anchors):
            anchors.append(z)
            if len(anchors) == count:
                break
    if not anchors:
        zero = [0.0] * len(a)
        if not _violations(problem, zero):
            anchors.append(zero)
    result = [{'cell_perturbations': z} for z in anchors]
    if len(anchors) >= 2:
        # Convex combinations preserve every equality and one-sided bound.
        for _ in range(count - len(result)):
            weights = [rng.expovariate(1.0) for _ in anchors]
            total = math.fsum(weights)
            if total == 0.0:
                continue
            weights = [w / total for w in weights]
            z = [math.fsum(w * x for w, x in zip(weights, values)) for values in zip(*anchors)]
            if not _violations(problem, z):
                result.append({'cell_perturbations': z})
    return result
