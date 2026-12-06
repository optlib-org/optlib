import math
import random
from itertools import combinations

import numpy as np


OBJECTIVE_SENSE = 'minimize'
ABS_TOL = 1e-6
REL_TOL = 1e-6


def _is_vector(value):
    return isinstance(value, (list, tuple)) or (isinstance(value, np.ndarray) and value.ndim == 1)


def _number(value):
    if not isinstance(value, (int, float, np.integer, np.floating, np.bool_)):
        return None
    try:
        value = float(value)
    except OverflowError:
        return None
    return value if math.isfinite(value) else None


def _close(value, target):
    return abs(value - target) <= ABS_TOL + REL_TOL * max(abs(value), abs(target))


def _bit(value):
    if value is not None:
        if _close(value, 0.0):
            return 0
        if _close(value, 1.0):
            return 1
    return None


def check_solution(data, solution):
    n = len(data['vertices'])
    vector = solution.get('selected_vertices') if isinstance(solution, dict) else None
    if not _is_vector(vector):
        return ['selected_vertices must be a binary vector in vertex order.']

    issues = []
    if len(vector) != n:
        issues.append(f'selected_vertices has {len(vector)} entries for {n} vertices.')
    values = [_number(entry) for entry in vector[:n]]
    for i, value in enumerate(values):
        if _bit(value) is None:
            issues.append(f'selected_vertices[{i}] must be a finite binary value.')

    for i, j in data['edges']:
        if i >= len(values) or j >= len(values):
            continue
        left, right = values[i], values[j]
        if left is None or right is None:
            continue
        total = left + right
        if total > 1.0 and (not math.isfinite(total) or not _close(total, 1.0)):
            issues.append(f'Edge ({i}, {j}) has endpoint sum {total}, exceeding 1.')
    return issues


def solution_objective(data, solution):
    n = len(data['vertices'])
    vector = solution['selected_vertices']
    if not _is_vector(vector) or len(vector) != n:
        raise ValueError('Expected one binary entry per vertex.')
    selected = []
    for i, entry in enumerate(vector):
        bit = _bit(_number(entry))
        if bit is None:
            raise ValueError(f'selected_vertices[{i}] has no binary interpretation.')
        if bit:
            selected.append(i)

    terms = [data['linear_costs'][i] for i in selected]
    for i, j in combinations(selected, 2):
        row_start = i * (2 * n - i - 1) // 2
        terms.append(data['quadratic_costs'][row_start + j - i - 1])
    return math.fsum(terms)


def _is_index(value):
    return isinstance(value, (int, np.integer)) and not isinstance(value, (bool, np.bool_))


def check_objects(data):
    edges = data.get('edges')
    if not isinstance(edges, (list, tuple, np.ndarray)) or (isinstance(edges, np.ndarray) and edges.ndim == 0):
        return ['The edges collection is missing or unreadable.']
    vertices = data.get('vertices')
    vertex_ids = set()
    if _is_vector(vertices):
        vertex_ids = {int(v) for v in vertices if _is_index(v) and 0 <= v < len(vertices)}

    issues = []
    occurrences = {}
    for k, edge in enumerate(edges):
        if not _is_vector(edge) or len(edge) != 2:
            issues.append(f'Edge edges[{k}] must have exactly two endpoints.')
            continue
        i, j = edge
        if not (_is_index(i) and _is_index(j)):
            issues.append(f'Edge edges[{k}] must identify both endpoints by integer vertex indices.')
            continue
        i, j = int(i), int(j)
        if i not in vertex_ids or j not in vertex_ids:
            issues.append(f'Edge edges[{k}] ({i}, {j}) must reference two vertices in the graph.')
        if i == j:
            issues.append(f'Edge edges[{k}] ({i}, {j}) must have distinct endpoints.')
        pair = (min(i, j), max(i, j))
        occurrences.setdefault(pair, []).append(k)

    for pair, positions in occurrences.items():
        if len(positions) > 1:
            for k in positions:
                issues.append(f'Edge edges[{k}] repeats the unordered pair {pair}.')
    return issues


def random_solutions(data, seed, count):
    if count <= 0:
        return []
    rng = random.Random(seed)
    n = len(data['vertices'])
    neighbors = [set() for _ in range(n)]
    for i, j in data['edges']:
        neighbors[i].add(j)
        neighbors[j].add(i)

    results = []
    seen = set()

    def record(selected):
        key = frozenset(selected)
        if key not in seen:
            seen.add(key)
            results.append({'selected_vertices': [int(i in key) for i in range(n)]})

    order = list(range(n))
    for attempt in range(min(2 * count + 4, 256)):
        rng.shuffle(order)
        probability = 1.0 if attempt % 3 == 0 else rng.random()
        selected = set()
        for i in order:
            if rng.random() < probability and neighbors[i].isdisjoint(selected):
                selected.add(i)
        record(selected)
        if len(results) == count:
            return results

    # Each stable set has a unique construction in increasing order of position.
    # A stack frame contains only vertices compatible with the selected prefix.
    record(())
    stack = [((), order.copy())]
    while stack and len(results) < count:
        prefix, candidates = stack[-1]
        if not candidates:
            stack.pop()
            continue
        vertex = candidates.pop()
        extended = prefix + (vertex,)
        record(extended)
        compatible = [i for i in candidates if i not in neighbors[vertex]]
        if compatible:
            stack.append((extended, compatible))
    return results
