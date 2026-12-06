import math
import random

OBJECTIVE_SENSE = 'minimize'


def _read(data):
    groups = []
    nodes = set()
    arcs = {}
    schema_errors = []
    object_errors = []
    count = data.get('swath_count')
    ids = data.get('swath_ids')
    if type(count) is not int or count < 0:
        schema_errors.append('swath_count must be a nonnegative integer.')
    if not isinstance(ids, (list, tuple)):
        schema_errors.append('swath_ids must list the base and the imaging swaths.')
        ids = []
    if not ids or ids[0] != 's0':
        schema_errors.append('The first swath identifier must be the base s0.')
    group_set = set()
    for i, swath in enumerate(ids):
        if not isinstance(swath, str) or not swath:
            schema_errors.append(f'swath_ids[{i}] lacks a valid identifier.')
        elif swath in group_set:
            schema_errors.append(f'Swath identifier {swath!r} occurs more than once.')
        else:
            groups.append(swath)
            group_set.add(swath)
    if type(count) is int and len(group_set - {'s0'}) != count:
        schema_errors.append('The number of distinct imaging swaths differs from swath_count.')

    expected = set()
    for swath in groups:
        labels = ('n1',) if swath == 's0' else ('n1', 'n2', 'n3', 'n4')
        expected.update((swath, label) for label in labels)
    records = data.get('valid_nodes')
    if not isinstance(records, (list, tuple)):
        object_errors.append('valid_nodes must list the swath nodes.')
        records = []
    for i, record in enumerate(records):
        if not isinstance(record, (list, tuple)) or len(record) != 2 or not all(isinstance(v, str) for v in record):
            object_errors.append(f'valid_nodes[{i}] must identify a swath and a node.')
            continue
        node = tuple(record)
        if node[0] not in group_set:
            object_errors.append(f'Swath node {node!r} belongs to an unknown swath.')
        elif node not in expected:
            object_errors.append(f'Swath node {node!r} has a node identifier unavailable at that swath.')
        elif node in nodes:
            object_errors.append(f'Swath node {node!r} occurs more than once.')
        else:
            nodes.add(node)
    for node in sorted(expected - nodes):
        object_errors.append(f'Required swath node {node!r} is missing.')

    lengths = data.get('arc_lengths')
    if not isinstance(lengths, dict):
        object_errors.append('arc_lengths must map ordered arc keys to lengths.')
        lengths = {}
    for key, length in lengths.items():
        if type(length) not in (int, float) or (type(length) is float and not math.isfinite(length)):
            object_errors.append(f'Directed arc {key!r} lacks a finite numeric length.')
            continue
        if length == 0:
            continue
        parts = key.split('|') if isinstance(key, str) else []
        if len(parts) != 4:
            object_errors.append(f'Directed arc {key!r} must identify an ordered origin and destination.')
            continue
        origin, dest = tuple(parts[:2]), tuple(parts[2:])
        if origin not in nodes:
            object_errors.append(f'Directed arc {key!r} has an invalid origin {origin!r}.')
        if dest not in nodes:
            object_errors.append(f'Directed arc {key!r} has an invalid destination {dest!r}.')
        if origin in nodes and dest in nodes:
            arcs[key] = (origin, dest, length)
    return groups, nodes, arcs, schema_errors, object_errors


def check_objects(data):
    _, _, _, schema_errors, object_errors = _read(data)
    return schema_errors + object_errors


