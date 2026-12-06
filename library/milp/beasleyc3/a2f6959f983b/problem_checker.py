import math
import random

OBJECTIVE_SENSE = 'minimize'
TOL = 1e-6


def _rows(record, field):
    value = record.get(field)
    return value if isinstance(value, (list, tuple)) else ()


def _integer(value):
    return isinstance(value, int) and not isinstance(value, bool)


def _finite(value):
    if not isinstance(value, (int, float)):
        return False
    try:
        return math.isfinite(value)
    except OverflowError:
        return False


def _vertex(value, n):
    return _integer(value) and _integer(n) and 0 <= value < n


def _pair(value, n):
    return (isinstance(value, (list, tuple)) and len(value) == 2
            and all(_vertex(v, n) for v in value))


def _network_issues(data):
    issues = []
    n = data.get('num_nodes')
    edges = _rows(data, 'edges')
    terminals = _rows(data, 'terminals')
    if not _integer(n) or n < 1:
        issues.append('num_nodes must specify a positive number of vertices.')
    for field, rows in (('num_edges', edges), ('num_terminals', terminals)):
        declared = data.get(field)
        if not _integer(declared) or declared != len(rows):
            issues.append(f'{field} is {declared!r} but the corresponding list has {len(rows)} entries.')
    for e, edge in enumerate(edges):
        if not _pair(edge, n):
            issues.append(f'Undirected edge {e} must have two endpoint IDs in the vertex range.')
    seen = set()
    for i, vertex in enumerate(terminals):
        if not _vertex(vertex, n):
            issues.append(f'Terminal {i} must designate a vertex in the vertex range.')
        elif vertex in seen:
            issues.append(f'Terminal {i} repeats the designation of vertex {vertex}.')
        else:
            seen.add(vertex)
    root = data.get('root')
    if not _vertex(root, n) or root not in seen:
        issues.append('The root must be a designated terminal vertex.')
    return issues


def check_objects(data):
    issues = _network_issues(data)
    n = data.get('num_nodes')
    edges = _rows(data, 'edges')
    costs = _rows(data, 'edge_costs')
    arcs = _rows(data, 'arcs')
    for e in range(len(edges)):
        if e >= len(costs) or isinstance(costs[e], bool) or not _finite(costs[e]):
            issues.append(f'Undirected edge {e} needs one finite numeric cost to verify its Series C weight.')
        elif not 1 <= costs[e] <= 10:
            issues.append(f'Undirected edge {e} has weight {costs[e]}, outside [1, 10].')
    for e in range(len(edges), len(costs)):
        issues.append(f'Edge cost {e} has no corresponding undirected edge.')
    for a in range(max(2 * len(edges), len(arcs))):
        e = a // 2
        if e >= len(edges):
            issues.append(f'Directed arc {a} has no underlying undirected edge.')
        elif a >= len(arcs):
            issues.append(f'Directed arc {a} is missing from the orientation pair for edge {e}.')
        elif not _pair(edges[e], n):
            issues.append(f'Directed arc {a} cannot be verified because edge {e} lacks valid endpoints.')
        else:
            u, v = edges[e]
            expected = (v, u) if a % 2 else (u, v)
            if not _pair(arcs[a], n) or tuple(arcs[a]) != expected:
                issues.append(f'Directed arc {a} must run from {expected[0]} to {expected[1]} for edge {e}.')
    return issues


