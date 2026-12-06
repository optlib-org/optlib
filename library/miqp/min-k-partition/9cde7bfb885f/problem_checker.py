import math
import random


OBJECTIVE_SENSE = 'minimize'
ABS_TOL = 1e-6
REL_TOL = 1e-6


def _close(value, target):
    return math.isfinite(value) and abs(value - target) <= ABS_TOL + REL_TOL * abs(target)


def _finite_number(value):
    if not isinstance(value, (int, float)):
        return False
    try:
        return math.isfinite(value)
    except OverflowError:
        return False


def check_solution(data, solution):
    n = data['num_vertices']
    k = data['max_parts']
    rows = solution.get('vertex_assignment') if isinstance(solution, dict) else None
    if not isinstance(rows, (list, tuple)):
        return ['vertex_assignment must be an array with one row per vertex.']

    issues = []
    if len(rows) != n:
        issues.append(f'vertex_assignment has {len(rows)} rows but the graph has {n} vertices.')
    for i, row in enumerate(rows[:n], start=1):
        if not isinstance(row, (list, tuple)) or len(row) != k:
            issues.append(f'Vertex {i} must have exactly {k} entries for the available part labels.')
            continue
        all_finite = True
        selected = 0
        for p, value in enumerate(row, start=1):
            if not _finite_number(value):
                issues.append(f'Vertex {i}, part {p} requires a finite binary value.')
                all_finite = False
            elif _close(value, 1):
                selected += 1
            elif not _close(value, 0):
                issues.append(f'Vertex {i}, part {p} has a nonbinary assignment.')
        if all_finite and (selected != 1 or not _close(sum(map(float, row)), 1)):
            issues.append(f'Vertex {i} must belong to exactly one part and its assignment row must sum to 1.')
    return issues


def solution_objective(data, solution):
    rows = solution['vertex_assignment']
    k = data['max_parts']
    edges = data['edges']
    weights = data['edge_weights']
    if len(weights) != len(edges):
        raise ValueError('Each edge requires one aligned weight.')
    return math.fsum(
        weights[e] * math.fsum(rows[i - 1][p] * rows[j - 1][p] for p in range(k))
        for e, (i, j) in enumerate(edges)
    )


def random_solutions(data, seed, count):
    n = data['num_vertices']
    k = data['max_parts']
    rng = random.Random(seed)
    remaining = k ** n
    solutions = []
    moved = {}
    # Sample assignment numbers without replacement using a sparse partial shuffle.
    for _ in range(min(count, remaining)):
        slot = rng.randrange(remaining)
        number = moved.get(slot, slot)
        remaining -= 1
        last = moved.pop(remaining, remaining)
        if slot != remaining:
            moved[slot] = last
        rows = []
        for _ in range(n):
            number, part = divmod(number, k)
            row = [0] * k
            row[part] = 1
            rows.append(row)
        solutions.append({'vertex_assignment': rows})
    return solutions


def check_objects(data):
    edges = data.get('edges')
    if not isinstance(edges, (list, tuple)):
        return ['The edges field must supply the undirected edge list.']
    n = data.get('num_vertices')
    issues = []
    seen = set()
    for e, edge in enumerate(edges):
        if not isinstance(edge, (list, tuple)) or len(edge) != 2:
            issues.append(f'edges[{e}] must supply exactly two endpoint labels.')
            continue
        i, j = edge
        if type(i) is not int or type(j) is not int:
            issues.append(f'edges[{e}] must have integer vertex labels.')
            continue
        name = f'edges[{e}] ({i}, {j})'
        if type(n) is not int or n < 0:
            issues.append(f'{name} requires a valid num_vertices to establish endpoint membership.')
        elif not (1 <= i <= n and 1 <= j <= n):
            issues.append(f'{name} has an endpoint outside the vertex range 1 through {n}.')
        if i == j:
            issues.append(f'{name} must join two distinct vertices.')
        elif i > j:
            issues.append(f'{name} must list the smaller endpoint first.')
        pair = (min(i, j), max(i, j))
        if pair in seen:
            issues.append(f'{name} repeats an undirected edge already listed.')
        seen.add(pair)
    return issues
