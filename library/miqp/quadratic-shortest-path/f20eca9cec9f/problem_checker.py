import math
import random
import numpy as np


OBJECTIVE_SENSE = 'minimize'
ABS_TOL = 1e-6
REL_TOL = 1e-6


def _sequence(value):
    return isinstance(value, (list, tuple)) or (isinstance(value, np.ndarray) and value.ndim > 0)


def _finite_number(value):
    if not isinstance(value, (int, float, np.integer, np.floating, np.bool_)):
        return False
    try:
        return math.isfinite(float(value))
    except OverflowError:
        return False


def _close(actual, expected):
    return abs(actual - expected) <= ABS_TOL + REL_TOL * max(abs(actual), abs(expected))


def _bit(value):
    if _finite_number(value):
        value = float(value)
        if _close(value, 0.0):
            return 0
        if _close(value, 1.0):
            return 1
    return None


def _valid_id(value, size):
    return (isinstance(value, (int, np.integer)) and not isinstance(value, (bool, np.bool_))
            and 0 <= int(value) < size)


def _valid_arc(arc, node_count):
    return (_sequence(arc) and len(arc) == 2
            and all(_valid_id(node, node_count) for node in arc))


def _nonnegative_cost(value):
    return _finite_number(value) and (float(value) >= 0.0 or _close(float(value), 0.0))


def check_objects(data):
    issues = []
    nodes = data.get('nodes')
    node_count = len(nodes) if _sequence(nodes) else 0
    arcs = data.get('arcs')
    if not _sequence(arcs):
        issues.append('The arcs field must contain the directed arc records.')
        arcs = ()
    costs = data.get('linear_costs')
    for e, arc in enumerate(arcs):
        faults = []
        if not _valid_arc(arc, node_count):
            faults.append('its tail and head must both identify nodes in the graph')
        if not _sequence(costs) or e >= len(costs) or not _nonnegative_cost(costs[e]):
            faults.append('it must carry a finite nonnegative linear cost')
        if faults:
            issues.append(f'Directed arc {e}: ' + ' and '.join(faults) + '.')

    pairs = data.get('quadratic_costs')
    if not _sequence(pairs):
        issues.append('The quadratic_costs field must contain the arc pair records.')
        return issues
    for k, record in enumerate(pairs):
        if not _sequence(record) or len(record) != 3:
            issues.append(f'Arc pair record {k} must specify two arc IDs and their interaction cost.')
            continue
        e, f, cost = record
        faults = []
        if not (_valid_id(e, len(arcs)) and _valid_id(f, len(arcs)) and e < f):
            faults.append('it must reference two existing arcs in increasing ID order')
        if not _nonnegative_cost(cost):
            faults.append('it must carry a finite nonnegative interaction cost')
        if faults:
            issues.append(f'Arc pair record {k} ({e}, {f}): ' + ' and '.join(faults) + '.')
    return issues


def check_solution(data, solution):
    arcs = data['arcs']
    values = solution.get('selected_arcs') if isinstance(solution, dict) else None
    if not _sequence(values) or len(values) != len(arcs):
        return [f'selected_arcs must contain exactly {len(arcs)} decisions in arc order.']

    node_count = len(data['nodes'])
    source, target = data['source_node'], data['target_node']
    if not (_valid_id(source, node_count) and _valid_id(target, node_count)):
        return ['Both terminal IDs must identify graph nodes to check their flow balances.']
    issues = []
    incident = [[] for _ in range(node_count)]
    unknown_balance = set()
    for e, (arc, value) in enumerate(zip(arcs, values)):
        if _bit(value) is None:
            issues.append(f'Arc {e} must have a finite binary decision, received {value!r}.')
        if not _valid_arc(arc, node_count):
            issues.append(f'Directed arc {e} lacks valid endpoints for the flow check.')
            continue
        tail, head = arc
        if _finite_number(value):
            incident[tail].append(float(value))
            incident[head].append(-float(value))
        else:
            unknown_balance.update((tail, head))

    for node, terms in enumerate(incident):
        if node in unknown_balance:
            continue
        if node == source and node == target:
            issues.append(f'Node {node} cannot satisfy both the source and target flow balances.')
            continue
        required = 1 if node == source else -1 if node == target else 0
        try:
            balance = math.fsum(terms)
        except OverflowError:
            issues.append(f'Net outflow at node {node} exceeds the numeric range.')
            continue
        if not _close(balance, required):
            issues.append(f'Node {node} has net outflow {balance:.12g} and requires {required}.')
    return issues


def solution_objective(data, solution):
    values = solution['selected_arcs']
    if not _sequence(values) or len(values) != len(data['arcs']):
        raise ValueError('The objective requires one binary decision per arc.')
    selected = [_bit(value) for value in values]
    if None in selected:
        raise ValueError('The objective requires finite binary arc decisions.')
    linear = math.fsum(data['linear_costs'][e] for e, used in enumerate(selected) if used)
    quadratic = math.fsum(cost for e, f, cost in data['quadratic_costs'] if selected[e] and selected[f])
    return linear + quadratic


def random_solutions(data, seed, count):
    if count <= 0:
        return []
    rng = random.Random(seed)
    arcs = data['arcs']
    source, target = data['source_node'], data['target_node']
    node_count = len(data['nodes'])
    if not (_valid_id(source, node_count) and _valid_id(target, node_count)) or source == target:
        return []
    outgoing = [[] for _ in range(node_count)]
    incoming = [[] for _ in range(node_count)]
    for e, (tail, head) in enumerate(arcs):
        outgoing[tail].append(e)
        incoming[head].append(tail)

    reachable = {target}
    pending = [target]
    while pending:
        for previous in incoming[pending.pop()]:
            if previous not in reachable:
                reachable.add(previous)
                pending.append(previous)
    if source not in reachable:
        return []

    # Each path prefix remembers which continuations still have unexplored paths.
    remaining = {}
    results = []
    while len(results) < count:
        node = source
        prefix = ()
        visited = {source}
        while node != target:
            if prefix not in remaining:
                remaining[prefix] = [e for e in outgoing[node]
                                     if arcs[e][1] in reachable and arcs[e][1] not in visited]
            if not remaining[prefix]:
                break
            e = rng.choice(remaining[prefix])
            prefix += (e,)
            node = arcs[e][1]
            visited.add(node)
        if node == target:
            selected = [0] * len(arcs)
            for e in prefix:
                selected[e] = 1
            results.append({'selected_arcs': selected})

        # Retire the completed path or dead end, then prune exhausted ancestors.
        while prefix:
            remaining.pop(prefix, None)
            last = prefix[-1]
            prefix = prefix[:-1]
            remaining[prefix].remove(last)
            if remaining[prefix]:
                break
        if not remaining[()]:
            break
    return results