def check_solution(data, solution):
    issues = _network_issues(data)
    if issues:
        return issues
    if not isinstance(solution, dict):
        return ['The solution must provide arc_open and arc_flow vectors.']
    edges = data['edges']
    size = 2 * len(edges)
    for field in ('arc_open', 'arc_flow'):
        if not isinstance(solution.get(field), (list, tuple)) or len(solution[field]) != size:
            issues.append(f'{field} must contain exactly {size} entries, one per directed arc.')
    opens = _rows(solution, 'arc_open')
    flows = _rows(solution, 'arc_flow')
    terminals = set(data['terminals'])
    capacity = len(terminals) - 1
    balance = [0.0] * data['num_nodes']
    complete = [True] * len(balance)
    for e, (u, v) in enumerate(edges):
        for a, tail, head in ((2 * e, u, v), (2 * e + 1, v, u)):
            y = opens[a] if a < len(opens) else None
            numeric_open = _finite(y)
            if a < len(opens):
                if numeric_open and abs(y) <= TOL:
                    y = 0
                elif numeric_open and abs(y - 1) <= TOL:
                    y = 1
                else:
                    issues.append(f'arc_open[{a}] must be binary.')
            if a >= len(flows) or not _finite(flows[a]):
                if a < len(flows):
                    issues.append(f'arc_flow[{a}] must be a finite nonnegative amount.')
                complete[tail] = complete[head] = False
                continue
            x = flows[a]
            if x < -TOL:
                issues.append(f'arc_flow[{a}] is negative ({x}).')
            if numeric_open and x > capacity * y + TOL:
                issues.append(f'Arc {a} carries {x}, exceeding its opening-dependent bound of {capacity * y}.')
            if tail != head:
                balance[tail] -= x
                balance[head] += x
    for v, net_inflow in enumerate(balance):
        demand = -capacity if v == data['root'] else int(v in terminals)
        if complete[v] and not abs(net_inflow - demand) <= TOL:
            issues.append(f'Vertex {v} has net inflow {net_inflow} and requires {demand}.')
    return issues


def solution_objective(data, solution):
    size = 2 * len(data['edges'])
    fixed = data['fixed_costs']
    unit = data['unit_flow_costs']
    opens = solution['arc_open']
    flows = solution['arc_flow']
    if any(len(vector) != size for vector in (fixed, unit, opens, flows)):
        raise ValueError('The objective requires one cost and decision of each type per directed arc.')
    return math.fsum(fixed[a] * opens[a] + unit[a] * flows[a] for a in range(size))


def _tree_flow(adjacency, root, terminals, size, rng):
    parent = {root: (root, None)}
    order = []
    stack = [root]
    while stack:
        u = stack.pop()
        order.append(u)
        neighbors = adjacency[u][:]
        rng.shuffle(neighbors)
        for v, a in neighbors:
            if v not in parent:
                parent[v] = (u, a)
                stack.append(v)
    if not terminals.issubset(parent):
        return None
    subtotal = [int(v in terminals and v != root) for v in range(len(adjacency))]
    flow = [0.0] * size
    for v in reversed(order[1:]):
        u, a = parent[v]
        flow[a] = subtotal[v]
        subtotal[u] += subtotal[v]
    return flow


def random_solutions(data, seed, count):
    if count <= 0 or _network_issues(data):
        return []
    rng = random.Random(seed)
    edges = data['edges']
    terminals = set(data['terminals'])
    capacity = len(terminals) - 1
    size = 2 * len(edges)
    adjacency = [[] for _ in range(data['num_nodes'])]
    for e, (u, v) in enumerate(edges):
        adjacency[u].append((v, 2 * e))
        adjacency[v].append((u, 2 * e + 1))
    results = []
    seen = set()

    def retain(opens, flow):
        key = (tuple(opens), tuple(flow))
        candidate = {'arc_open': opens, 'arc_flow': flow}
        if key in seen or check_solution(data, candidate):
            return False
        seen.add(key)
        results.append(candidate)
        return True

    misses = 0
    while len(results) < count and misses < 16:
        tree_flow = _tree_flow(adjacency, data['root'], terminals, size, rng)
        if tree_flow is None:
            return []
        flow = tree_flow.copy()
        if results and capacity:
            for a in range(0, size, 2):
                spare = capacity - max(flow[a], flow[a + 1])
                if spare > 0 and rng.random() < 0.2:
                    # Equal increments on opposite orientations preserve every node balance.
                    increase = spare * rng.randint(1, 1024) / 1024
                    flow[a] += increase
                    flow[a + 1] += increase
        opens = [1 if x > 0 else rng.getrandbits(1) if results else 0 for x in flow]
        misses = 0 if retain(opens, flow) else misses + 1
    if len(results) < count:
        # On small networks, visit distinct unused-arc opening patterns without retries.
        unused = [a for a, x in enumerate(tree_flow) if x == 0]
        offset = rng.getrandbits(len(unused))
        for i in range(min(count, 1 << len(unused))):
            mask = offset ^ i
            opens = [int(x > 0) for x in tree_flow]
            for bit, a in enumerate(unused):
                opens[a] = (mask >> bit) & 1
            retain(opens, tree_flow.copy())
            if len(results) == count:
                break
    return results
