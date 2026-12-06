import heapq
import math
import random

OBJECTIVE_SENSE = 'minimize'


def _sequence(value):
    return isinstance(value, (list, tuple))


def _at(row, index):
    if _sequence(row) and 0 <= index < len(row):
        return row[index]
    return None


def _width(row, size):
    return _sequence(row) and len(row) == size


def _number(value):
    return type(value) is int or (type(value) is float and math.isfinite(value))


def _integer(value):
    return type(value) is int or (type(value) is float and value.is_integer())


def _bit(value):
    return (type(value) is bool or _number(value)) and value in (0, 1)


def _pair(record, key, node_ids):
    ends = record.get(key) if isinstance(record, dict) else None
    return (_width(ends, 2) and all(type(v) is int and v in node_ids for v in ends)
            and ends[0] != ends[1])


def check_objects(data):
    if not isinstance(data, dict):
        return ['The instance must supply its backbone objects.']
    errors = []
    nodes = data.get('nodes')
    if not _sequence(nodes):
        errors.append('The backbone node identifiers are missing or malformed.')
        nodes = []
    node_ids = set()
    for v, record in enumerate(nodes):
        if isinstance(record, dict) and type(record.get('id')) is int and record['id'] == v:
            node_ids.add(v)
        else:
            errors.append(f'Node {v} lacks its indexed node identifier.')

    links = data.get('network_topology')
    topology_known = _sequence(links) and len(node_ids) == len(nodes) and _sequence(data.get('nodes'))
    if not _sequence(links):
        errors.append('The physical link collection is missing or malformed.')
        links = []
    for e, link in enumerate(links):
        if not _pair(link, 'link_endpoints', node_ids):
            errors.append(f'Link {e} needs two distinct backbone endpoints to define its opposite arcs.')
            topology_known = False
        menu = _at(data.get('capacity_options'), e)
        if not _sequence(menu) or any(not _number(rate) or rate < 0 for rate in menu):
            errors.append(f'Link {e} needs a menu with one finite nonnegative rate shared by both directions of each option.')

    demands = data.get('traffic_data')
    if not _sequence(demands):
        errors.append('The directed traffic collection is missing or malformed.')
        demands = []
    for d, record in enumerate(demands):
        ends_ok = _pair(record, 'demand_endpoints', node_ids)
        volume = record.get('demand_volumes') if isinstance(record, dict) else None
        if not ends_ok or not _number(volume) or volume <= 0:
            errors.append(f'Demand {d} needs an ordered pair of distinct backbone endpoints and a positive finite volume.')

    states = data.get('operating_states')
    if not _sequence(states):
        errors.append('The operating state collection is missing or malformed.')
        states = []
    seen = set()
    for o, failed in enumerate(states):
        if failed is not None and (type(failed) is not int or failed not in node_ids):
            errors.append(f'State {o} must identify normal operation or one existing failed node.')
        elif failed in seen:
            errors.append(f'State {o} repeats the operating state for failed node {failed!r}.')
        else:
            seen.add(failed)
            if not topology_known:
                errors.append(f'State {o} lacks the topology needed to determine its surviving nodes, links and arcs.')
    if None not in seen:
        errors.append('The normal operating state is missing.')
    for v in sorted(node_ids - seen):
        errors.append(f'The single-node failure state for node {v} is missing.')
    return errors


def _decimal_parts(value):
    mantissa, _, exponent = str(value).lower().partition('e')
    whole, _, fraction = mantissa.partition('.')
    return int(whole + fraction), int(exponent or '0') - len(fraction)


