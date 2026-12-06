import heapq
import math
import random

OBJECTIVE_SENSE = 'minimize'


def _sequence(value):
    return isinstance(value, (list, tuple))


def _integer(value):
    return isinstance(value, int) and not isinstance(value, bool)


def _at(row, index):
    if _sequence(row) and 0 <= index < len(row):
        return row[index]
    return None


def _data_errors(data, audit_risk):
    errors = []
    if not isinstance(data, dict):
        return ['The instance must contain named network data fields.']
    n = data.get('number_of_nodes')
    nodes = data.get('nodes')
    valid_count = _integer(n) and n >= 0
    if not valid_count or not _sequence(nodes) or len(nodes) != n or any(not _integer(v) or v != i for i, v in enumerate(nodes)):
        errors.append('The node records must enumerate the declared nodes in ascending order from zero.')
    members = {v for v in nodes if _integer(v) and valid_count and 0 <= v < n} if _sequence(nodes) else set()
    links = data.get('links')
    demands = data.get('demands')
    for field, records in [('number_of_bidirectional_arcs', links), ('number_of_demands', demands)]:
        count = data.get(field)
        if not _integer(count) or count < 0 or not _sequence(records) or len(records) != count:
            errors.append(f'{field} must match the number of corresponding records.')
    if not _sequence(links):
        links = ()
    if not _sequence(demands):
        demands = ()
    seen_links = set()
    for e, link in enumerate(links):
        if not _sequence(link) or len(link) != 2 or not all(_integer(v) and v in members for v in link) or link[0] >= link[1]:
            errors.append(f'Link {e} must contain two network nodes in strictly increasing order.')
        elif tuple(link) in seen_links:
            errors.append(f'Link {e} repeats a physical link with the same endpoints.')
        else:
            seen_links.add(tuple(link))
    for h, demand in enumerate(demands):
        if not _sequence(demand) or len(demand) != 3:
            errors.append(f'Demand {h} must specify an origin, a destination and an integer flow quantity.')
            continue
        p, q, quantity = demand
        if not all(_integer(v) and v in members for v in (p, q)):
            errors.append(f'Demand {h} must identify two network nodes as endpoints.')
        if not _integer(quantity) or quantity < 0:
            errors.append(f'Demand {h} must specify a nonnegative integer flow quantity.')
    choices = data.get('choices_of_capacities')
    if not _sequence(choices):
        errors.append('The equipment configuration lists are missing.')
        choices = ()
    for e in range(max(len(links), len(choices))):
        indices = _at(choices, e)
        if e >= len(links):
            if _sequence(indices) and indices:
                errors.extend(f'Configuration {k} in equipment row {e} has no physical link.' for k in indices)
            else:
                errors.append(f'Equipment row {e} has no physical link.')
            continue
        if not _sequence(indices):
            errors.append(f'Link {e} is missing its equipment configuration indices.')
            continue
        for k, index in enumerate(indices, 1):
            if not _integer(index) or index != k:
                errors.append(f'Equipment entry {k} on link {e} must have configuration index {k}.')
        for k in range(len(indices) + 1):
            def attribute(field):
                return _at(_at(data.get(field), e), k)
            label = f'Configuration {k} on link {e}'
            cap = attribute('arc_capacities')
            if not _sequence(cap) or len(cap) != 2 or not all(_integer(x) and x >= 0 for x in cap):
                errors.append(f'{label} must specify two nonnegative integer directional capacities.')
            elif k == 0 and any(cap):
                errors.append(f'{label} is the null configuration and must have zero capacity both ways.')
            cost = attribute('link_costs')
            if not (_integer(cost) or isinstance(cost, float) and math.isfinite(cost)):
                errors.append(f'{label} must specify a finite joint cost per copy.')
            lo = attribute('minimum_multipliers')
            hi = attribute('maximum_multipliers')
            if not _integer(lo) or not _integer(hi) or not 0 <= lo <= hi:
                errors.append(f'{label} must specify ordered nonnegative integer multiplier bounds.')
            if audit_risk and k > 0:
                risk = attribute('equipment_risk')
                if not isinstance(risk, int) or risk not in (0, 1):
                    errors.append(f'{label} must specify a binary equipment risk indicator.')
    return errors


def check_objects(data):
    return _data_errors(data, True)


