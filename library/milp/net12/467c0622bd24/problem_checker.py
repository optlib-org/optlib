import math
import random


OBJECTIVE_SENSE = 'minimize'


def _sequence(value):
    return isinstance(value, (list, tuple))


def _count(value):
    return type(value) is int and value >= 0


def _number(value):
    return isinstance(value, int) or (isinstance(value, float) and math.isfinite(value))


def _node(value, n):
    return _count(n) and type(value) is int and 0 <= value < n


def check_objects(data):
    errors = []
    n = data.get('num_nodes')
    if not _count(n):
        errors.append('num_nodes must specify a nonnegative integer number of nodes.')
    for field, count_field, width in (('edges', 'num_edges', 2), ('traffic_matrix', 'num_demands', 3)):
        rows = data.get(field)
        count = data.get(count_field)
        if not _count(count):
            errors.append(f'{count_field} must specify a nonnegative integer count.')
        if not _sequence(rows):
            errors.append(f'{field} must contain the object rows.')
            rows = []
        if _count(count) and len(rows) != count:
            errors.append(f'{field} contains {len(rows)} rows but {count_field} is {count}.')
            for index in range(len(rows), count):
                errors.append(f'{field}[{index}] is missing its defining attributes.')
        for index, row in enumerate(rows):
            name = f'{field}[{index}]'
            if not _sequence(row) or len(row) != width:
                errors.append(f'{name} must contain exactly {width} entries.')
                continue
            u, v = row[:2]
            if not _node(u, n) or not _node(v, n):
                errors.append(f'{name} has an endpoint outside the declared network nodes or without an integer node identifier.')
            elif field == 'edges' and u == v:
                errors.append(f'{name} must join distinct nodes to induce two opposite arcs.')
            if field == 'traffic_matrix':
                volume = row[2]
                if isinstance(volume, bool) or not _number(volume) or volume < 0:
                    errors.append(f'{name} must specify a finite nonnegative requested traffic volume.')
    return errors


def _values(row, size, label, binary, errors):
    if not _sequence(row) or len(row) != size:
        errors.append(f'{label} must have {size} entries.')
        return None
    values = []
    for index, value in enumerate(row):
        if binary:
            valid = _number(value) and value in (0, 1)
        else:
            valid = _number(value) and value >= 0 and value == int(value)
        if valid:
            values.append(int(value))
        else:
            domain = 'binary' if binary else 'a nonnegative integer'
            errors.append(f'{label}[{index}] must be {domain}.')
            values.append(None)
    return values


def _route_rows(solution, field, q_count, arc_count, errors):
    rows = solution.get(field)
    if not _sequence(rows) or len(rows) != q_count:
        errors.append(f'{field} must contain one arc vector for each of the {q_count} demands.')
        if not _sequence(rows):
            rows = []
    routes = []
    for q in range(q_count):
        if q >= len(rows):
            routes.append(None)
            continue
        bits = _values(rows[q], arc_count, f'{field}[{q}]', True, errors)
        if bits is None or None in bits:
            routes.append(None)
        else:
            routes.append([a for a, bit in enumerate(bits) if bit])
    return routes


