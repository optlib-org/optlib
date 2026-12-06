import math
import random
import numpy as np

OBJECTIVE_SENSE = 'maximize'


def _sequence(value):
    return isinstance(value, (list, tuple)) or (isinstance(value, np.ndarray) and value.ndim > 0)


def _item(values, index):
    if _sequence(values) and 0 <= index < len(values):
        return values[index]
    return None


def _integer(value):
    return isinstance(value, (int, np.integer)) and not isinstance(value, (bool, np.bool_))


def _finite_number(value):
    return _integer(value) or (isinstance(value, (float, np.floating)) and math.isfinite(value))


def _binary(value):
    return (isinstance(value, (bool, np.bool_)) or _finite_number(value)) and value in (0, 1)


def _decisions(data, solution):
    n = int(data['num_blocks'])
    raw = solution.get('extract_block') if isinstance(solution, dict) else None
    if not _sequence(raw):
        return [None] * n, ['extract_block must be a vector with one decision per block.']
    errors = []
    if len(raw) != n:
        errors.append(f'extract_block has {len(raw)} entries for {n} blocks.')
    bits = [None] * n
    for b in range(min(n, len(raw))):
        if _binary(raw[b]):
            bits[b] = int(raw[b])
        else:
            errors.append(f'Block {b} must have a binary extraction decision.')
    return bits, errors


def _pair(raw, n):
    if not _sequence(raw) or len(raw) != 2:
        return None
    if not all(_integer(i) and 0 <= int(i) < n for i in raw):
        return None
    return int(raw[0]), int(raw[1])


def check_solution(data, solution):
    bits, errors = _decisions(data, solution)
    n = len(bits)
    for i, raw in enumerate(data['precedence_arcs']):
        pair = _pair(raw, n)
        if pair is None:
            errors.append(f'Extraction precedence {i} cannot be checked because its block indices are invalid.')
            continue
        p, b = pair
        if bits[b] == 1 and bits[p] == 0:
            errors.append(f'Block {b} is extracted while its required predecessor {p} remains in place.')
    selected = [b for b in range(n) if bits[b] == 1]
    for r in range(int(data['num_resources'])):
        row = data['resource_use'][r]
        used = sum(int(row[b]) for b in selected)
        capacity = int(data['resource_capacities'][r])
        if used > capacity:
            errors.append(f'Resource {r} uses {used} units and has capacity {capacity}.')
    return errors


def solution_objective(data, solution):
    bits, errors = _decisions(data, solution)
    if errors:
        raise ValueError(' '.join(errors))
    values = data['block_values']
    return float(sum(int(values[b]) for b, selected in enumerate(bits) if selected))


def _coordinate(raw):
    if not _sequence(raw) or len(raw) != 3:
        return None
    if not all(_finite_number(v) and v == int(v) for v in raw):
        return None
    return tuple(int(v) for v in raw)


def _economics_issue(record, value):
    destination = _item(record, 4)
    if not isinstance(destination, str) or destination not in ('plant', 'dump'):
        return 'has no recognized fixed destination.'
    cost = _item(record, 3)
    if not _finite_number(cost) or cost < 0:
        return 'lacks a valid extraction cost for its fixed-destination value.'
    if not _integer(value):
        return 'lacks a signed integer net value for its fixed destination.'
    net = -int(cost) if _integer(cost) else -float(cost)
    if destination == 'plant':
        mineral = _item(record, 2)
        if not _finite_number(mineral) or mineral < 0:
            return 'lacks a valid payable mineral quantity for its plant value.'
        mineral = int(mineral) if _integer(mineral) else float(mineral)
        net = (9 * mineral - 25) + net
    if not _finite_number(net):
        return 'has a nonfinite calculated value at its fixed destination.'
    expected = round(net)
    if int(value) != expected:
        return f'has net value {value}, but its fixed destination {destination} gives {expected}.'
    return None


def _components(n, pairs):
    # Two iterative graph traversals identify every edge on a directed cycle.
    successors = [[] for _ in range(n)]
    predecessors = [[] for _ in range(n)]
    for p, b in pairs:
        successors[p].append(b)
        predecessors[b].append(p)
    seen = set()
    finished = []
    for root in range(n):
        if root in seen:
            continue
        stack = [(root, False)]
        while stack:
            b, exiting = stack.pop()
            if exiting:
                finished.append(b)
            elif b not in seen:
                seen.add(b)
                stack.append((b, True))
                stack.extend((child, False) for child in successors[b] if child not in seen)
    component = [-1] * n
    for root in reversed(finished):
        if component[root] >= 0:
            continue
        component[root] = root
        stack = [root]
        while stack:
            for p in predecessors[stack.pop()]:
                if component[p] < 0:
                    component[p] = root
                    stack.append(p)
    return component


