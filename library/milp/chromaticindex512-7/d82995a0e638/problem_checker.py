import random

OBJECTIVE_SENSE = 'minimize'


def _sequence(value):
    return isinstance(value, (list, tuple))


def _pair(u, v):
    return (u, v) if u < v else (v, u)


def _read_graph(data):
    errors = []
    vertices = data.get('vertices')
    if not _sequence(vertices):
        errors.append('The chain graph is missing its vertex list.')
        vertices = []
    index = {}
    for i, label in enumerate(vertices):
        try:
            if label in index:
                errors.append(f'Vertex identifier {label!r} occurs more than once.')
            index[label] = i
        except TypeError:
            errors.append(f'Vertex {i} has an invalid identifier.')
    raw = data.get('edges')
    if not _sequence(raw):
        return vertices, [], errors + ['The chain graph is missing its edge list.']
    edges = []
    occurrences = {}
    for e, entry in enumerate(raw):
        if not _sequence(entry) or len(entry) != 2:
            errors.append(f'Edge {e} must have two endpoints.')
            continue
        try:
            u, v = (index[label] for label in entry)
        except (KeyError, TypeError):
            errors.append(f'Edge {e} has an endpoint outside the vertex list.')
            continue
        if u == v:
            errors.append(f'Edge {e} must join distinct vertices.')
        key = _pair(u, v)
        edges.append(key)
        occurrences.setdefault(key, []).append(e)
    for group in occurrences.values():
        if len(group) > 1:
            for e in group:
                errors.append(f'Edge {e} repeats an unordered endpoint pair.')
    return vertices, edges, errors


def _component(adj, start):
    found = {start}
    stack = [start]
    while stack:
        u = stack.pop()
        for v in adj[u]:
            if v not in found:
                found.add(v)
                stack.append(v)
    return found


def _on_short_cycle(adj, u, v):
    # Every internal Petersen edge is on a pentagon before subdivision.
    # Dividing two edges increases that cycle's length to at most seven.
    seen = {u}
    front = adj[u] - {v}
    for depth in range(2, 7):
        seen.update(front)
        front = {w for x in front for w in adj[x] if w not in seen}
        if v in front:
            return True
    return False


def _recognize_block(adj, component):
    if len(component) != 12:
        return None
    ports = sorted(u for u in component if len(adj[u]) == 2)
    if len(ports) != 2 or any(len(adj[u]) != 3 for u in component - set(ports)):
        return None

    def inspect(outer):
        if ports[1] not in outer or outer[-1] not in adj[outer[0]]:
            return None
        distance = outer.index(ports[1])
        gap = min(distance, 7 - distance)
        if gap < 2:
            return None
        outside = component - set(outer)
        original = [u for u in outer if u not in ports]
        spokes = [adj[u] & outside for u in original]
        if any(len(s) != 1 for s in spokes):
            return None
        inner = [next(iter(s)) for s in spokes]
        if set(inner) != outside:
            return None
        for j, u in enumerate(inner):
            if adj[u] != {original[j], inner[(j + 2) % 5], inner[(j - 2) % 5]}:
                return None
        inner_cycle = [inner[j] for j in (0, 2, 4, 1, 3)]
        return (1 if gap == 2 else 2, ports, outer, inner_cycle)

    def search(path):
        if len(path) == 7:
            return inspect(path)
        for v in sorted(adj[path[-1]]):
            if v not in path:
                match = search(path + [v])
                if match is not None:
                    return match
        return None

    return search([ports[0]])


def _chain(adj, edges, k):
    if type(k) is not int or k < 1 or len(adj) != 12 * k or len(edges) != 18 * k - 1:
        return None
    internal = [set(row) for row in adj]
    links = []
    for u, v in edges:
        if not _on_short_cycle(adj, u, v):
            links.append((u, v))
            internal[u].remove(v)
            internal[v].remove(u)
    if len(links) != k - 1:
        return None
    owner = [-1] * len(adj)
    blocks = []
    for u in range(len(adj)):
        if owner[u] != -1:
            continue
        component = _component(internal, u)
        block = _recognize_block(internal, component)
        if block is None:
            return None
        for v in component:
            owner[v] = len(blocks)
        blocks.append(block)
    if len(blocks) != k:
        return None
    claimed = set()
    neighbors = [set() for block in blocks]
    for u, v in links:
        a, b = owner[u], owner[v]
        if a == b or b in neighbors[a] or u in claimed or v in claimed:
            return None
        if u not in blocks[a][1] or v not in blocks[b][1]:
            return None
        claimed.update((u, v))
        neighbors[a].add(b)
        neighbors[b].add(a)
    p1 = [i for i, block in enumerate(blocks) if block[0] == 1]
    if len(p1) != 1 or len(neighbors[p1[0]]) != min(1, k - 1):
        return None
    if len(_component(neighbors, 0)) != k:
        return None
    return blocks


