"""Solution checker for the arborescence flow problem of aflow40b.

Every vertex other than the root 0 installs exactly one candidate arc entering it (row group R2), and flow from the
root meets every vertex's demand (R3) on installed arcs only, within their capacities (R1). Flow can reach a vertex
only through the arc entering it, so the installed arcs form an arborescence rooted at 0 and the arc entering v
carries the demand of v's whole subtree. The objective is the installation cost of the installed arcs.
"""
import math
import random


OBJECTIVE_SENSE = 'minimize'
TOLERANCE = 1e-6


def _real(value):
    if value is None or isinstance(value, (str, bytes)):
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def _integer(value):
    number = _real(value)
    if number is None or abs(number - round(number)) > TOLERANCE:
        return None
    return int(round(number))


def _leq(a, b):
    return a <= b + TOLERANCE + TOLERANCE * max(abs(a), abs(b))


def _arcs(data):
    return {(int(u), int(v)): a for a, (u, v) in enumerate(data['arcs'])}


def _read(data, solution):
    """The parent of each vertex and the arc entering it (None where invalid), with the issues found."""
    n = int(data['n'])
    raw = solution.get('parent') if isinstance(solution, dict) else None
    if not isinstance(raw, (list, tuple)):
        return None, None, ['parent must be a list with one entry per vertex.']
    if len(raw) != n:
        return None, None, [f'parent must have {n} entries, one per vertex; it has {len(raw)}.']
    issues = []
    if _integer(raw[0]) != -1:
        issues.append(f'parent[0] must be -1: the root 0 has no entering arc; got {raw[0]!r}.')
    arcs = _arcs(data)
    parent = [None] * n
    entering = [None] * n
    for v in range(1, n):
        u = _integer(raw[v])
        if u is None or not 0 <= u < n or u == v:
            issues.append(f'parent[{v}] must be the index of another vertex, 0 through {n - 1}; got {raw[v]!r}.')
            continue
        if (u, v) not in arcs:
            issues.append(f'Vertex {v} installs arc [{u}, {v}], which is not a candidate arc.')
            continue
        parent[v] = u
        entering[v] = arcs[u, v]
    return parent, entering, issues


def _tree_order(parent):
    """Vertices reached from the root through installed arcs, parents before children."""
    children = [[] for _ in parent]
    for v, u in enumerate(parent):
        if v and u is not None:
            children[u].append(v)
    order = [0]
    for v in order:
        order.extend(children[v])
    return order


def check_solution(data, solution):
    parent, entering, issues = _read(data, solution)
    if parent is None:
        return issues
    n = int(data['n'])
    demand = data['demand']
    capacity = data['capacity']
    order = _tree_order(parent)
    reached = set(order)
    cut = [v for v in range(1, n) if v not in reached and parent[v] is not None]
    if cut:
        issues.append(f'Vertices {cut} do not reach the root 0 through installed arcs: the installed arcs must form '
                      'an arborescence rooted at 0, since a vertex whose parent chain ends in a cycle or at an invalid '
                      'entry receives no flow from the root.')
    load = [_real(demand[v]) or 0.0 for v in range(n)]
    for v in reversed(order[1:]):
        load[parent[v]] += load[v]
    for v in order[1:]:
        a = entering[v]
        if not _leq(load[v], capacity[a]):
            issues.append(f'Arc [{parent[v]}, {v}] must carry the demand {load[v]:g} of the subtree of vertex {v}, '
                          f'above its capacity {capacity[a]:g}.')
    return issues


def solution_objective(data, solution):
    parent, entering, issues = _read(data, solution)
    if parent is None or issues:
        raise ValueError('The objective needs one valid installed arc entering each vertex other than the root.')
    return float(math.fsum(data['cost'][a] for a in entering[1:]))


def _grow(rng, n, demand, entering, capacity):
    """A random arborescence: attach vertices in random order under random tree vertices whose arc, and every arc
    above it, can carry the added demand."""
    parent = [-1] + [None] * (n - 1)
    arc_in = [None] * n
    load = [0.0] * n
    in_tree = [False] * n
    in_tree[0] = True
    remaining = list(range(1, n))
    while remaining:
        rng.shuffle(remaining)
        waiting = []
        for v in remaining:
            options = [(u, a) for u, a in entering[v] if in_tree[u] and demand[v] <= capacity[a]]
            rng.shuffle(options)
            choice = None
            for u, a in options:
                w = u
                while w != 0 and load[w] + demand[v] <= capacity[arc_in[w]]:
                    w = parent[w]
                if w == 0:
                    choice = (u, a)
                    break
            if choice is None:
                waiting.append(v)
                continue
            u, a = choice
            parent[v] = u
            arc_in[v] = a
            load[v] = demand[v]
            in_tree[v] = True
            w = u
            while w != 0:
                load[w] += demand[v]
                w = parent[w]
        if len(waiting) == len(remaining):
            return None
        remaining = waiting
    return parent


def random_solutions(data, seed, count):
    if count <= 0:
        return []
    rng = random.Random(seed)
    n = int(data['n'])
    demand = [_real(d) or 0.0 for d in data['demand']]
    capacity = [float(c) for c in data['capacity']]
    entering = [[] for _ in range(n)]
    for a, (u, v) in enumerate(data['arcs']):
        if 0 <= u < n and 0 < v < n and u != v:
            entering[v].append((u, a))
    solutions = []
    seen = set()
    for _ in range(20 * count + 20):
        if len(solutions) >= count:
            break
        parent = _grow(rng, n, demand, entering, capacity)
        if parent is None or tuple(parent) in seen:
            continue
        candidate = {'parent': parent}
        if check_solution(data, candidate):
            continue
        seen.add(tuple(parent))
        solutions.append(candidate)
    return solutions
