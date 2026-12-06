import math
import random
from collections import deque

import numpy as np


OBJECTIVE_SENSE = 'minimize'


def _sequence(value):
    return isinstance(value, (list, tuple)) or (isinstance(value, np.ndarray) and value.ndim > 0)


def _integer(value):
    return isinstance(value, (int, np.integer)) and not isinstance(value, (bool, np.bool_))


def _real(value):
    if isinstance(value, bool) or not isinstance(value, (int, float, np.integer, np.floating)):
        raise ValueError('Expected a finite real number.')
    try:
        value = float(value)
    except OverflowError:
        raise ValueError('Number exceeds the finite floating-point range.') from None
    if not math.isfinite(value):
        raise ValueError('Expected a finite real number.')
    return value


def _side(data):
    cycles = data.get('cycle_count')
    if not _integer(cycles) or cycles < 1:
        raise ValueError('A positive integer cycle_count is required to determine the grid.')
    return 2 * int(cycles) + 2


def _node(value):
    if _sequence(value) and len(value) == 2 and all(_integer(x) for x in value):
        return int(value[0]), int(value[1])
    return None


def _endpoints(arc):
    if _sequence(arc) and len(arc) == 2:
        return _node(arc[0]), _node(arc[1])
    return None, None


def check_objects(data):
    arcs = data.get('arcs')
    if not _sequence(arcs):
        return ['The grid arc collection is missing or malformed.']
    try:
        side = _side(data)
    except ValueError:
        side = None
    nodes = data.get('nodes')
    declared = {_node(node) for node in nodes} if _sequence(nodes) else set()
    errors = []
    for index, arc in enumerate(arcs, 1):
        tail, head = _endpoints(arc)
        if tail is None or head is None:
            reason = 'both endpoints must have integer row and column coordinates'
        elif side is None:
            reason = 'grid membership cannot be checked without the grid size'
        elif tail not in declared or head not in declared:
            reason = 'both endpoints must belong to the declared nodes'
        elif not all(1 <= x <= side for node in (tail, head) for x in node):
            reason = 'both endpoints must lie inside the square grid'
        elif (head[0] - tail[0], head[1] - tail[1]) not in ((0, 1), (1, 0)):
            reason = 'the head must be one column right or one row above the tail'
        else:
            continue
        errors.append(f'Grid arc {index}: {reason}.')
    return errors


def _grid_arcs(side):
    for row in range(1, side + 1):
        for column in range(1, side + 1):
            tail = (row, column)
            if column < side:
                yield tail, (row, column + 1)
            if row < side:
                yield tail, (row + 1, column)


def _network(data, side):
    cycles = (side - 2) // 2
    size = 2 * side * (side - 1)
    arcs = data.get('arcs')
    if not _sequence(arcs) or len(arcs) != size:
        raise ValueError(f'The full grid requires {size} arcs in SIF order.')
    perimeter_lower = _real(data.get('bound_parameter'))
    corner = {size - 3 * cycles - 8, size - cycles - 3, size - 1, size}
    network = []
    for index, (tail, head) in enumerate(_grid_arcs(side), 1):
        if _endpoints(arcs[index - 1]) != (tail, head):
            raise ValueError(f'Grid arc {index} must run from {tail} to {head} in SIF order.')
        line = tail[0] if tail[0] == head[0] else tail[1]
        perimeter = line == 1 or line == side
        if index in corner:
            lower, upper = 4.0, 5.0
        elif perimeter:
            lower, upper = perimeter_lower, None
        elif index % 3 == 0:
            lower, upper = 0.0, 0.0
        else:
            lower, upper = None, None
        network.append((tail, head, perimeter, lower, upper))
    return network


def _close(a, b):
    return math.isfinite(a) and abs(a - b) <= 1e-6 + 1e-6 * max(abs(a), abs(b))


def _flow_vector(solution, size):
    flows = solution.get('arc_flows') if isinstance(solution, dict) else None
    if not _sequence(flows) or len(flows) != size:
        raise ValueError(f'arc_flows must contain one signed real flow for each of the {size} original arcs.')
    return flows


