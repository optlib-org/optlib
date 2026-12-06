import heapq
import math
import random


OBJECTIVE_SENSE = 'minimize'
ABS_TOL = 1e-6
REL_TOL = 1e-6


def _array(value):
    return isinstance(value, (list, tuple))


def _item(values, index):
    if _array(values) and index < len(values):
        return values[index]
    return None


def _integer(value):
    return isinstance(value, int) and not isinstance(value, bool)


def _positive_real(value):
    if _integer(value):
        return value > 0
    return isinstance(value, float) and math.isfinite(value) and value > 0


def _within(a, b):
    return abs(a - b) <= ABS_TOL + REL_TOL * max(abs(a), abs(b))


def _solver_integer(value):
    if isinstance(value, int):
        return int(value)
    if not isinstance(value, float) or not math.isfinite(value):
        return None
    nearest = round(value)
    return nearest if _within(value, nearest) else None


def _valid_pair(pair, n):
    return (_array(pair) and len(pair) == 2 and n is not None
            and all(_integer(v) and 1 <= v <= n for v in pair)
            and pair[0] != pair[1])


def _reachable(adjacency, origin):
    seen = {origin}
    stack = [origin]
    while stack:
        u = stack.pop()
        for v in adjacency.get(u, ()):
            if v not in seen:
                seen.add(v)
                stack.append(v)
    return seen


def _table_extent(data, count_key, fields, label, errors):
    count = data.get(count_key)
    valid_count = _integer(count) and count >= 0
    if not valid_count:
        errors.append(f'{label} count {count_key} must be a nonnegative integer.')
    extent = count if valid_count else 0
    for field in fields:
        values = data.get(field)
        if not _array(values):
            errors.append(f'{label} field {field} must be an array.')
        else:
            extent = max(extent, len(values))
            if valid_count and len(values) != count:
                errors.append(f'{label} field {field} has {len(values)} entries for {count} declared objects.')
    return extent


def check_objects(data):
    if not isinstance(data, dict):
        return ['The optical network and its demands require a data mapping.']
    errors = []
    n = data.get('num_nodes')
    if not _integer(n) or n < 1:
        errors.append('Optical network connectivity requires a positive integer num_nodes.')
        n = None
    edge_count = _table_extent(data, 'num_edges', ('edge_endpoints', 'edge_length_km'), 'Physical edge', errors)
    demand_count = _table_extent(data, 'num_demands', ('demand_endpoints', 'requested_slots', 'transmission_reach_km'), 'Traffic demand', errors)
    adjacency = {}
    declared_edges = data.get('num_edges')
    for e in range(edge_count):
        pair = _item(data.get('edge_endpoints'), e)
        if not _valid_pair(pair, n):
            errors.append(f'Optical network edge {e + 1} must join two distinct declared nodes.')
        elif _integer(declared_edges) and e < declared_edges:
            u, v = pair
            adjacency.setdefault(u, []).append(v)
            adjacency.setdefault(v, []).append(u)
        if not _positive_real(_item(data.get('edge_length_km'), e)):
            errors.append(f'Physical edge {e + 1} requires a positive finite length in kilometers.')
    if n is not None and len(_reachable(adjacency, 1)) != n:
        errors.append('The declared physical edges do not connect all nodes of the optical network.')
    for k in range(demand_count):
        if not _valid_pair(_item(data.get('demand_endpoints'), k), n):
            errors.append(f'Traffic demand {k + 1} requires distinct origin and destination nodes in the network.')
        width = _item(data.get('requested_slots'), k)
        if not _integer(width) or width < 1:
            errors.append(f'Traffic demand {k + 1} requires a positive integer number of slots.')
        if not _positive_real(_item(data.get('transmission_reach_km'), k)):
            errors.append(f'Traffic demand {k + 1} requires a positive finite transmission reach in kilometers.')
    return errors


def _input_errors(data):
    errors = check_objects(data)
    if isinstance(data, dict):
        slots = data.get('num_slots')
        if not _integer(slots) or slots < 0:
            errors.append('The spectrum requires a nonnegative integer num_slots.')
    return errors


