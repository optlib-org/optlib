import math
import random
from collections import deque

OBJECTIVE_SENSE = 'minimize'


def _sequence(value):
    return isinstance(value, (list, tuple))


def _integer(value):
    return isinstance(value, int) and not isinstance(value, bool)


def _index(value, size):
    return _integer(value) and _integer(size) and 0 <= value < size


def _pair(edge):
    return _sequence(edge) and len(edge) == 2


def _grid_protection(data, edges, weights):
    # The list signals the family. Its individual IDs never determine protection.
    if data.get('edges_incident_to_s_and_t'):
        return True
    terminals = (data.get('source_vertex'), data.get('sink_vertex'))
    return any(weight is None and _pair(edge) and any(v in terminals for v in edge)
               for edge, weight in zip(edges, weights))


def _positive_weight(value):
    if _integer(value):
        return value > 0
    return isinstance(value, float) and math.isfinite(value) and value > 0


def check_objects(data):
    errors = []
    n = data.get('num_vertices')
    m = data.get('num_arcs')
    source = data.get('source_vertex')
    sink = data.get('sink_vertex')
    edges = data.get('directed_edges')
    weights = data.get('arc_weights')
    if not _integer(n) or n < 0:
        errors.append('The graph needs a nonnegative integer vertex count.')
    if not _sequence(edges):
        errors.append('The directed arc records are missing or malformed.')
        edges = []
    if not _integer(m) or m < 0 or len(edges) != m:
        errors.append('The declared arc count must equal the number of directed arc records.')
    if not _sequence(weights):
        weights = []
    if _integer(m) and len(weights) != m:
        errors.append('The graph needs one weight entry per directed arc.')
    terminals_valid = _index(source, n) and _index(sink, n) and source != sink
    if not terminals_valid:
        errors.append('The sink and source must be distinct vertices of the graph.')
    protected_family = _grid_protection(data, edges, weights)
    arc_count = max(len(edges), m if _integer(m) else 0)
    for a in range(arc_count):
        edge = edges[a] if a < len(edges) else None
        valid = _pair(edge) and all(_index(v, n) for v in edge)
        if not valid:
            errors.append(f'Directed arc {a} needs an ordered tail and head in the vertex set.')
        protected = protected_family and valid and any(v in (source, sink) for v in edge)
        if not protected and (a >= len(weights) or not _positive_weight(weights[a])):
            errors.append(f'Directed arc {a} lacks a strictly positive finite interdiction weight.')
    d = data.get('diversion_arc')
    exists = _index(d, m) and d < len(edges)
    if not exists:
        errors.append('The diversion arc must identify one arc of the input graph.')
    if protected_family:
        edge = edges[d] if exists else None
        if (not terminals_valid or not _pair(edge) or
                any(not _index(v, n) or v in (source, sink) for v in edge)):
            errors.append(f'Diversion arc {d} needs two identifiable nonterminal endpoints in the protected family.')
    return errors


def _protected_flags(data):
    edges = data['directed_edges']
    if not _grid_protection(data, edges, data['arc_weights']):
        return [False] * len(edges)
    terminals = (data['source_vertex'], data['sink_vertex'])
    return [u in terminals or v in terminals for u, v in edges]


def _cut_vector(data, solution):
    bits = solution.get('cut_arcs') if isinstance(solution, dict) else None
    if not _sequence(bits) or len(bits) != data['num_arcs']:
        raise ValueError('cut_arcs must contain one membership decision per directed arc.')
    for a, bit in enumerate(bits):
        if not isinstance(bit, (int, float)) or bit not in (0, 1):
            raise ValueError(f'cut_arcs[{a}] must be binary.')
    return bits


def _adjacency(n, edges, deleted=None):
    forward = [[] for _ in range(n)]
    reverse = [[] for _ in range(n)]
    for a, (u, v) in enumerate(edges):
        if deleted is None or not deleted[a]:
            forward[u].append(v)
            reverse[v].append(u)
    return forward, reverse


def _reachable(adj, start):
    seen = {start}
    stack = [start]
    while stack:
        for v in adj[stack.pop()]:
            if v not in seen:
                seen.add(v)
                stack.append(v)
    return seen


