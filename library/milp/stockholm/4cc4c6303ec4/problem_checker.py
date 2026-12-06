import math
import random

OBJECTIVE_SENSE = 'minimize'
ABS_TOL = 1e-8


def _finite(x):
    if not isinstance(x, (int, float)):
        return False
    try:
        return math.isfinite(x)
    except OverflowError:
        return False


def _seq(x):
    return isinstance(x, (list, tuple))


def _at(row, i):
    return row[i] if _seq(row) and i < len(row) else None


def _array(value, name, size, errors):
    if not _seq(value):
        errors.append(f'{name} must be an array.')
        return []
    if size is not None and len(value) != size:
        errors.append(f'{name} has {len(value)} entries and requires {size}.')
    return value


def _identifier(x):
    return isinstance(x, str) or _finite(x)


def _network(data, errors):
    tables = []
    for field, count in [('nodes', 'num_nodes'), ('arcs', 'num_arcs'), ('od_pairs', 'num_od_pairs')]:
        table = _array(data.get(field), field, None, errors)
        declared = data.get(count)
        if type(declared) is not int or declared != len(table):
            errors.append(f'{count} must equal the number of entries in {field} ({len(table)}).')
        tables.append(table)
    nodes, raw_arcs, raw_markets = tables
    positions = {}
    for v, node in enumerate(nodes):
        if not _identifier(node) or node in positions:
            errors.append(f'nodes[{v}] must contain a distinct node identifier.')
        else:
            positions[node] = v
    pairs = []
    for field, raw in [('arcs', raw_arcs), ('od_pairs', raw_markets)]:
        indexed = []
        seen = set()
        for i, pair in enumerate(raw):
            if not _seq(pair) or len(pair) != 2 or any(not _identifier(x) or x not in positions for x in pair):
                errors.append(f'{field}[{i}] must identify two ordered network nodes.')
                indexed.append(None)
                continue
            ends = (positions[pair[0]], positions[pair[1]])
            if ends in seen:
                errors.append(f'{field}[{i}] duplicates the ordered pair {pair!r}.')
            seen.add(ends)
            indexed.append(ends)
        pairs.append(indexed)
    arcs, markets = pairs
    endpoints = {v for arc in arcs if arc is not None for v in arc}
    for node, v in positions.items():
        if v not in endpoints:
            errors.append(f'Node {node!r} does not occur as a road arc endpoint.')
    return len(nodes), arcs, markets


def _sparse(data, field, k_count, m, errors, nonnegative=False):
    source = _array(data.get(field), field, k_count, errors)
    indices = {str(a): a for a in range(m)}
    result = []
    for k in range(k_count):
        raw = _at(source, k)
        if not isinstance(raw, dict):
            errors.append(f'{field}[{k}] requires a sparse arc dictionary.')
            result.append(None)
            continue
        row = {}
        for key, value in raw.items():
            if key not in indices:
                errors.append(f'{field}[{k}] contains an unknown arc key {key!r}.')
                continue
            a = indices[key]
            if not _finite(value) or (nonnegative and value < 0):
                domain = 'finite nonnegative' if nonnegative else 'finite'
                errors.append(f'{field}[{k}][{key!r}] requires a {domain} value.')
                row[a] = None
            else:
                row[a] = value
        result.append(row)
    return result


def _numbers(raw, field, size, errors):
    row = _array(raw, field, size, errors)
    values = []
    for i in range(size):
        value = _at(row, i)
        if not _finite(value):
            errors.append(f'{field}[{i}] requires a finite real value.')
            value = None
        values.append(value)
    return values


def _inputs(data, errors):
    n, arcs, markets = _network(data, errors)
    m, k_count = len(arcs), len(markets)
    delay = _numbers(data.get('arc_delays'), 'arc_delays', m, errors)
    flow = _sparse(data, 'system_optimal_flows', k_count, m, errors, True)
    epsilon = _sparse(data, 'epsilon', k_count, m, errors)
    threshold, cap = data.get('min_flow'), data.get('max_toll')
    for key, value in [('min_flow', threshold), ('max_toll', cap)]:
        if not _finite(value):
            errors.append(f'{key} requires a finite value.')
    return n, arcs, delay, flow, epsilon, threshold, cap


