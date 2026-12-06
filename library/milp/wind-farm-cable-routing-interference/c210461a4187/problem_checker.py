import math
import random
from collections import Counter


OBJECTIVE_SENSE = 'minimize'
ABS_TOL = 1e-6
REL_TOL = 1e-6


def _le(a, b):
    if a <= b:
        return True
    if not math.isfinite(a) or not math.isfinite(b):
        return False
    return a - b <= ABS_TOL + REL_TOL * max(abs(a), abs(b))


def _equal(a, b):
    return _le(a, b) and _le(b, a)


def _number(value):
    try:
        if math.isfinite(value):
            return float(value)
    except (TypeError, ValueError, OverflowError):
        pass
    return None


def _sequence(value):
    if isinstance(value, (str, bytes, dict, set, frozenset)):
        return False
    try:
        return hasattr(value, '__getitem__') and len(value) >= 0
    except TypeError:
        return False


def _hashable(value):
    try:
        hash(value)
        return True
    except TypeError:
        return False


def _attribute(data, field, index):
    values = data.get(field)
    if _sequence(values) and index < len(values):
        return _number(values[index])
    return None


def check_objects(data):
    errors = []
    fields = ('nodes', 'fixed_terminals', 'potential_terminals', 'steiner_nodes')
    lists = {}
    counts = {}
    for field in fields:
        values = data.get(field)
        if not _sequence(values):
            errors.append(f'{field} is missing or is not a list of vertex IDs.')
            values = []
        lists[field] = values
        for k, vertex in enumerate(values):
            if not _hashable(vertex):
                errors.append(f'{field}[{k}] has an invalid vertex ID.')
        counts[field] = Counter(v for v in values if _hashable(v))
        for vertex, occurrences in counts[field].items():
            if occurrences > 1:
                errors.append(f'Vertex {vertex!r} occurs more than once in {field}.')
    vertices = counts['nodes']
    for v in vertices:
        memberships = sum(v in counts[field] for field in fields[1:])
        if memberships != 1 or any(not _sequence(data.get(field)) for field in fields[1:]):
            errors.append(f'Graph vertex {v!r} must belong to exactly one vertex class.')
    for field in fields[1:]:
        if data.get('num_' + field) != len(lists[field]):
            errors.append(f'num_{field} must equal the length of {field}.')
        for v in counts[field]:
            if v not in vertices:
                errors.append(f'Vertex {v!r} in {field} is missing from nodes.')
    root = data.get('root')
    if 'root' not in data or not _hashable(root) or root not in counts['fixed_terminals']:
        errors.append('The root must identify a fixed terminal.')
    for i, v in enumerate(lists['potential_terminals']):
        for field, name in [('turbine_costs', 'installation cost'), ('annual_yields', 'interference-free annual yield')]:
            value = _attribute(data, field, i)
            if value is None or value <= 0:
                errors.append(f'Potential turbine {v!r} at index {i} needs a strictly positive finite {name}.')
    edges = data.get('cable_edges')
    if not _sequence(edges):
        return errors + ['The available cable connection list is missing or malformed.']
    seen = set()
    for e, edge in enumerate(edges):
        valid = _sequence(edge) and len(edge) == 2
        if valid:
            u, v = edge
            valid = all(_hashable(w) and w in vertices for w in edge) and u != v
        if not valid:
            errors.append(f'Cable connection {e} needs two distinct graph vertices as endpoints.')
        else:
            key = frozenset(edge)
            if key in seen:
                errors.append(f'Cable connection {e} repeats the undirected edge {u!r}, {v!r}.')
            seen.add(key)
        cost = _attribute(data, 'edge_costs', e)
        if cost is None or cost < 0:
            errors.append(f'Cable connection {e} needs a finite nonnegative cable cost.')
    return errors


def _value(raw, label, binary, errors):
    value = _number(raw)
    if value is None:
        errors.append(f'{label} must be a finite number.')
        return None
    if binary:
        for bit in (0, 1):
            if _equal(value, bit):
                return bit
        errors.append(f'{label} must be binary.')
    elif not _le(0.0, value):
        errors.append(f'{label} must be nonnegative.')
    return value