def _analyze(data):
    vertices, edges, errors = _read_graph(data)
    if errors:
        errors.append('The chain graph connectivity and maximum degree cannot be verified on the declared simple graph.')
        errors.append('The P1 and P2 chain structure cannot be verified on the declared simple graph.')
        return edges, None, errors
    adj = [set() for u in vertices]
    for u, v in edges:
        adj[u].add(v)
        adj[v].add(u)
    connected = bool(adj) and len(_component(adj, 0)) == len(adj)
    degree = max((len(row) for row in adj), default=0)
    if not connected or degree != 3:
        errors.append(f'The chain graph must be connected and have maximum degree 3 (connected={connected}, maximum degree={degree}).')
    blocks = _chain(adj, edges, data.get('num_blocks')) if not errors else None
    if blocks is None:
        errors.append('The chain graph must have the declared positive number of blocks, with one end P1 and all other blocks P2, joined at distinct subdivision ports.')
    return edges, blocks, errors


def check_objects(data):
    return _analyze(data)[2]


def _vector(raw, size, name, errors):
    if not _sequence(raw):
        errors.append(f'{name} must be a vector of {size} binary decisions.')
        return [None] * size
    if len(raw) != size:
        errors.append(f'{name} has length {len(raw)} and requires length {size}.')
    values = []
    for j in range(size):
        value = raw[j] if j < len(raw) else None
        if j < len(raw) and (not isinstance(value, (int, float)) or value not in (0, 1)):
            errors.append(f'{name}[{j}] must be binary.')
        values.append(value if isinstance(value, (int, float)) else None)
    return values


def _palette_ok(data):
    colors = data.get('colors')
    return _sequence(colors) and list(colors) == [1, 2, 3, 4]


def check_solution(data, solution):
    vertices, edges, errors = _read_graph(data)
    if not _palette_ok(data):
        errors.append('The instance requires the ordered palette [1, 2, 3, 4].')
    if errors:
        return errors
    if not isinstance(solution, dict):
        return ['The solution must supply edge_color and color_used.']
    used = _vector(solution.get('color_used'), 4, 'color_used', errors)
    rows = solution.get('edge_color')
    if not _sequence(rows):
        return errors + ['edge_color must contain one decision vector per edge.']
    if len(rows) != len(edges):
        errors.append(f'edge_color has {len(rows)} rows and requires {len(edges)}.')
    totals = [[0] * 4 for v in vertices]
    for e, (u, v) in enumerate(edges):
        row = _vector(rows[e] if e < len(rows) else None, 4, f'edge_color[{e}]', errors)
        if None not in row and sum(row) != 1:
            errors.append(f'Edge {e} must receive exactly one color.')
        for j, value in enumerate(row):
            for endpoint in (u, v):
                if value is None:
                    totals[endpoint][j] = None
                elif totals[endpoint][j] is not None:
                    totals[endpoint][j] += value
    for v, counts in enumerate(totals):
        for j, total in enumerate(counts):
            if total is not None and used[j] is not None and total > used[j]:
                errors.append(f'Vertex {vertices[v]!r}, color {j + 1}: incident assignment sum {total} exceeds color_used[{j}]={used[j]}.')
    return errors


def solution_objective(data, solution):
    return float(sum(solution['color_used'][j] for j in range(4)))


def random_solutions(data, seed, count):
    if count <= 0 or not _palette_ok(data):
        return []
    edges, blocks, errors = _analyze(data)
    if errors:
        return []
    rng = random.Random(seed)
    edge_index = {edge: e for e, edge in enumerate(edges)}
    cycles = []
    for kind, ports, outer, inner in blocks:
        for cycle in (outer, inner):
            cycles.append([edge_index[_pair(u, cycle[(j + 1) % len(cycle)])] for j, u in enumerate(cycle)])
    results = []
    seen = set()
    for attempt in range(8 * count):
        spoke_color = rng.randrange(4)
        palette = [j for j in range(4) if j != spoke_color]
        assignment = bytearray([spoke_color]) * len(edges)
        for cycle in cycles:
            first = rng.choice(palette)
            assignment[cycle[0]] = first
            previous = first
            for pos in range(1, len(cycle)):
                options = [j for j in palette if j != previous and (pos + 1 < len(cycle) or j != first)]
                previous = rng.choice(options)
                assignment[cycle[pos]] = previous
        key = bytes(assignment)
        if key in seen:
            continue
        seen.add(key)
        rows = [[int(j == chosen) for j in range(4)] for chosen in assignment]
        results.append({'edge_color': rows, 'color_used': [1, 1, 1, 1]})
        if len(results) == count:
            break
    return results