def check_solution(data, solution):
    errors = []
    n, arcs, delay, flows, epsilon, threshold, cap = _inputs(data, errors)
    if not isinstance(solution, dict):
        return errors + ['The solution must contain the three indexed solution fields.']
    m = len(arcs)
    selected = _numbers(solution.get('toll_selected'), 'toll_selected', m, errors)
    charge = _numbers(solution.get('toll_charge'), 'toll_charge', m, errors)
    rows = _array(solution.get('node_potential'), 'node_potential', len(flows), errors)
    for a, (y, t) in enumerate(zip(selected, charge)):
        if y is not None and y not in (0, 1):
            errors.append(f'toll_selected[{a}] must be binary.')
        if t is not None and t < -ABS_TOL:
            errors.append(f'toll_charge[{a}] must be nonnegative.')
        if t is not None and y is not None and _finite(cap) and t - cap * y > ABS_TOL:
            errors.append(f'Arc {a} exceeds its selection-dependent toll bound.')
    for k, flow in enumerate(flows):
        p = _numbers(_at(rows, k), f'node_potential[{k}]', n, errors)
        for a, arc in enumerate(arcs):
            if arc is None or delay[a] is None or charge[a] is None:
                continue
            u, v = arc
            if p[u] is None or p[v] is None:
                continue
            residual = (p[u] - p[v]) - charge[a] - delay[a]
            if residual > ABS_TOL:
                errors.append(f'Commodity {k}, arc {a} violates the all-arc equilibrium inequality.')
            volume = flow.get(a, 0) if flow is not None else None
            allowance = epsilon[k].get(a, 0) if epsilon[k] is not None else None
            if volume is not None and _finite(threshold) and volume > threshold and allowance is not None:
                if residual + allowance < -ABS_TOL:
                    errors.append(f'Commodity {k}, arc {a} violates the used-arc equilibrium inequality.')
    return errors


def solution_objective(data, solution):
    selected = solution['toll_selected']
    if not _seq(selected) or len(selected) != data['num_arcs'] or any(y not in (0, 1) for y in selected):
        raise ValueError('The objective requires one binary selection per arc.')
    return float(sum(selected))


def _labels(n, edges):
    # An edge (i, j, w) imposes label[j] <= label[i] + w.
    labels = [0.0] * n
    for _ in range(n):
        changed = False
        for i, j, w in edges:
            candidate = labels[i] + w
            if labels[j] - candidate > 1e-10:
                labels[j] = candidate
                changed = True
        if not changed:
            return labels
    return None if n else labels


def _certificate(n, arcs, costs, tight):
    edges = [(v, u, costs[a]) for a, (u, v) in enumerate(arcs)]
    for a, allowance in tight.items():
        u, v = arcs[a]
        edges.append((u, v, allowance - costs[a]))
    return _labels(n, edges)


def check_objects(data):
    errors = []
    n, arcs, markets = _network(data, errors)
    m, k_count = len(arcs), len(markets)
    flows = _sparse(data, 'system_optimal_flows', k_count, m, errors, True)
    free, slope, delays = [_array(data.get(key), key, m, errors) for key in ('free_time', 'slope', 'arc_delays')]
    demand = _array(data.get('demand'), 'demand', k_count, errors)
    marginal = []
    for a in range(m):
        volumes = [row.get(a, 0) if row is not None else None for row in flows]
        b, s, delay = _at(free, a), _at(slope, a), _at(delays, a)
        if not _finite(b) or not _finite(s) or b < 0 or s < 0 or None in volumes:
            errors.append(f'Arc {a}: evaluating its congestion function requires free time, a nonnegative slope and a known aggregate flow.')
            marginal.append(None)
            continue
        load = math.fsum(volumes)
        expected = b + s * load
        if not _finite(delay) or not math.isclose(delay, expected, rel_tol=1e-10, abs_tol=ABS_TOL):
            errors.append(f'Arc {a}: its travel time must equal free_time + slope * aggregate flow ({expected:g}).')
        marginal.append(b + 2 * s * load)
    complete_costs = all(_finite(c) for c in marginal) and None not in arcs
    if not complete_costs:
        errors.append('System-optimal traffic assignment: checking minimum total travel time requires marginal travel times and endpoints for every arc.')
    for k, market in enumerate(markets):
        row, amount = flows[k], _at(demand, k)
        if row is None or any(x is None for x in row.values()) or market is None or not _finite(amount) or amount < 0 or None in arcs:
            errors.append(f'System-optimal traffic assignment, commodity {k}: checking flow balance requires its OD nodes, nonnegative demand, arc endpoints and nonnegative flows.')
            continue
        origin, destination = market
        balances = [[] for _ in range(n)]
        balances[origin].append(-amount)
        balances[destination].append(amount)
        for a, volume in row.items():
            u, v = arcs[a]
            balances[u].append(volume)
            balances[v].append(-volume)
        for v, terms in enumerate(balances):
            if abs(math.fsum(terms)) > ABS_TOL:
                errors.append(f'System-optimal traffic assignment, commodity {k}: flow balance fails at node position {v}.')
        if complete_costs:
            positive = {a: 0.0 for a, x in row.items() if x > 0}
            if _certificate(n, arcs, marginal, positive) is None:
                errors.append(f'System-optimal traffic assignment, commodity {k}: a feasible flow exchange reduces total travel time at the supplied aggregate load.')
    return errors