def check_solution(data, solution):
    errors = check_objects(data)
    if errors:
        return errors
    try:
        bits = _cut_vector(data, solution)
    except ValueError as error:
        return [str(error)]
    d = data['diversion_arc']
    if not bits[d]:
        errors.append(f'The cut must select diversion arc {d}.')
    forbidden = [a for a, protected in enumerate(_protected_flags(data)) if protected and bits[a]]
    if forbidden:
        errors.append(f'The cut selects protected terminal arcs {forbidden}.')
    edges = data['directed_edges']
    forward, reverse = _adjacency(data['num_vertices'], edges, bits)
    source_side = _reachable(forward, data['source_vertex'])
    sink = data['sink_vertex']
    if sink in source_side:
        errors.append('A directed source-to-sink path survives deletion of all selected arcs.')
    else:
        sink_side = _reachable(reverse, sink)
        redundant = [a for a, (u, v) in enumerate(edges)
                     if bits[a] and (u not in source_side or v not in sink_side)]
        if redundant:
            errors.append(f'Restoring any one of arcs {redundant} individually fails to restore a source-to-sink path.')
    return errors


def solution_objective(data, solution):
    bits = _cut_vector(data, solution)
    weights = data['arc_weights']
    return math.fsum(math.inf if weights[a] is None else weights[a]
                     for a, selected in enumerate(bits) if selected)


def _route(adj, roots, goal, blocked, rng, depth_first):
    if goal in roots:
        return [goal]
    order = sorted(roots)
    rng.shuffle(order)
    queue = deque(order)
    parent = dict.fromkeys(order)
    while queue:
        u = queue.pop() if depth_first else queue.popleft()
        for v in adj[u]:
            if v in blocked or v in parent:
                continue
            parent[v] = u
            if v == goal:
                path = [v]
                while parent[path[-1]] is not None:
                    path.append(parent[path[-1]])
                return path
            queue.append(v)
    return None


def _grow_cut(edges, graphs, sides, rng):
    # Each new vertex keeps a directed connection to its own terminal.
    claimed = sides[0] | sides[1]
    frontier = [(i, v) for i in range(2) for u in sorted(sides[i])
                for v in graphs[i][u] if v not in claimed]
    while frontier:
        j = rng.randrange(len(frontier))
        i, u = frontier[j]
        frontier[j] = frontier[-1]
        frontier.pop()
        if u in claimed:
            continue
        claimed.add(u)
        sides[i].add(u)
        frontier.extend((i, v) for v in graphs[i][u] if v not in claimed)
    return [int(u in sides[0] and v not in sides[0]) for u, v in edges]


def random_solutions(data, seed, count):
    if count <= 0 or check_objects(data):
        return []
    rng = random.Random(seed)
    n = data['num_vertices']
    edges = data['directed_edges']
    s, t = data['source_vertex'], data['sink_vertex']
    tail, head = edges[data['diversion_arc']]
    protected = _protected_flags(data)
    fixed_forward, fixed_reverse = _adjacency(n, edges, [not p for p in protected])
    left = _reachable(fixed_forward, s)
    right = _reachable(fixed_reverse, t)
    if left & right or tail in right or head in left or tail == head:
        return []
    graphs = _adjacency(n, edges)
    goals = (tail, head)
    answers = []
    seen = set()

    def record(bits):
        key = bytes(bits)
        if key not in seen:
            seen.add(key)
            candidate = {'cut_arcs': bits}
            if not check_solution(data, candidate):
                answers.append(candidate)

    for attempt in range(32 + 8 * count):
        sides = [left.copy(), right.copy()]
        for adj in graphs:
            for neighbors in adj:
                rng.shuffle(neighbors)
        first = rng.randrange(2)
        for i in (first, 1 - first):
            blocked = sides[1 - i] | {goals[1 - i]}
            path = _route(graphs[i], sides[i], goals[i], blocked, rng,
                          attempt > 1 and rng.random() < 0.35)
            if path is None:
                break
            sides[i].update(path)
        else:
            record(_grow_cut(edges, graphs, sides, rng))
            if len(answers) == count:
                return answers

    # Every minimal cut is the outgoing boundary of its residual reachable set.
    fixed_left = left | {tail}
    free = sorted(set(range(n)) - fixed_left - right - {head})
    if len(free) <= 12:
        masks = list(range(1 << len(free)))
        rng.shuffle(masks)
        for mask in masks:
            side = fixed_left | {v for j, v in enumerate(free) if mask & (1 << j)}
            record([int(u in side and v not in side) for u, v in edges])
            if len(answers) == count:
                break
    return answers