def check_objects(data):
    errors = []
    raw_coords = data.get('block_coordinates')
    n = data.get('num_blocks')
    if not _integer(n) or n < 0:
        errors.append('Mine block numbering lacks a valid num_blocks count.')
        n = len(raw_coords) if _sequence(raw_coords) else 0
    n = int(n)
    coords = [_coordinate(_item(raw_coords, b)) for b in range(n)]
    occupancy = {}
    for point in coords:
        if point is not None:
            occupancy[point] = occupancy.get(point, 0) + 1
    if _sequence(raw_coords):
        for b in range(n, len(raw_coords)):
            errors.append(f'Mine block {b} lies outside the declared block index range.')
    for b, point in enumerate(coords):
        if point is None:
            errors.append(f'Mine block {b} lacks a three-dimensional unit-grid location for its cube.')
        elif occupancy[point] > 1:
            errors.append(f'Mine block {b} shares its cube at {point} with another block.')
        issue = _economics_issue(_item(data.get('block_economics'), b), _item(data.get('block_values'), b))
        if issue:
            errors.append(f'Mine block {b} {issue}')
    arcs = data.get('precedence_arcs')
    if not _sequence(arcs):
        errors.append('Extraction precedences lack a sequence of block pairs.')
        return errors
    pairs = [_pair(raw, n) for raw in arcs]
    component = _components(n, (pair for pair in pairs if pair is not None))
    for i, pair in enumerate(pairs):
        if pair is None:
            errors.append(f'Extraction precedence {i} must identify two existing block indices.')
            continue
        p, b = pair
        label = f'Extraction precedence {i} from block {p} to block {b}'
        if component[p] == component[b]:
            errors.append(f'{label} requires a block to precede itself along a chain.')
            continue
        upper, lower = coords[p], coords[b]
        if upper is None or lower is None or occupancy[upper] != 1 or occupancy[lower] != 1:
            errors.append(f'{label} lacks two identifiable cube locations to check access.')
            continue
        dz = lower[2] - upper[2]
        if dz <= 0:
            errors.append(f'{label} does not place the predecessor above the dependent.')
        elif max(abs(upper[0] - lower[0]), abs(upper[1] - lower[1])) > dz:
            errors.append(f'{label} is outside the reach of the synthetic overlying-block stencil.')
    return errors


def _fits(b, bits, parents, rows, remaining):
    return (all(bits[p] for p in parents[b]) and
            all(int(row[b]) <= remaining[r] for r, row in enumerate(rows)))


def _set_block(b, selected, bits, rows, remaining):
    change = selected - bits[b]
    bits[b] = selected
    for r, row in enumerate(rows):
        remaining[r] -= change * int(row[b])


def _enumerate_plans(order, parents, rows, capacities):
    # Each feasible plan has one increasing subsequence in this topological order.
    bits = [0] * len(parents)
    remaining = capacities.copy()
    yield bits.copy()
    trail = []
    pos = 0
    while True:
        if pos == len(order):
            if not trail:
                return
            last = trail.pop()
            _set_block(order[last], 0, bits, rows, remaining)
            pos = last + 1
        else:
            b = order[pos]
            if _fits(b, bits, parents, rows, remaining):
                trail.append(pos)
                _set_block(b, 1, bits, rows, remaining)
                yield bits.copy()
            pos += 1


def random_solutions(data, seed, count):
    if count <= 0:
        return []
    rng = random.Random(seed)
    n = int(data['num_blocks'])
    resources = range(int(data['num_resources']))
    rows = [data['resource_use'][r] for r in resources]
    capacities = [int(data['resource_capacities'][r]) for r in resources]
    parents = [[] for _ in range(n)]
    children = [[] for _ in range(n)]
    for p, b in data['precedence_arcs']:
        parents[b].append(p)
        children[p].append(b)
    pending = [len(group) for group in parents]
    ready = [b for b in range(n) if pending[b] == 0]
    order = []
    while ready:
        i = rng.randrange(len(ready))
        ready[i], ready[-1] = ready[-1], ready[i]
        b = ready.pop()
        order.append(b)
        for child in children[b]:
            pending[child] -= 1
            if pending[child] == 0:
                ready.append(child)
    results = []
    seen = set()

    def save(bits):
        key = bytes(bits)
        if key in seen:
            return False
        seen.add(key)
        results.append({'extract_block': bits})
        return True

    misses = 0
    while len(results) < count and misses < 4:
        bits = [0] * n
        remaining = capacities.copy()
        probability = 1.0 if not results else rng.random()
        for b in order:
            if rng.random() < probability and _fits(b, bits, parents, rows, remaining):
                _set_block(b, 1, bits, rows, remaining)
        misses = 0 if save(bits) else misses + 1
    if len(results) < count:
        for bits in _enumerate_plans(order, parents, rows, capacities):
            save(bits)
            if len(results) == count:
                break
    return results
