import math
import random

OBJECTIVE_SENSE = 'minimize'


def _field(data, name):
    value = data.get(name) if isinstance(data, dict) else None
    return value if isinstance(value, (list, tuple)) else None


def _identifier(value):
    if value is None:
        return False
    try:
        hash(value)
    except TypeError:
        return False
    return True


def _valid_cost(value):
    if isinstance(value, bool):
        return False
    try:
        numerator, denominator = value.as_integer_ratio()
    except (AttributeError, ValueError, OverflowError, TypeError):
        return False
    return denominator > 0 and numerator >= 0


def _root(parent, vertex):
    while vertex != parent[vertex]:
        parent[vertex] = parent[parent[vertex]]
        vertex = parent[vertex]
    return vertex


def _join(parent, u, v):
    a = _root(parent, u)
    b = _root(parent, v)
    if a == b:
        return False
    parent[b] = a
    return True


def check_objects(data):
    if not isinstance(data, dict):
        return ['The input graph requires an instance dictionary.']
    issues = []
    fields = {}
    for field, count_name in (('vertices', 'num_vertices'), ('graph', 'num_edges'), ('terminals', 'num_terminals')):
        rows = _field(data, field)
        fields[field] = rows if rows is not None else []
        if rows is None:
            issues.append(f'The input field {field} must be a list.')
        count = data.get(count_name)
        if type(count) is not int or count < 0 or (rows is not None and count != len(rows)):
            issues.append(f'{count_name} must equal the number of entries in {field}.')

    parent = {}
    for i, vertex in enumerate(fields['vertices']):
        if not _identifier(vertex):
            issues.append(f'Vertex vertices[{i}] lacks a usable identifier.')
        elif vertex in parent:
            issues.append(f'Vertex vertices[{i}] repeats identifier {vertex!r}.')
        else:
            parent[vertex] = vertex

    costs = _field(data, 'distances')
    edges = fields['graph']
    if costs is None:
        issues.append('The input graph lacks its edge-cost list distances.')
    elif len(costs) > len(edges):
        issues.append('The distances list contains costs without corresponding graph edges.')

    for i, edge in enumerate(edges):
        defects = []
        if not isinstance(edge, (list, tuple)) or len(edge) != 2:
            defects.append('requires an unordered pair of endpoints')
        else:
            u, v = edge
            if not all(_identifier(w) and w in parent for w in (u, v)):
                defects.append('has an endpoint outside the vertex list or missing its identifier')
            elif u == v:
                defects.append('requires two distinct endpoint vertices')
            else:
                _join(parent, u, v)
        if costs is None or i >= len(costs) or not _valid_cost(costs[i]):
            defects.append('requires a finite nonnegative rational cost at the same index in distances')
        if defects:
            issues.append(f'Edge graph[{i}] ' + ' and '.join(defects) + '.')

    if len({_root(parent, v) for v in parent}) != 1:
        issues.append('The input graph must connect all declared vertices by undirected edges.')

    seen = set()
    for i, terminal in enumerate(fields['terminals']):
        if not _identifier(terminal) or terminal not in parent:
            issues.append(f'Terminal terminals[{i}] with identifier {terminal!r} must be a vertex of the input graph.')
        elif terminal in seen:
            issues.append(f'Terminal terminals[{i}] repeats designated vertex {terminal!r}.')
        else:
            seen.add(terminal)
    return issues


def _selection(data, solution):
    bits = _field(solution, 'selected_edges')
    if bits is None or len(bits) != len(data['graph']):
        raise ValueError('selected_edges must contain one binary value per graph edge in graph order.')
    for i, bit in enumerate(bits):
        if not isinstance(bit, (int, float)) or bit not in (0, 1):
            raise ValueError(f'selected_edges[{i}] must be binary.')
    return bits


def check_solution(data, solution):
    issues = check_objects(data)
    if issues:
        return issues
    try:
        bits = _selection(data, solution)
    except ValueError as error:
        return [str(error)]

    parent = {v: v for v in data['terminals']}
    first_cycle_edge = None
    for i, bit in enumerate(bits):
        if bit == 1:
            u, v = data['graph'][i]
            parent.setdefault(u, u)
            parent.setdefault(v, v)
            if not _join(parent, u, v) and first_cycle_edge is None:
                first_cycle_edge = i

    if not parent:
        issues.append('A tree must contain at least one vertex.')
    else:
        first = next(iter(parent))
        component = _root(parent, first)
        for vertex in parent:
            if _root(parent, vertex) != component:
                issues.append(f'Tree vertices {first!r} and {vertex!r} have no path of selected edges between them.')
                break
    if first_cycle_edge is not None:
        issues.append(f'Selected edge graph[{first_cycle_edge}] closes a cycle of selected edges.')
    return issues


def solution_objective(data, solution):
    bits = _selection(data, solution)
    costs = _field(data, 'distances')
    if costs is None or len(costs) != len(bits):
        raise ValueError('The objective requires one cost per graph edge in graph order.')
    return math.fsum(cost for bit, cost in zip(bits, costs) if bit == 1)


def _random_subtree(neighbors, root, targets, rng):
    # Record the edge that first reaches each new vertex.
    reached = {root}
    pending = targets - reached
    frontier = [(root, v, edge) for v, edge in neighbors[root]]
    discoveries = []
    while pending:
        index = rng.randrange(len(frontier))
        u, v, edge = frontier[index]
        frontier[index] = frontier[-1]
        frontier.pop()
        if v in reached:
            continue
        reached.add(v)
        pending.discard(v)
        discoveries.append((u, v, edge))
        frontier.extend((v, w, e) for w, e in neighbors[v] if w not in reached)

    # Keep the union of the discovery-tree paths from the root to the targets.
    needed = set(targets)
    selected = set()
    for u, v, edge in reversed(discoveries):
        if v in needed:
            selected.add(edge)
            needed.add(u)
    return frozenset(selected)


def random_solutions(data, seed, count):
    if count <= 0 or check_objects(data):
        return []
    rng = random.Random(seed)
    vertices = data['vertices']
    terminals = data['terminals']
    required = set(terminals)
    if not required and len(vertices) < 2:
        return []
    optional = [v for v in vertices if v not in required]
    edges = data['graph']
    neighbors = {v: [] for v in vertices}
    for i, (u, v) in enumerate(edges):
        neighbors[u].append((v, i))
        neighbors[v].append((u, i))

    results = []
    seen = set()
    consecutive_repeats = 0
    while len(results) < count and consecutive_repeats < 48:
        targets = set(required)
        targets.update(rng.sample(optional, rng.randrange(len(optional) + 1)))
        if required:
            root = rng.choice(terminals)
        else:
            if len(targets) < 2:
                targets.update(rng.sample(vertices, 2))
            root = rng.choice([v for v in vertices if v in targets])
        selected = _random_subtree(neighbors, root, targets, rng)
        if selected in seen:
            consecutive_repeats += 1
            continue
        seen.add(selected)
        consecutive_repeats = 0
        bits = [0] * len(edges)
        for i in selected:
            bits[i] = 1
        results.append({'selected_edges': bits})
    return results