def _arc_map(links):
    arcs = {}
    for e, (i, j) in enumerate(links):
        arcs[i, j] = (e, 0)
        arcs[j, i] = (e, 1)
    return arcs


def _read_path(raw, p, q, arcs):
    if not _sequence(raw):
        return None, 'must have one ordered path'
    current = p
    visited = {p}
    vertices = [p]
    for arc in raw:
        if not _sequence(arc) or len(arc) != 2 or not all(_integer(v) for v in arc):
            return None, 'contains an invalid directed arc record'
        tail, head = arc
        if tail != current:
            return None, f'has a discontinuity at node {current}'
        if (tail, head) not in arcs:
            return None, f'uses a nonexistent arc from {tail} to {head}'
        if head in visited:
            return None, f'revisits node {head}'
        visited.add(head)
        vertices.append(head)
        current = head
    if current != q:
        return None, f'ends at {current} although the destination is {q}'
    return tuple(vertices), None


def check_solution(data, solution):
    errors = _data_errors(data, False)
    if errors:
        return errors
    if not isinstance(solution, dict):
        return ['The solution must give link configurations, copy counts and demand paths.']
    m = data['number_of_bidirectional_arcs']
    d = data['number_of_demands']
    selected = solution.get('selected_configuration')
    copies = solution.get('capacity_multiplier')
    paths = solution.get('demand_path')
    for name, row, size in [('selected_configuration', selected, m), ('capacity_multiplier', copies, m), ('demand_path', paths, d)]:
        if not _sequence(row) or len(row) != size:
            errors.append(f'{name} must contain exactly {size} entries.')
    installed = [None] * m
    for e, equipment in enumerate(data['choices_of_capacities']):
        k = _at(selected, e)
        w = _at(copies, e)
        valid_k = _integer(k) and 0 <= k <= len(equipment)
        valid_w = _integer(w) and w >= 0
        if not valid_k:
            errors.append(f'Link {e} must select one available configuration or its null option.')
        if not valid_w:
            errors.append(f'Link {e} must give one nonnegative integer copy count shared by both directions.')
        minima = data['minimum_multipliers'][e]
        maxima = data['maximum_multipliers'][e]
        indices = range(len(equipment) + 1)
        forced = [j for j in indices if minima[j] >= 1]
        for j in forced:
            if not valid_k or not valid_w or (k, w) != (j, minima[j]):
                errors.append(f'Link {e} requires configuration {j} with exactly {minima[j]} copies.')
        if not forced and valid_w and w > 1:
            errors.append(f'Link {e} permits at most one copy under the no-capacity-multiplier rule.')
        if valid_k and valid_w:
            if not minima[k] <= w <= maxima[k]:
                errors.append(f'Link {e} violates the multiplier bounds for selected configuration {k}.')
            installed[e] = [c * w for c in data['arc_capacities'][e][k]]
    arcs = _arc_map(data['links'])
    loads = [[0, 0] for _ in range(m)]
    routes = {}
    for h, (p, q, quantity) in enumerate(data['demands']):
        vertices, reason = _read_path(_at(paths, h), p, q, arcs)
        if reason:
            errors.append(f'Demand {h} {reason}.')
            continue
        routes.setdefault((p, q), set()).add(vertices)
        for arc in zip(vertices, vertices[1:]):
            e, direction = arcs[arc]
            loads[e][direction] += quantity
    for (p, q), variants in routes.items():
        if len(variants) > 1:
            errors.append(f'Demands from {p} to {q} use different paths.')
        if p < q and (q, p) in routes:
            reversed_routes = {r[::-1] for r in routes[q, p]}
            if len(variants | reversed_routes) > 1:
                errors.append(f'Demands between {p} and {q} violate reverse-path symmetry.')
    for (tail, head), (e, direction) in arcs.items():
        if installed[e] is not None and loads[e][direction] > installed[e][direction]:
            errors.append(f'Arc {tail} to {head} carries {loads[e][direction]} units with only {installed[e][direction]} installed.')
    return errors


def solution_objective(data, solution):
    total = 0
    for e in range(data['number_of_bidirectional_arcs']):
        k = solution['selected_configuration'][e]
        w = solution['capacity_multiplier'][e]
        if not _integer(k) or not 0 <= k <= len(data['choices_of_capacities'][e]) or not _integer(w) or w < 0:
            raise ValueError(f'Invalid equipment selection on link {e}.')
        total += data['link_costs'][e][k] * w
    return float(total)


