import math
import random

OBJECTIVE_SENSE = 'minimize'


def _is_integer(value):
    return isinstance(value, int) and not isinstance(value, bool)


def _read_graph(data):
    n = data.get('num_vertices')
    edges = data.get('edges')
    errors = []
    valid_edges = []
    if not _is_integer(n) or n < 0:
        n = None
        errors.append('num_vertices must be a nonnegative integer.')
    if not isinstance(edges, (list, tuple)):
        errors.append('The graph must supply its list of undirected edges.')
        return n, valid_edges, errors
    for index, edge in enumerate(edges):
        if not isinstance(edge, (list, tuple)) or len(edge) != 2:
            errors.append(f'Edge {index} must contain exactly two vertex identifiers.')
            continue
        u, v = edge
        if n is None:
            errors.append(f'Edge {index} has no valid vertex count against which to check its endpoints.')
        elif not all(_is_integer(w) and 0 <= w < n for w in edge):
            errors.append(f'Edge {index} must have two endpoints belonging to the graph.')
        elif u == v:
            errors.append(f'Edge {index} repeats vertex {u} and must join two distinct vertices.')
        else:
            valid_edges.append((index, u, v))
    return n, valid_edges, errors


def check_objects(data):
    return _read_graph(data)[2]


def _color_label(value, n):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or n == 0:
        return None
    if isinstance(value, float) and not math.isfinite(value):
        return None
    nearest = min(n, max(1, round(value)))
    if abs(value - nearest) <= 1e-6 + 1e-6 * nearest:
        return nearest
    return None


def _read_colors(solution, n):
    values = solution.get('vertex_color') if isinstance(solution, dict) else None
    if not isinstance(values, (list, tuple)):
        return [], ['vertex_color must supply one color label per vertex in vertex order.']
    errors = []
    if len(values) != n:
        errors.append(f'vertex_color contains {len(values)} entries for {n} vertices. Exactly one entry per vertex is required.')
    labels = []
    for vertex, value in enumerate(values[:n]):
        label = _color_label(value, n)
        labels.append(label)
        if label is None:
            errors.append(f'Vertex {vertex} must receive one integer color label from 1 through {n}.')
    return labels, errors


def check_solution(data, solution):
    n, edges, errors = _read_graph(data)
    if n is None:
        return errors
    labels, assignment_errors = _read_colors(solution, n)
    errors.extend(assignment_errors)
    for index, u, v in edges:
        if max(u, v) < len(labels) and labels[u] is not None and labels[u] == labels[v]:
            errors.append(f'Edge {index} joins vertices {u} and {v}, both assigned color {labels[u]}.')
    return errors


def solution_objective(data, solution):
    n = data.get('num_vertices')
    if not _is_integer(n) or n < 0:
        return math.inf
    labels, errors = _read_colors(solution, n)
    if errors:
        return math.inf
    return float(len(set(labels)))


def random_solutions(data, seed, count):
    if count <= 0:
        return []
    n, edges, errors = _read_graph(data)
    if errors:
        return []
    if n <= 1:
        return [{'vertex_color': list(range(1, n + 1))}]
    neighbors = [set() for _ in range(n)]
    for _, u, v in edges:
        neighbors[u].add(v)
        neighbors[v].add(u)
    rng = random.Random(seed)
    order = list(range(n))
    palette = list(range(1, n + 1))
    results = []
    seen = set()
    repeats = 0
    while len(results) < count and repeats < 64:
        rng.shuffle(order)
        rng.shuffle(palette)
        if not results:
            fresh_probability = 0.0
        elif len(results) == 1:
            fresh_probability = 1.0
        else:
            fresh_probability = rng.random()
        classes = [-1] * n
        used = 0
        for v in order:
            chosen = used
            if used and rng.random() >= fresh_probability:
                blocked = {classes[u] for u in neighbors[v]}
                chosen = 0
                while chosen in blocked:
                    chosen += 1
            classes[v] = chosen
            if chosen == used:
                used += 1
        labels = tuple(palette[c] for c in classes)
        if labels in seen:
            repeats += 1
            continue
        seen.add(labels)
        results.append({'vertex_color': list(labels)})
        repeats = 0
    return results