def _vector(solution, field, size, binary, errors, oriented=False):
    raw = solution.get(field)
    if not _sequence(raw) or len(raw) != size:
        errors.append(f'{field} must have {size} entries.')
        return None
    result = []
    for k, entry in enumerate(raw):
        if oriented:
            if not _sequence(entry) or len(entry) != 2:
                errors.append(f'{field}[{k}] must contain forward and reverse values.')
                result.append([None, None])
            else:
                result.append([_value(entry[t], f'{field}[{k}][{t}]', binary, errors) for t in range(2)])
        else:
            result.append(_value(entry, f'{field}[{k}]', binary, errors))
    return result


def _pairs(n):
    for i in range(n):
        for j in range(i + 1, n):
            yield i, j


def _check_tree(root, required, arcs, errors):
    children = {}
    vertices = set(required)
    for u, v in arcs:
        vertices.update((u, v))
        children.setdefault(u, []).append(v)
    reached = {root}
    stack = [root]
    while stack:
        for child in children.get(stack.pop(), ()):
            if child not in reached:
                reached.add(child)
                stack.append(child)
    if reached != vertices or len(arcs) != len(vertices) - 1:
        errors.append('Selected cable arcs must form one tree directed from the root, spanning every fixed terminal, built turbine and selected cable endpoint.')