def _primitives(data):
    arcs = []
    for link in data['network_topology']:
        u, v = link['link_endpoints']
        arcs.extend(((u, v), (v, u)))
    demands = [tuple(record['demand_endpoints']) for record in data['traffic_data']]
    volumes = [_decimal_parts(record['demand_volumes']) for record in data['traffic_data']]
    menus = [[_decimal_parts(c) for c in data['capacity_options'][e]] for e in range(len(arcs) // 2)]
    exponent = min([0] + [p for _, p in volumes] + [p for row in menus for _, p in row])
    rates = [m * 10 ** (p - exponent) for m, p in volumes]
    capacities = [[m * 10 ** (p - exponent) for m, p in row] for row in menus]
    return arcs, demands, rates, capacities


def _graph(n, arcs, weights, failed):
    outgoing = [[] for _ in range(n)]
    for a, (u, v) in enumerate(arcs):
        if weights[a] is not None and u != failed and v != failed:
            outgoing[u].append((v, a))
    return outgoing


def _shortest(outgoing, weights, source):
    distance = [math.inf] * len(outgoing)
    ways = [0] * len(outgoing)
    parent = [None] * len(outgoing)
    distance[source] = 0
    ways[source] = 1
    queue = [(0, source)]
    while queue:
        length, u = heapq.heappop(queue)
        if length != distance[u]:
            continue
        for v, a in outgoing[u]:
            candidate = length + weights[a]
            if candidate < distance[v]:
                distance[v] = candidate
                ways[v] = ways[u]
                parent[v] = a
                heapq.heappush(queue, (candidate, v))
            elif candidate == distance[v]:
                ways[v] = min(2, ways[v] + ways[u])
    return distance, ways, parent


def _installation(solution, menus, errors):
    rows = solution.get('capacity_option_selected')
    if not _width(rows, len(menus)):
        errors.setdefault('installation', 'Supply one capacity decision row for every physical link.')
    installed = []
    capacity = []
    for e, menu in enumerate(menus):
        row = _at(rows, e)
        if not _width(row, len(menu)) or not all(_bit(b) for b in row):
            errors.setdefault('installation', f'Link {e} needs one binary decision for each listed option.')
            installed.append(None)
            capacity.append(None)
            continue
        chosen = [k for k, b in enumerate(row) if b]
        installed.append(bool(chosen))
        if len(chosen) > 1:
            errors.setdefault('installation', f'Link {e} selects more than one capacity option.')
            capacity.append(None)
        else:
            capacity.append(menu[chosen[0]] if chosen else 0)
    return installed, capacity


def _read_weights(solution, installed, errors):
    raw = solution.get('routing_weights')
    size = 2 * len(installed)
    if not _width(raw, size):
        errors.setdefault('weights', 'Supply one common routing weight vector with two entries per physical link.')
    weights = [None] * size
    metric_known = True
    for a in range(size):
        value = _at(raw, a)
        live = installed[a // 2]
        if live is None:
            metric_known = False
        elif live:
            if _integer(value) and 1 <= value <= 65535:
                weights[a] = int(value)
            else:
                errors.setdefault('weights', f'Installed arc {a} needs an integer weight from 1 through 65535.')
                metric_known = False
        elif value is not None:
            errors.setdefault('weights', f'Uninstalled arc {a} needs a null routing weight.')
    return weights, metric_known


def _is_path(path, arcs, s, t):
    current = s
    visited = {s}
    for a in path:
        u, v = arcs[a]
        if u != current or v in visited:
            return False
        current = v
        visited.add(v)
    return current == t


def check_solution(data, solution):
    object_errors = check_objects(data)
    if object_errors:
        return object_errors
    if not isinstance(solution, dict):
        return ['Supply the capacity decisions, routing weights and routing paths as a solution object.']
    errors = {}
    arcs, demands, rates, menus = _primitives(data)
    installed, capacity = _installation(solution, menus, errors)
    weights, metric_known = _read_weights(solution, installed, errors)
    states = data['operating_states']
    paths = solution.get('routing_paths')
    if not _width(paths, len(states)):
        errors.setdefault('states', 'Supply a routing row for normal operation and for each single-node failure.')
    normal = states.index(None)
    normal_routes = {}
    n = len(data['nodes'])
    for o in [normal] + [i for i in range(len(states)) if i != normal]:
        failed = states[o]
        row = _at(paths, o)
        limits = _at(data.get('hop_limits'), o)
        if not _width(row, len(demands)):
            errors.setdefault('paths', f'State {o} needs one path entry per demand.')
        outgoing = _graph(n, arcs, weights, failed)
        trees = {}
        load = [0] * len(arcs)
        for d, (s, t) in enumerate(demands):
            route = _at(row, d)
            label = f'State {o}, demand {d}'
            if failed in (s, t):
                if route is not None:
                    errors.setdefault('states', f'{label} has a failed endpoint and needs a null route.')
                continue
            limit = _at(limits, d)
            limit_known = _number(limit) and limit >= 0
            if not limit_known:
                errors.setdefault('hops', f'{label} lacks a valid hop limit in the instance.')
            if not _sequence(route) or any(type(a) is not int or not 0 <= a < len(arcs) for a in route):
                errors.setdefault('paths', f'{label} needs an ordered path of valid directed arc identifiers.')
                if failed is not None:
                    errors.setdefault('states', f'{label} lacks a restoration path for its surviving endpoints.')
                continue
            if limit_known and len(route) > limit:
                errors.setdefault('hops', f'{label} uses {len(route)} hops, exceeding its limit of {limit}.')
            operational = True
            for a in route:
                if installed[a // 2] is False or failed in arcs[a]:
                    operational = False
                    errors.setdefault('states', f'{label} uses unavailable directed arc {a}.')
            connected = _is_path(route, arcs, s, t)
            if not connected:
                errors.setdefault('paths', f'{label} must carry its full demand on one simple directed path from {s} to {t}.')
                if failed is not None:
                    errors.setdefault('states', f'{label} fails to restore its demand on a directed path.')
            for a in set(route):
                if failed not in arcs[a] and installed[a // 2]:
                    load[a] += rates[d]
            original = normal_routes.get(d)
            if original is not None and all(failed not in arcs[a] for a in original) and tuple(route) != original:
                errors.setdefault('states', f'{label} changes a surviving unique shortest normal route.')
            if connected and operational and metric_known:
                if s not in trees:
                    trees[s] = _shortest(outgoing, weights, s)
                distance, ways, _ = trees[s]
                if ways[t] != 1 or sum(weights[a] for a in route) != distance[t]:
                    errors.setdefault('shortest', f'{label} must use the unique shortest operational path under the common weights.')
                elif o == normal:
                    normal_routes[d] = tuple(route)
        for a, total in enumerate(load):
            available = capacity[a // 2]
            if available is not None and total > available:
                errors.setdefault('capacity', f'State {o} exceeds the installed directional capacity on arc {a}.')
    return list(errors.values())


def solution_objective(data, solution):
    rows = solution['capacity_option_selected']
    terms = []
    for e in range(len(data['network_topology'])):
        for k in range(len(data['capacity_options'][e])):
            if rows[e][k] == 1:
                terms.append(data['installation_costs'][e][k])
    return float(math.fsum(terms))


def _construct(data, primitives, weights, rng):
    arcs, demands, rates, menus = primitives
    peak = [0] * len(menus)
    paths = []
    for o, failed in enumerate(data['operating_states']):
        outgoing = _graph(len(data['nodes']), arcs, weights, failed)
        trees = {}
        load = [0] * len(arcs)
        row = [None] * len(demands)
        for d, (s, t) in enumerate(demands):
            if failed in (s, t):
                continue
            if s not in trees:
                trees[s] = _shortest(outgoing, weights, s)
            _, ways, parent = trees[s]
            if ways[t] != 1:
                return None
            path = []
            v = t
            while v != s:
                a = parent[v]
                path.append(a)
                load[a] += rates[d]
                v = arcs[a][0]
            limit = _at(_at(data.get('hop_limits'), o), d)
            if not _number(limit) or len(path) > limit:
                return None
            row[d] = path[::-1]
        paths.append(row)
        for e in range(len(menus)):
            peak[e] = max(peak[e], load[2 * e], load[2 * e + 1])
    selected = []
    for e, menu in enumerate(menus):
        row = [0] * len(menu)
        if weights[2 * e] is not None:
            adequate = [k for k, c in enumerate(menu) if c >= peak[e]]
            if not adequate:
                return None
            row[rng.choice(adequate)] = 1
        selected.append(row)
    return {'capacity_option_selected': selected, 'routing_weights': weights, 'routing_paths': paths}


def _trial_weights(data, primitives, rng, attempt, previous):
    arcs, _, _, menus = primitives
    n = len(data['nodes'])
    mode = attempt % 5
    if mode == 4 and previous:
        base = rng.choice(previous)['routing_weights']
        largest = max((w for w in base if w is not None), default=1)
        scale = rng.randint(1, max(1, min(256, 65535 // (largest + 1))))
        potential = [rng.randrange(scale) for _ in range(n)]
        return [None if w is None else scale * w + potential[v] - potential[u]
                for w, (u, v) in zip(base, arcs)]

    ring = [e for e, link in enumerate(data['network_topology']) if link.get('on_ring') is True]
    pivot = (ring[0] if attempt < 5 else rng.choice(ring)) if ring else None
    protected = set(ring)
    weights = []
    for e, menu in enumerate(menus):
        if not menu:
            pair = [None, None]
        elif mode in (0, 1) and e in protected:
            w = 1 + int(n % 2 == 0 and e == pivot)
            pair = [w, w]
        elif mode == 0:
            pair = [None, None]
        elif mode == 1:
            w = min(65535, n + 2)
            pair = [w, w]
        elif mode == 3 and rng.random() < 0.18:
            pair = [None, None]
        elif mode == 4:
            pair = [rng.randint(1, 32000) for _ in range(2)]
        else:
            jitter = max(1, 15000 // max(1, n))
            pair = [16000 + rng.randrange(jitter) for _ in range(2)]
        weights.extend(pair)
    return weights


def random_solutions(data, seed, count):
    if count <= 0 or check_objects(data):
        return []
    rng = random.Random(seed)
    primitives = _primitives(data)
    results = []
    seen = set()
    for attempt in range(max(50, 10 * count)):
        weights = _trial_weights(data, primitives, rng, attempt, results)
        candidate = _construct(data, primitives, weights, rng)
        if candidate is None:
            continue
        selections = tuple(tuple(row) for row in candidate['capacity_option_selected'])
        signature = (tuple(weights), selections)
        if signature in seen or check_solution(data, candidate):
            continue
        seen.add(signature)
        results.append(candidate)
        if len(results) == count:
            break
    return results