def _is_path(edges, selected, origin, destination):
    adjacency = {}
    for e in selected:
        u, v = edges[e]
        adjacency.setdefault(u, []).append(v)
        adjacency.setdefault(v, []).append(u)
    if len(adjacency.get(origin, ())) != 1 or len(adjacency.get(destination, ())) != 1:
        return False
    if any(len(neighbors) != 2 for v, neighbors in adjacency.items() if v not in (origin, destination)):
        return False
    return len(_reachable(adjacency, origin)) == len(adjacency)


def check_solution(data, solution):
    errors = _input_errors(data)
    if errors:
        return errors
    if not isinstance(solution, dict):
        return ['The solution must contain route_edges and first_slot arrays.']
    m = data['num_edges']
    demands = data['num_demands']
    slots = data['num_slots']
    routes = solution.get('route_edges')
    starts = solution.get('first_slot')
    for name, values in (('route_edges', routes), ('first_slot', starts)):
        if not _array(values) or len(values) != demands:
            errors.append(f'{name} must have exactly {demands} demand entries.')
    occupied = [[] for _ in range(m)]
    for k in range(demands):
        start = _solver_integer(_item(starts, k))
        end = None
        if start is None:
            errors.append(f'Demand {k + 1} requires an integer first slot.')
        else:
            end = start + data['requested_slots'][k] - 1
            if start < 1 or end > slots:
                errors.append(f'Demand {k + 1} has channel [{start}, {end}] outside slots 1 through {slots}.')
        row = _item(routes, k)
        if not _array(row) or len(row) != m:
            errors.append(f'Demand {k + 1} requires one route indicator for each of the {m} physical edges.')
            continue
        selected = []
        complete = True
        for e, value in enumerate(row):
            bit = _solver_integer(value)
            if bit not in (0, 1):
                errors.append(f'Demand {k + 1}, edge {e + 1} requires a binary route indicator.')
                complete = False
            elif bit == 1:
                selected.append(e)
                if end is not None and max(start, 1) <= min(end, slots):
                    occupied[e].append((max(start, 1), min(end, slots), k + 1))
        if complete and not _is_path(data['edge_endpoints'], selected, *data['demand_endpoints'][k]):
            errors.append(f'The selected edges of demand {k + 1} must form exactly one simple origin-to-destination path.')
        length = math.fsum(data['edge_length_km'][e] for e in selected)
        reach = data['transmission_reach_km'][k]
        if length > reach and not _within(length, reach):
            errors.append(f'Demand {k + 1} uses {length:g} km, exceeding its reach of {reach:g} km.')
    for e, blocks in enumerate(occupied, 1):
        active = []
        for start, end, demand in sorted(blocks):
            active = [(last, other) for last, other in active if last >= start]
            for last, other in active:
                errors.append(f'Edge {e} assigns slots {start} through {min(last, end)} to both demand {other} and demand {demand}.')
            active.append((end, demand))
    return errors


def solution_objective(data, solution):
    peak = 0
    for k in range(data['num_demands']):
        start = _solver_integer(solution['first_slot'][k])
        if start is None:
            raise ValueError(f'Demand {k + 1} requires an integer first slot to evaluate O3.')
        peak = max(peak, start + data['requested_slots'][k] - 1)
    return float(peak)


def _shortest_path(adjacency, costs, origin, destination, blocked):
    # Search from the destination so equal distances can use the first outgoing fiber.
    distance = {destination: 0}
    onward = {}
    queue = [(0, destination)]
    settled = set()
    while queue:
        length, v = heapq.heappop(queue)
        if v in settled:
            continue
        settled.add(v)
        if v == origin:
            path = []
            while v != destination:
                edge, v = onward[v]
                path.append(edge)
            return path
        for e, u in adjacency[v]:
            if e in blocked or u in settled:
                continue
            candidate = length + costs[e]
            previous = distance.get(u, math.inf)
            if candidate < previous:
                distance[u] = candidate
                onward[u] = (e, v)
                heapq.heappush(queue, (candidate, u))
            elif candidate == previous and u in onward and e < onward[u][0]:
                onward[u] = (e, v)
    return None