def _check_solution(data, solution):
    errors = []
    sites = data['potential_terminals']
    nodes = data['nodes']
    fixed = set(data['fixed_terminals'])
    root = data['root']
    edges = data['cable_edges']
    n = len(sites)
    index = {v: i for i, v in enumerate(sites)}
    y = _vector(solution, 'turbine_built', n, True, errors)
    x = _vector(solution, 'cable_arc_selected', len(edges), True, errors, oriented=True)
    flow = _vector(solution, 'connectivity_flow', len(edges), False, errors, oriented=True)
    m = _vector(solution, 'pair_activation', n * (n - 1) // 2, False, errors)
    allowance = _value(solution.get('total_interference'), 'total_interference', False, errors)
    known_y = y is not None and None not in y
    chosen = {sites[i] for i in range(n) if known_y and y[i] == 1}
    known_x = x is not None and all(None not in row for row in x)
    selected = []
    net_terms = {v: [] for v in nodes}
    missing_flow = set()
    capacity = len(fixed) + n
    for e, (a, b) in enumerate(edges):
        for t, (u, v) in enumerate(((a, b), (b, a))):
            bit = x[e][t] if x is not None else None
            amount = flow[e][t] if flow is not None else None
            if bit == 1:
                selected.append((u, v))
            if bit is not None and v in index and y is not None:
                built = y[index[v]]
                if built is not None and not _le(bit, built):
                    errors.append(f'Arc {u!r} to {v!r} enters an unbuilt turbine site.')
            if amount is None:
                missing_flow.update((u, v))
            else:
                net_terms[u].append(-amount)
                net_terms[v].append(amount)
                if bit is not None and not _le(amount, capacity * bit):
                    errors.append(f'Flow on arc {u!r} to {v!r} exceeds the activation bound.')
    if known_x and known_y:
        _check_tree(root, fixed | chosen, selected, errors)
    if flow is not None:
        for v in nodes:
            if v in missing_flow:
                continue
            if v == root:
                demand = -(len(fixed) - 1 + math.fsum(y)) if known_y else None
            elif v in index:
                demand = y[index[v]] if y is not None else None
            else:
                demand = int(v in fixed)
            if demand is not None and not _equal(math.fsum(net_terms[v]), demand):
                errors.append(f'Flow balance at vertex {v!r} must equal {demand:g}.')
    losses = data['pairwise_interferences']
    distances = data['pair_distances']
    charges = []
    physical_losses = []
    for k, (i, j) in enumerate(_pairs(n)):
        coefficient = losses[i][j] + losses[j][i]
        yi = y[i] if y is not None else None
        yj = y[j] if y is not None else None
        activation = m[k] if m is not None else None
        if yi is not None and yj is not None:
            if yi == 1 and yj == 1:
                physical_losses.append(coefficient)
            if distances[i][j] < data['minimum_distance'] and not _le(yi + yj, 1):
                errors.append(f'Turbine sites {sites[i]!r} and {sites[j]!r} violate minimum separation.')
            if activation is not None and not _le(yi + yj - 1, activation):
                errors.append(f'Pair activation for candidate indices {i}, {j} is below its joint-installation bound.')
        if activation is not None:
            charges.append(coefficient * max(0.0, activation))
    if allowance is not None and m is not None and None not in m:
        if not _le(math.fsum(charges), allowance):
            errors.append('Total interference is below the sum of the activated directed wake losses.')
    if known_y:
        gross = math.fsum(q * bit for q, bit in zip(data['annual_yields'], y))
        quota = data['energy_quota']
        if allowance is not None and not _le(quota, gross - allowance):
            errors.append('Annual yield after deducting total_interference is below the quota.')
        elif not _le(quota, gross - math.fsum(physical_losses)):
            errors.append('Annual yield after the wake losses of the installed turbines is below the quota.')
    return errors


def check_solution(data, solution):
    errors = check_objects(data)
    if errors:
        return errors
    if not hasattr(solution, 'get'):
        return ['The solution must provide the named solution fields.']
    try:
        return _check_solution(data, solution)
    except (IndexError, KeyError, TypeError, ValueError, OverflowError) as exc:
        return [f'The numerical requirements could not be evaluated ({exc}).']


def solution_objective(data, solution):
    site_cost = dict(zip(data['potential_terminals'], data['turbine_costs']))
    terms = []
    for e, (u, v) in enumerate(data['cable_edges']):
        for t, head in enumerate((v, u)):
            x = float(solution['cable_arc_selected'][e][t])
            if _equal(x, 0):
                continue
            if _equal(x, 1):
                x = 1.0
            terms.append(x * (data['edge_costs'][e] + site_cost.get(head, 0.0)))
    return math.fsum(terms)


def _independent_pool(conflicts, rng, greedy):
    remaining = (1 << len(conflicts)) - 1
    pool = 0
    while remaining:
        candidates = []
        bits = remaining
        best = len(conflicts) + 1
        while bits:
            bit = bits & -bits
            bits ^= bit
            i = bit.bit_length() - 1
            degree = (conflicts[i] & remaining).bit_count() if greedy else 0
            if degree < best:
                candidates = []
                best = degree
            if degree == best:
                candidates.append(i)
        i = rng.choice(candidates)
        bit = 1 << i
        pool |= bit
        remaining &= ~(conflicts[i] | bit)
    return pool


def _grow(data, adjacent, index, conflicts, pool, rng):
    root = data['root']
    fixed = set(data['fixed_terminals'])
    losses = data['pairwise_interferences']
    yields = data['annual_yields']
    quota = data['energy_quota']
    reached = {root}
    fixed_left = len(fixed) - 1
    frontier = list(adjacent[root])
    branches = []
    installed = []
    gross = loss = 0.0
    lengths = []
    if not fixed_left and _le(quota, 0.0):
        lengths.append(0)
    while frontier:
        k = rng.randrange(len(frontier))
        frontier[k], frontier[-1] = frontier[-1], frontier[k]
        e, t, u, v = frontier.pop()
        if v in reached:
            continue
        if v in index:
            i = index[v]
            if not (pool & (1 << i)):
                continue
            pool &= ~conflicts[i]
            loss += math.fsum(losses[i][j] + losses[j][i] for j in installed)
            gross += yields[i]
            installed.append(i)
        elif v in fixed:
            fixed_left -= 1
        reached.add(v)
        branches.append((e, t, u, v))
        frontier.extend(arc for arc in adjacent[v] if arc[3] not in reached)
        if not fixed_left and _le(quota, gross - loss):
            lengths.append(len(branches))
    if lengths:
        return branches[:rng.choice(lengths)]
    return None


def _encode(data, branches, index):
    edges = data['cable_edges']
    x = [[0, 0] for _ in edges]
    flow = [[0.0, 0.0] for _ in edges]
    y = [0] * len(index)
    fixed = set(data['fixed_terminals'])
    demand = {v: 0 for v in data['nodes']}
    for e, t, u, v in reversed(branches):
        if v in index:
            y[index[v]] = 1
        demand[v] += int(v in index or v in fixed)
        demand[u] += demand[v]
        x[e][t] = 1
        flow[e][t] = demand[v]
    m = []
    charges = []
    losses = data['pairwise_interferences']
    for i, j in _pairs(len(y)):
        active = y[i] * y[j]
        m.append(active)
        if active:
            charges.append(losses[i][j] + losses[j][i])
    return {'turbine_built': y, 'cable_arc_selected': x, 'connectivity_flow': flow,
            'pair_activation': m, 'total_interference': math.fsum(charges)}


def random_solutions(data, seed, count):
    if count <= 0 or check_objects(data):
        return []
    rng = random.Random(seed)
    sites = data['potential_terminals']
    index = {v: i for i, v in enumerate(sites)}
    n = len(sites)
    adjacent = {v: [] for v in data['nodes']}
    for e, (u, v) in enumerate(data['cable_edges']):
        adjacent[u].append((e, 0, u, v))
        adjacent[v].append((e, 1, v, u))
    conflicts = [0] * n
    wake_conflicts = [0] * n
    losses = data['pairwise_interferences']
    for i, j in _pairs(n):
        if data['pair_distances'][i][j] < data['minimum_distance']:
            conflicts[i] |= 1 << j
            conflicts[j] |= 1 << i
        if losses[i][j] + losses[j][i] > 0:
            wake_conflicts[i] |= 1 << j
            wake_conflicts[j] |= 1 << i
    wake_conflicts = [a | b for a, b in zip(wake_conflicts, conflicts)]
    all_sites = (1 << n) - 1
    seen = set()
    results = []

    def try_pool(pool):
        branches = _grow(data, adjacent, index, conflicts, pool, rng)
        if branches is None:
            return
        key = frozenset((e, t) for e, t, _, _ in branches)
        if key in seen:
            return
        seen.add(key)
        solution = _encode(data, branches, index)
        if not check_solution(data, solution):
            results.append(solution)

    for attempt in range(max(64, 12 * count)):
        mode = attempt % 5
        if mode == 0:
            pool = all_sites
        else:
            mask = wake_conflicts if mode in (2, 4) else conflicts
            pool = _independent_pool(mask, rng, mode in (1, 2))
        try_pool(pool)
        if len(results) == count:
            return results
    if not results and n <= 16:
        offset = rng.randrange(1 << n)
        for k in range(1 << n):
            try_pool(k ^ offset)
            if len(results) == count:
                return results
    if results and len(results) < count:
        # A fixed physical layout can admit distinct continuous certificates.
        originals = list(results)
        for _ in range(4 * count):
            base = rng.choice(originals)
            gross = math.fsum(q * y for q, y in zip(data['annual_yields'], base['turbine_built']))
            slack = gross - data['energy_quota'] - base['total_interference']
            candidate = dict(base)
            if slack > 0:
                candidate['total_interference'] += rng.random() * slack
            else:
                free = [k for k, (i, j) in enumerate(_pairs(n)) if losses[i][j] + losses[j][i] == 0]
                if not free:
                    continue
                candidate['pair_activation'] = list(base['pair_activation'])
                candidate['pair_activation'][rng.choice(free)] += rng.uniform(0.25, 2.0)
            if candidate not in results and not check_solution(data, candidate):
                results.append(candidate)
                if len(results) == count:
                    break
    return results