def check_solution(data, solution):
    try:
        side = _side(data)
        network = _network(data, side)
        flows = _flow_vector(solution, len(network))
    except ValueError as error:
        return [str(error)]
    errors = []
    incident = {(r, c): [] for r in range(1, side + 1) for c in range(1, side + 1)}
    unknown = set()
    for index, (tail, head, perimeter, lower, upper) in enumerate(network, 1):
        try:
            value = _real(flows[index - 1])
        except ValueError:
            errors.append(f'Arc {index} must have a finite real flow.')
            unknown.update((tail, head))
            continue
        incident[tail].append(value)
        incident[head].append(-value)
        if lower is not None and value < lower and not _close(value, lower):
            errors.append(f'Arc {index} has flow {value} below its lower bound {lower}.')
        if upper is not None and value > upper and not _close(value, upper):
            errors.append(f'Arc {index} has flow {value} above its upper bound {upper}.')
    for node, terms in incident.items():
        if node in unknown:
            continue
        try:
            actual = math.fsum(terms)
        except OverflowError:
            actual = 4.0 * math.fsum(x * 0.25 for x in terms)
        required = 10.0 if node == (1, 1) else -10.0 if node == (side, side) else 0.0
        if not _close(actual, required):
            errors.append(f'Node {node} has net outflow {actual}, but requires {required}.')
    return errors


def solution_objective(data, solution):
    side = _side(data)
    size = 2 * side * (side - 1)
    flows = _flow_vector(solution, size)
    costs = data.get('quadratic_costs')
    if not _sequence(costs) or len(costs) != size:
        raise ValueError(f'The objective requires {size} squared-flow coefficients.')
    def terms():
        for cost, flow in zip(costs, flows):
            value = _real(flow)
            yield _real(cost) * value * value
    try:
        return math.fsum(terms())
    except OverflowError:
        return math.inf


def _face(row, column, side):
    # Face zero is the exterior. An interior face is named by its southwest node.
    if 1 <= row < side and 1 <= column < side:
        return 1 + (row - 1) * (side - 1) + column - 1
    return 0


def _face_constraints(network, side):
    edges = [[] for _ in range(1 + (side - 1) ** 2)]
    arc_faces = []
    for tail, head, perimeter, lower, upper in network:
        row, column = tail
        if head[0] == row:
            left = _face(row, column, side)
            right = _face(row - 1, column, side)
        else:
            left = _face(row, column - 1, side)
            right = _face(row, column, side)
        base = 5.0 if perimeter else 0.0
        arc_faces.append((base, left, right))
        # Flow equals base + potential[left] - potential[right].
        # Each bound gives an upper limit on one directed potential difference.
        if upper is not None:
            edges[right].append((left, upper - base))
        if lower is not None:
            edges[left].append((right, base - lower))
    return arc_faces, edges


def _sample_potentials(edges, rng):
    scale = rng.uniform(1.0, 20.0)
    potential = [rng.uniform(-scale, scale) for _ in edges]
    queue = deque(range(len(edges)))
    queued = [True] * len(edges)
    depth = [0] * len(edges)
    while queue:
        origin = queue.popleft()
        queued[origin] = False
        for dest, limit in edges[origin]:
            candidate = potential[origin] + limit
            if candidate >= potential[dest] - 1e-12:
                continue
            potential[dest] = candidate
            depth[dest] = depth[origin] + 1
            if depth[dest] >= len(edges):
                return None
            if not queued[dest]:
                queue.append(dest)
                queued[dest] = True
    return potential


def random_solutions(data, seed, count):
    if count <= 0:
        return []
    side = _side(data)
    network = _network(data, side)
    arc_faces, edges = _face_constraints(network, side)
    rng = random.Random(seed)
    samples = []
    seen = set()
    for _ in range(2 * count + 4):
        potential = _sample_potentials(edges, rng)
        if potential is None:
            break
        flows = tuple(base + (potential[left] - potential[right]) for base, left, right in arc_faces)
        if flows in seen:
            continue
        solution = {'arc_flows': list(flows)}
        if not check_solution(data, solution):
            samples.append(solution)
            seen.add(flows)
            if len(samples) == count:
                break
    return samples