def _projection_start(n, arcs, delay, tight, cap):
    # Recover shared charges by cyclic half-space projections when the direct constructions fail.
    t = [0.0] * len(arcs)
    p = [[0.0] * n for _ in tight]
    for _ in range(12000):
        largest = 0.0
        for row, bounds in zip(p, tight):
            for a, (u, v) in enumerate(arcs):
                gap = row[u] - row[v] - delay[a] - t[a]
                correction = max(0.0, gap)
                if a in bounds and gap < -bounds[a]:
                    correction = gap + bounds[a]
                largest = max(largest, abs(correction))
                if correction:
                    if u != v:
                        correction /= 3.0
                        row[u] -= correction
                        row[v] += correction
                    t[a] = min(cap, max(0.0, t[a] + correction))
        if largest <= ABS_TOL * 0.25:
            return t, p
    return None


def random_solutions(data, seed, count):
    if count <= 0:
        return []
    errors = []
    n, arcs, delay, flows, epsilon, threshold, cap = _inputs(data, errors)
    if errors or cap < 0:
        return []
    rng = random.Random(seed)
    m = len(arcs)
    tight = [{a: epsilon[k].get(a, 0) for a in range(m) if flow.get(a, 0) > threshold} for k, flow in enumerate(flows)]
    trials = [[0.0] * m]
    slope = data.get('slope')
    if _seq(slope) and len(slope) == m and all(_finite(x) and x >= 0 for x in slope):
        externality = [slope[a] * math.fsum(row.get(a, 0) for row in flows) for a in range(m)]
        trials.append([min(cap, x) for x in externality])
        if any(x > cap for x in externality):
            # A common change in node potentials can bring marginal-cost tolls inside the cap.
            edges = []
            for (u, v), t in zip(arcs, externality):
                edges.extend([(u, v, t), (v, u, cap - t)])
            h = _labels(n, edges)
            if h is not None:
                trials.append([min(cap, max(0.0, t + h[u] - h[v])) for t, (u, v) in zip(externality, arcs)])
    starts = []
    for t in trials:
        if any(t == previous for previous, _ in starts):
            continue
        costs = [x + y for x, y in zip(delay, t)]
        potentials = [_certificate(n, arcs, costs, bounds) for bounds in tight]
        if all(row is not None for row in potentials):
            starts.append((t, potentials))
    if not starts:
        start = _projection_start(n, arcs, delay, tight, cap)
        if start is None:
            return []
        starts.append(start)
    result, seen = [], set()
    for attempt in range(4 * count + 4):
        base, rows = rng.choice(starts)
        t = list(base)
        p = [list(row) for row in rows]
        # Shift the potential of each node for every commodity while preserving effective cost differences.
        incident = [[] for _ in range(n)]
        for a, (u, v) in enumerate(arcs):
            if u != v:
                incident[u].append((a, 1))
                incident[v].append((a, -1))
        order = list(range(n))
        rng.shuffle(order)
        if attempt % 3 != 0:
            for v in order:
                low, high = -cap, cap
                for a, sign in incident[v]:
                    left, right = (-t[a], cap - t[a]) if sign == 1 else (t[a] - cap, t[a])
                    low, high = max(low, left), min(high, right)
                shift = rng.choice((low, high, rng.uniform(low, high)))
                for a, sign in incident[v]:
                    t[a] = min(cap, max(0.0, t[a] + sign * shift))
                for row in p:
                    row[v] += shift
        # With potentials fixed, each arc has its own interval of admissible tolls.
        for a, (u, v) in enumerate(arcs):
            low, high = 0.0, cap
            for row, bounds in zip(p, tight):
                difference = row[u] - row[v] - delay[a]
                low = max(low, difference)
                if a in bounds:
                    high = min(high, difference + bounds[a])
            if low <= high:
                t[a] = low if attempt == 0 else rng.choice((low, high, rng.uniform(low, high)))
        selected = [1 if x > 0 else (rng.randrange(2) if attempt else 0) for x in t]
        for row in p:
            offset = rng.uniform(-1, 1)
            for v in range(n):
                row[v] += offset
        key = (tuple(selected), tuple(t), tuple(tuple(row) for row in p))
        if key in seen:
            continue
        candidate = {'toll_selected': selected, 'toll_charge': t, 'node_potential': p}
        if not check_solution(data, candidate):
            result.append(candidate)
            seen.add(key)
            if len(result) == count:
                break
    return result
