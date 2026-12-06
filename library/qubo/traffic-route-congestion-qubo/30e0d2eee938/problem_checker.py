import math
import random


OBJECTIVE_SENSE = 'minimize'


def _sequence(value):
    return isinstance(value, (list, tuple))


def _count(value):
    return type(value) is int and value >= 0


def _valid_id(value, size):
    return _count(size) and type(value) is int and 0 <= value < size


def _item(values, index):
    if _sequence(values) and 0 <= index < len(values):
        return values[index]
    return None


def _near(value, target):
    return abs(value - target) <= 1e-6 + 1e-6 * max(abs(value), abs(target))


def _bit(value):
    if not isinstance(value, (int, float)) or not -1 <= value <= 2:
        return None
    for target in (0, 1):
        if _near(value, target):
            return target
    return None


def _read_point(data, solution, require_assignment):
    errors = []
    point = []
    n = data.get('num_cars')
    proposals = data.get('candidate_routes')
    if not _count(n) or not _sequence(proposals) or len(proposals) != n:
        return [], ['The proposal rows must match the declared number of cars.']
    rows = solution.get('route_selected') if isinstance(solution, dict) else None
    if not _sequence(rows):
        return [], ['The solution must supply a route_selected array.']
    if len(rows) != n:
        errors.append(f'route_selected has {len(rows)} car rows and requires {n}.')
    for i in range(n):
        routes = proposals[i]
        if not _sequence(routes) or not 1 <= len(routes) <= 3:
            errors.append(f'Car {i} must have one to three proposals.')
            continue
        row = _item(rows, i)
        if not _sequence(row) or len(row) != len(routes):
            errors.append(f'Car {i} requires one binary entry for each of its {len(routes)} proposals.')
            continue
        bits = [_bit(value) for value in row]
        point.append(bits)
        for j, bit in enumerate(bits):
            if bit is None:
                errors.append(f'Car {i} proposal {j} has a nonbinary selection.')
        if len(bits) == 1 and bits[0] != 1:
            errors.append(f'Car {i} must keep its sole proposed route.')
        elif require_assignment and None not in bits and not _near(math.fsum(row), 1):
            errors.append(f'Car {i} must select exactly one proposed route.')
    return point, errors


def check_solution(data, solution):
    return _read_point(data, solution, require_assignment=False)[1]


def check_assignment(data, solution):
    return _read_point(data, solution, require_assignment=True)[1]


def solution_objective(data, solution):
    point, errors = _read_point(data, solution, require_assignment=False)
    if errors:
        raise ValueError(' '.join(errors))
    segment_count = data['num_segments']
    if not _count(segment_count):
        raise ValueError('num_segments must be a nonnegative integer.')
    loads = [0] * segment_count
    weight = 0
    penalty = 0
    for i, bits in enumerate(point):
        appearances = 0
        for j, bit in enumerate(bits):
            route = data['candidate_routes'][i][j]
            if not _sequence(route) or any(not _valid_id(s, segment_count) for s in route):
                raise ValueError(f'Car {i} proposal {j} requires a list of valid segment IDs.')
            members = set(route)
            appearances += len(members)
            if bit:
                for s in members:
                    loads[s] += 1
        weight = max(weight, appearances)
        penalty += (sum(bits) - 1) ** 2
    return float(sum(load * load for load in loads) + weight * penalty)


def random_solutions(data, seed, count):
    if count <= 0:
        return []
    proposals = data['candidate_routes']
    if len(proposals) != data['num_cars']:
        raise ValueError('The proposal rows must match the declared number of cars.')
    widths = [len(routes) for routes in proposals]
    if any(width < 1 or width > 3 for width in widths):
        raise ValueError('Each car requires one to three proposals.')
    total = math.prod(widths)
    rng = random.Random(seed)
    selected = set()
    ranks = []
    for upper in range(total - min(count, total), total):
        rank = rng.randrange(upper + 1)
        if rank in selected:
            rank = upper
        selected.add(rank)
        ranks.append(rank)
    rng.shuffle(ranks)
    result = []
    for rank in ranks:
        rows = []
        for width in widths:
            rank, choice = divmod(rank, width)
            rows.append([int(j == choice) for j in range(width)])
        result.append({'route_selected': rows})
    return result