def _is_path(edges, route, source, target):
    successor = {}
    for a in route:
        u, v = edges[a // 2]
        if a % 2:
            u, v = v, u
        if u in successor:
            return False
        successor[u] = v
    visited = set()
    node = source
    while node != target:
        if node in visited or node not in successor:
            return False
        visited.add(node)
        node = successor[node]
    return len(visited) == len(route)


def _bounds(data):
    traffic = data['traffic_matrix']
    excluding = [sum(d for _, t, d in traffic if t != i) for i in range(data['num_nodes'])]
    return [max(excluding[i], excluding[j]) for i, j in data['edges']]


def _loads(data, working, backup):
    arc_count = 2 * data['num_edges']
    nominal = [0] * arc_count
    reserve = [{} for _ in range(arc_count)]
    for q, (_, _, volume) in enumerate(data['traffic_matrix']):
        if working[q] is None:
            continue
        failures = {a // 2 for a in working[q]}
        for a in working[q]:
            nominal[a] += volume
        if backup[q] is None:
            continue
        for a in backup[q]:
            scenarios = reserve[a]
            for failed in failures:
                if failed != a // 2:
                    scenarios[failed] = scenarios.get(failed, 0) + volume
    return [base + max(scenarios.values(), default=0) for base, scenarios in zip(nominal, reserve)]


def check_solution(data, solution):
    errors = check_objects(data)
    unit = data.get('traffic_per_capacity_unit')
    if isinstance(unit, bool) or not _number(unit) or unit <= 0:
        errors.append('traffic_per_capacity_unit must provide a positive finite capacity.')
    if errors:
        return errors
    if not isinstance(solution, dict):
        return ['The solution must provide the four decision fields.']
    m, q_count = data['num_edges'], data['num_demands']
    installed = _values(solution.get('link_installed'), m, 'link_installed', True, errors)
    units = _values(solution.get('installed_capacity_units'), m, 'installed_capacity_units', False, errors)
    working = _route_rows(solution, 'working_path', q_count, 2 * m, errors)
    backup = _route_rows(solution, 'backup_path', q_count, 2 * m, errors)
    for q, (source, target, _) in enumerate(data['traffic_matrix']):
        used = set()
        overlaps = set()
        for name, route in (('working_path', working[q]), ('backup_path', backup[q])):
            if route is None:
                continue
            if not _is_path(data['edges'], route, source, target):
                errors.append(f'{name}[{q}] must select exactly one unsplit path from {source} to {target}, with every selected arc on that path.')
            for a in route:
                e = a // 2
                if e in used:
                    overlaps.add(e)
                used.add(e)
        for e in sorted(overlaps):
            errors.append(f'Demand {q} traverses physical link {e} more than once across its working and backup paths.')
        if installed is not None:
            for e in sorted(used):
                if installed[e] == 0:
                    errors.append(f'Demand {q} traverses uninstalled link {e}.')
    limits = _bounds(data)
    loads = _loads(data, working, backup)
    for e in range(m):
        if units is None or units[e] is None:
            continue
        if installed is not None and installed[e] is not None:
            limit = limits[e] * installed[e]
            if units[e] > limit:
                errors.append(f'Link {e} has {units[e]} modules and its installation bound is {limit}.')
        for a in (2 * e, 2 * e + 1):
            if loads[a] > unit * units[e]:
                errors.append(f'Arc {a} needs {loads[a]} traffic units for working traffic and simultaneous protection, but link {e} supplies {unit * units[e]}.')
    return errors


def solution_objective(data, solution):
    total = sum(data['deployment_costs'][e] * solution['link_installed'][e] + data['capacity_costs'][e] * solution['installed_capacity_units'][e] for e in range(data['num_edges']))
    return float(total)


def _find_path(adjacency, source, target, allowed):
    if source == target:
        return []
    parent = {source: None}
    stack = [(source, iter(adjacency[source]))]
    while stack:
        u, neighbors = stack[-1]
        item = next(neighbors, None)
        if item is None:
            stack.pop()
            continue
        v, a = item
        if v in parent or a not in allowed:
            continue
        parent[v] = (u, a)
        if v == target:
            path = []
            while v != source:
                v, a = parent[v]
                path.append(a)
            path.reverse()
            return path
        stack.append((v, iter(adjacency[v])))
    return None


def _path_pair(adjacency, source, target, arcs, rng):
    for neighbors in adjacency:
        rng.shuffle(neighbors)
    first = _find_path(adjacency, source, target, arcs)
    if first is None:
        return None
    # A reverse traversal in the second augmentation cancels the first traversal.
    second = _find_path(adjacency, source, target, arcs.difference(first))
    if second is None:
        return None
    flow = set(first)
    for a in second:
        reverse = a ^ 1
        if reverse in flow:
            flow.remove(reverse)
        else:
            flow.add(a)
    working = _find_path(adjacency, source, target, flow)
    backup = _find_path(adjacency, source, target, flow.difference(working))
    if rng.randrange(2):
        return backup, working
    return working, backup


def _matrix(routes, arc_count):
    matrix = []
    for route in routes:
        row = [0] * arc_count
        for a in route:
            row[a] = 1
        matrix.append(row)
    return matrix


def random_solutions(data, seed, count):
    if count <= 0 or check_objects(data):
        return []
    rng = random.Random(seed)
    m = data['num_edges']
    unit = data['traffic_per_capacity_unit']
    if isinstance(unit, bool) or not _number(unit) or unit <= 0:
        return []
    adjacency = [[] for _ in range(data['num_nodes'])]
    for e, (u, v) in enumerate(data['edges']):
        adjacency[u].append((v, 2 * e))
        adjacency[v].append((u, 2 * e + 1))
    arcs = set(range(2 * m))
    limits = _bounds(data)
    results = []
    seen = set()
    for attempt in range(max(32, 12 * count)):
        working, backup = [], []
        used = set()
        for source, target, _ in data['traffic_matrix']:
            pair = _path_pair(adjacency, source, target, arcs, rng)
            if pair is None:
                return results
            w, b = pair
            working.append(w)
            backup.append(b)
            used.update(a // 2 for a in w + b)
        loads = _loads(data, working, backup)
        installed, units = [], []
        for e, bound in enumerate(limits):
            peak = max(loads[2 * e], loads[2 * e + 1])
            if isinstance(peak, int) and isinstance(unit, int):
                minimum = -(-peak // unit)
            else:
                minimum = math.ceil(peak / unit)
            maximum = math.floor(bound)
            if minimum > maximum:
                break
            deploy = e in used or (attempt > 0 and rng.randrange(4) == 0)
            amount = minimum
            if deploy and attempt > 0 and rng.randrange(3) == 0:
                amount = rng.randint(minimum, maximum)
            installed.append(int(deploy))
            units.append(amount)
        if len(units) != m:
            continue
        key = (tuple(installed), tuple(units), tuple(map(tuple, working)), tuple(map(tuple, backup)))
        if key in seen:
            continue
        candidate = {'link_installed': installed, 'installed_capacity_units': units, 'working_path': _matrix(working, 2 * m), 'backup_path': _matrix(backup, 2 * m)}
        if not check_solution(data, candidate):
            seen.add(key)
            results.append(candidate)
            if len(results) == count:
                break
    return results