def _equipment_states(data, e):
    minima = data['minimum_multipliers'][e]
    maxima = data['maximum_multipliers'][e]
    indices = range(len(data['choices_of_capacities'][e]) + 1)
    forced = [k for k in indices if minima[k] >= 1]
    if len(forced) > 1:
        return []
    if forced:
        k = forced[0]
        options = [(k, minima[k])]
    else:
        options = [(k, w) for k in indices for w in range(min(1, maxima[k]) + 1)]
    states = []
    for k, w in options:
        forward, backward = data['arc_capacities'][e][k]
        states.append((k, w, w * forward, w * backward))
    return states


def _route(pair, volumes, graph, loads, states, weights):
    start, end = pair
    distance = {start: 0.0}
    parent = {}
    queue = [(0.0, start)]
    while queue:
        length, u = heapq.heappop(queue)
        if length != distance[u]:
            continue
        if u == end:
            path = [u]
            while u != start:
                u = parent[u]
                path.append(u)
            return tuple(reversed(path))
        for v, e, direction in graph[u]:
            candidate = length + weights[e]
            if candidate >= distance.get(v, math.inf):
                continue
            forward = loads[e][0] + volumes[direction]
            backward = loads[e][1] + volumes[1 - direction]
            if any(a >= forward and b >= backward for _, _, a, b in states[e]):
                distance[v] = candidate
                parent[v] = u
                heapq.heappush(queue, (candidate, v))
    return None


def _ring_candidate(pair, n):
    s, t = pair
    gap = t - s
    step = 1 if gap <= n - gap else -1
    return tuple((s + step * h) % n for h in range(min(gap, n - gap) + 1))


def random_solutions(data, seed, count):
    if count <= 0 or _data_errors(data, False):
        return []
    rng = random.Random(seed)
    links = data['links']
    n = data['number_of_nodes']
    arcs = _arc_map(links)
    graph = [[] for _ in range(n)]
    for (u, v), (e, direction) in arcs.items():
        graph[u].append((v, e, direction))
    states = [_equipment_states(data, e) for e in range(len(links))]
    if any(not row for row in states):
        return []
    traffic = {}
    for p, q, quantity in data['demands']:
        pair = (min(p, q), max(p, q))
        traffic.setdefault(pair, [0, 0])[int(p > q)] += quantity
    found = []
    seen = set()
    for attempt in range(max(64, 16 * count)):
        order = list(traffic)
        rng.shuffle(order)
        if attempt % 3 == 0:
            order.sort(key=lambda pair: -max(traffic[pair]))
        ring = attempt % 5 == 0
        weights = [1.0 + rng.random() * 0.01 if attempt % 3 == 1 else 0.05 + 4.0 * rng.random() for _ in links]
        loads = [[0, 0] for _ in links]
        routes = {}
        for pair in order:
            volumes = traffic[pair]
            if ring:
                path = _ring_candidate(pair, n)
                if any(arc not in arcs for arc in zip(path, path[1:])):
                    break
            else:
                path = _route(pair, volumes, graph, loads, states, weights)
                if path is None:
                    break
            routes[pair] = path
            for arc in zip(path, path[1:]):
                e, direction = arcs[arc]
                loads[e][direction] += volumes[0]
                loads[e][1 - direction] += volumes[1]
        if len(routes) != len(traffic):
            continue
        options = [[(k, w) for k, w, a, b in row if a >= loads[e][0] and b >= loads[e][1]] for e, row in enumerate(states)]
        if any(not row for row in options):
            continue
        chosen = tuple(rng.choice(row) for row in options)
        signature = (chosen, tuple(routes[pair] for pair in traffic))
        if signature in seen:
            continue
        records = []
        for p, q, _ in data['demands']:
            path = routes[min(p, q), max(p, q)]
            if p > q:
                path = path[::-1]
            records.append([[u, v] for u, v in zip(path, path[1:])])
        solution = {'selected_configuration': [k for k, w in chosen], 'capacity_multiplier': [w for k, w in chosen], 'demand_path': records}
        if not check_solution(data, solution):
            seen.add(signature)
            found.append(solution)
            if len(found) == count:
                break
    return found