def _fits_reach(path, lengths, reach):
    if path is None:
        return False
    length = math.fsum(lengths[e] for e in path)
    return length <= reach or _within(length, reach)


def _free_starts(path, occupied, width, slots):
    # A gap [left, right] contains every channel start from left to right-width+1.
    intervals = sorted(block for e in path for block in occupied[e])
    left = 1
    ranges = []
    for start, end in intervals:
        if start - left >= width:
            ranges.append((left, start - width))
        left = max(left, end + 1)
    if left + width - 1 <= slots:
        ranges.append((left, slots - width + 1))
    return ranges


def _place(data, adjacency, occupied, k, costs, rng, varied, compact):
    origin, dest = data['demand_endpoints'][k]
    lengths = data['edge_length_km']
    reach = data['transmission_reach_km'][k]
    width = data['requested_slots'][k]
    slots = data['num_slots']
    for weights in (costs, lengths) if costs is not lengths else (lengths,):
        path = _shortest_path(adjacency, weights, origin, dest, ())
        if _fits_reach(path, lengths, reach):
            ranges = _free_starts(path, occupied, width, slots)
            if ranges:
                if compact:
                    return path, ranges[0][0]
                left, right = rng.choice(ranges)
                return path, rng.randint(left, right)
    # The allowed-edge graph can gain a fiber only just after an occupied block ends.
    starts = {1}
    for blocks in occupied:
        starts.update(end + 1 for _, end in blocks if end + width <= slots)
    candidates = sorted(starts)
    if varied:
        rng.shuffle(candidates)
    for start in candidates:
        end = start + width - 1
        blocked = {e for e, blocks in enumerate(occupied) if any(a <= end and start <= b for a, b in blocks)}
        path = _shortest_path(adjacency, lengths, origin, dest, blocked)
        if _fits_reach(path, lengths, reach):
            return path, start
    return None


def random_solutions(data, seed, count):
    if count <= 0 or _input_errors(data):
        return []
    demands = data['num_demands']
    if demands == 0:
        return [{'route_edges': [], 'first_slot': []}]
    widths = data['requested_slots']
    if max(widths) > data['num_slots']:
        return []
    rng = random.Random(seed)
    adjacency = [[] for _ in range(data['num_nodes'] + 1)]
    for e, (u, v) in enumerate(data['edge_endpoints']):
        adjacency[u].append((e, v))
        adjacency[v].append((e, u))
    results = []
    seen = set()
    stalled = 0
    attempt = 0
    while len(results) < count and stalled < 48:
        varied = attempt > 0
        order = list(range(demands))
        lengths = data['edge_length_km']
        costs = lengths
        compact = True
        if varied:
            rng.shuffle(order)
            if rng.random() < 0.4:
                order.sort(key=lambda k: -widths[k])
            if rng.random() < 0.8:
                costs = [length * rng.uniform(0.25, 2.0) for length in lengths]
            compact = rng.random() < 0.5
        occupied = [[] for _ in range(data['num_edges'])]
        routes = [None] * demands
        starts = [None] * demands
        stalled += 1
        attempt += 1
        for k in order:
            placement = _place(data, adjacency, occupied, k, costs, rng, varied, compact)
            if placement is None:
                break
            path, start = placement
            row = [0] * data['num_edges']
            for e in path:
                row[e] = 1
                occupied[e].append((start, start + widths[k] - 1))
            routes[k] = row
            starts[k] = start
        else:
            candidate = {'route_edges': routes, 'first_slot': starts}
            key = (tuple(map(tuple, routes)), tuple(starts))
            if key not in seen and not check_solution(data, candidate):
                seen.add(key)
                results.append(candidate)
                stalled = 0
    return results