def _route_errors(i, j, route, source, destination, node_count, edges):
    label = f'Car {i} proposal {j}'
    errors = []
    if not _sequence(route):
        errors.append(f'{label} lacks an ordered list of segments from source to destination.')
        if j > 0:
            errors.append(f'{label} lacks the traversal needed to check for repeated nodes.')
        return errors
    endpoints_known = _valid_id(source, node_count) and _valid_id(destination, node_count)
    if not route:
        if not endpoints_known or source != destination:
            errors.append(f'{label} has an empty traversal that cannot establish the required endpoints.')
        elif j > 0:
            return []
        if j > 0 and not endpoints_known:
            errors.append(f'{label} lacks the endpoint data for its zero-segment node visit.')
        return errors
    if any(not _valid_id(s, len(edges)) or edges[s] is None for s in route):
        errors.append(f'{label} references a missing or invalid road segment, so its directed traversal cannot be checked.')
        if j > 0:
            errors.append(f'{label} lacks the segment endpoints needed to check for repeated nodes.')
        return errors
    start = edges[route[0]][0]
    previous = start
    connected = True
    repeated = False
    visited = {start}
    for s in route:
        tail, head = edges[s]
        if tail != previous:
            connected = False
            repeated |= tail in visited
            visited.add(tail)
        repeated |= head in visited
        visited.add(head)
        previous = head
    if not endpoints_known or start != source or previous != destination or not connected:
        errors.append(f'{label} must form a connected directed traversal from the car source to its destination.')
    if j > 0 and repeated:
        errors.append(f'{label} revisits a node on an alternative route.')
    return errors


def check_objects(data):
    errors = []
    n = data.get('num_cars')
    m = data.get('num_segments')
    node_count = data.get('num_nodes')
    for name, value in [('num_cars', n), ('num_segments', m), ('num_nodes', node_count)]:
        if not _count(value):
            errors.append(f'{name} must specify a nonnegative integer count.')
    roads = data.get('road_segments')
    proposals = data.get('candidate_routes')
    sources = data.get('car_sources')
    destinations = data.get('car_destinations')
    for name, values, expected in [('road_segments', roads, m), ('candidate_routes', proposals, n), ('car_sources', sources, n), ('car_destinations', destinations, n)]:
        if not _sequence(values) or (_count(expected) and len(values) != expected):
            errors.append(f'{name} must contain one indexed entry per declared entity.')
    road_rows = roads if _sequence(roads) else ()
    edges = [None] * (m if _count(m) else 0)
    for s in range(max(len(road_rows), len(edges))):
        edge = _item(road_rows, s)
        if not _valid_id(s, m):
            errors.append(f'Road segment {s} has no declared segment ID.')
        if not _sequence(edge) or len(edge) != 2 or not all(_valid_id(v, node_count) for v in edge):
            errors.append(f'Road segment {s} requires a tail and head in the declared node range.')
        elif _valid_id(s, m):
            edges[s] = edge
    car_rows = proposals if _sequence(proposals) else ()
    for i in range(max(n if _count(n) else 0, len(car_rows))):
        routes = _item(car_rows, i)
        if not _valid_id(i, n):
            errors.append(f'Proposal row {i} has no declared car.')
        if not _sequence(routes) or not 1 <= len(routes) <= 3:
            errors.append(f'Car {i} requires its current route and at most two alternatives.')
        if _sequence(routes):
            for j, route in enumerate(routes):
                errors.extend(_route_errors(i, j, route, _item(sources, i), _item(destinations, i), node_count, edges))
    return errors