def check_solution(data, solution):
    groups, nodes, arcs, errors, _ = _read(data)
    if not isinstance(solution, dict) or not isinstance(solution.get('selected_arcs'), dict):
        return errors + ['selected_arcs must be a binary mapping on the available arcs.']
    decisions = solution['selected_arcs']
    entries = dict.fromkeys(groups, 0)
    balance = dict.fromkeys(nodes, 0)
    outgoing = {}
    selected_count = 0
    for key in decisions:
        if key not in arcs:
            errors.append(f'Decision {key!r} is outside the available directed arc set.')
    for key, (origin, dest, _) in arcs.items():
        if key not in decisions:
            errors.append(f'Available arc {key!r} lacks a binary decision.')
            continue
        value = decisions[key]
        if not isinstance(value, (int, float)) or value not in (0, 1):
            errors.append(f'Decision for arc {key!r} must equal zero or one.')
            continue
        if value == 1:
            selected_count += 1
            entries[dest[0]] += 1
            balance[dest] += 1
            balance[origin] -= 1
            outgoing.setdefault(origin, []).append(dest)
    for swath, degree in entries.items():
        if degree != 1:
            errors.append(f'Swath {swath!r} has {degree} entering arcs. It requires exactly one.')
    for node in sorted(nodes):
        if balance[node] != 0:
            errors.append(f'Swath node {node!r} has incoming flow minus outgoing flow of {balance[node]}. It requires zero.')

    base = ('s0', 'n1')
    current = base
    visited = set()
    while current[0] not in visited:
        successors = outgoing.get(current, ())
        if len(successors) != 1:
            break
        visited.add(current[0])
        current = successors[0]
    if not visited or current != base or visited != set(groups) or selected_count != len(visited):
        errors.append('The selected arcs must form one closed tour through the base and every imaging swath exactly once.')
    return errors


def solution_objective(data, solution):
    decisions = solution['selected_arcs']
    return math.fsum(length for key, length in data['arc_lengths'].items() if length != 0 and decisions.get(key) == 1)


def _extensions(groups, arcs, prefix, rng):
    # A partial tour consists of disjoint directed paths, including isolated swaths.
    successor = {}
    predecessor = {}
    chosen_node = {}
    for key in prefix:
        origin, dest, _ = arcs[key]
        successor[origin[0]] = dest[0]
        predecessor[dest[0]] = origin[0]
        chosen_node[origin[0]] = origin
        chosen_node[dest[0]] = dest

    leaving = {s: [] for s in groups if s not in successor}
    entering = {s: [] for s in groups if s not in predecessor}
    head = {}
    for tail in leaving:
        first = tail
        while first in predecessor:
            first = predecessor[first]
        head[tail] = first
    last_step = len(prefix) + 1 == len(groups)
    for key, (origin, dest, _) in arcs.items():
        start, end = origin[0], dest[0]
        if start not in leaving or end not in entering:
            continue
        if chosen_node.get(start, origin) != origin or chosen_node.get(end, dest) != dest:
            continue
        if start == end and origin != dest:
            continue
        if (head[start] == end) != last_step:
            continue
        leaving[start].append(key)
        entering[end].append(key)

    # Every completion must fill every open entering and leaving position.
    positions = list(leaving.values()) + list(entering.values())
    smallest = min(map(len, positions))
    if smallest == 0:
        return []
    options = rng.choice([p for p in positions if len(p) == smallest])
    rng.shuffle(options)
    return options


def random_solutions(data, seed, count):
    if count <= 0:
        return []
    groups, _, arcs, schema_errors, object_errors = _read(data)
    if schema_errors or object_errors:
        return []
    rng = random.Random(seed)
    results = []
    seen = set()
    size = len(groups)
    budget = max(1500, 100 * size, 3 * count * (size + 1))
    for _ in range(8):
        stack = [()]
        steps = 0
        while stack and steps < budget:
            prefix = stack.pop()
            steps += 1
            if len(prefix) == size:
                signature = frozenset(prefix)
                if signature in seen:
                    continue
                seen.add(signature)
                candidate = {'selected_arcs': {key: int(key in signature) for key in arcs}}
                if not check_solution(data, candidate):
                    results.append(candidate)
                    if len(results) == count:
                        return results
            else:
                for key in _extensions(groups, arcs, prefix, rng):
                    stack.append(prefix + (key,))
        if not stack:
            break
    return results
