import math
import random
from itertools import combinations

OBJECTIVE_SENSE = 'minimize'
ABS_TOL = 1e-6
REL_TOL = 1e-6


def _sequence(value):
    return isinstance(value, (list, tuple))


def _layers(data):
    layers = data.get('layer_vertices') if isinstance(data, dict) else None
    if not _sequence(layers) or len(layers) != 2 or not all(_sequence(layer) for layer in layers):
        return None
    return layers


def _close(value, target):
    return abs(value - target) <= ABS_TOL + REL_TOL * max(abs(value), abs(target))


def check_objects(data):
    edges = data.get('edges') if isinstance(data, dict) else None
    if not _sequence(edges):
        return ['The edges field must provide a list of bipartite edges.']
    layers = _layers(data)
    errors = []
    for number, edge in enumerate(edges):
        if not _sequence(edge) or len(edge) != 2:
            errors.append(f'Edge {number} must have one endpoint index on each of the two layers.')
            continue
        if layers is None:
            errors.append(f'Edge {number} lacks the two vertex lists needed to identify its endpoints.')
            continue
        invalid = []
        for layer, index in enumerate(edge):
            vertices = layers[layer]
            if type(index) is not int or not 0 <= index < len(vertices) or vertices[index] is None:
                invalid.append(str(layer))
        if invalid:
            errors.append(f'Edge {number} has no valid endpoint on layer ' + ' and '.join(invalid) + '.')
    return errors


def check_solution(data, solution):
    layers = _layers(data)
    if layers is None:
        return ['Checking the vertex orders requires two vertex lists.']
    precedes = solution.get('precedes') if isinstance(solution, dict) else None
    if not _sequence(precedes):
        return ['The solution must provide precedes for both layers.']
    errors = []
    if len(precedes) != 2:
        errors.append(f'Expected two layer orders, received {len(precedes)}.')
    for layer, vertices in enumerate(layers):
        n = len(vertices)
        if layer >= len(precedes) or not _sequence(precedes[layer]):
            errors.append(f'Layer {layer} is missing its ordering rows.')
            continue
        rows = precedes[layer]
        if len(rows) != n:
            errors.append(f'Layer {layer} requires {n} ordering rows, received {len(rows)}.')
        values = {}
        for i, row in enumerate(rows[:n]):
            if not _sequence(row):
                errors.append(f'Layer {layer}, row {i} must be a sequence of ordering decisions.')
                continue
            expected = n - i - 1
            if len(row) != expected:
                errors.append(f'Layer {layer}, row {i} requires {expected} decisions, received {len(row)}.')
            for j, value in enumerate(row[:expected], start=i + 1):
                if not isinstance(value, (int, float)) or value < -1 or value > 2 or not math.isfinite(value):
                    errors.append(f'Layer {layer}, pair ({i}, {j}) requires a finite binary value.')
                    continue
                values[i, j] = value
                if not (_close(value, 0) or _close(value, 1)):
                    errors.append(f'Layer {layer}, pair ({i}, {j}) violates binarity.')
        for i, j, k in combinations(range(n), 3):
            if (i, j) in values and (j, k) in values and (i, k) in values:
                lhs = values[i, j] + values[j, k] - values[i, k]
                if lhs < 0 and not _close(lhs, 0):
                    errors.append(f'Layer {layer}, triple ({i}, {j}, {k}) violates the lower transitivity bound.')
                elif lhs > 1 and not _close(lhs, 1):
                    errors.append(f'Layer {layer}, triple ({i}, {j}, {k}) violates the upper transitivity bound.')
    return errors


def _before(rows, i, j):
    if i < j:
        return rows[i][j - i - 1] > 0.5
    return rows[j][i - j - 1] <= 0.5


def solution_objective(data, solution):
    first, second = solution['precedes']
    crossings = 0
    for (i, a), (j, b) in combinations(data['edges'], 2):
        if i != j and a != b and _before(first, i, j) != _before(second, a, b):
            crossings += 1
    return float(crossings)


def _ordering_rows(n, rank):
    available = list(range(n))
    position = [0] * n
    for place in range(n):
        rank, index = divmod(rank, n - place)
        vertex = available.pop(index)
        position[vertex] = place
    return [[int(position[i] < position[j]) for j in range(i + 1, n)] for i in range(n)]


def random_solutions(data, seed, count):
    left, right = map(len, data['layer_vertices'])
    right_orders = math.factorial(right)
    remaining = math.factorial(left) * right_orders
    rng = random.Random(seed)
    replacements = {}
    solutions = []
    for _ in range(min(count, remaining)):
        # Draw a rank without replacement by swapping its slot with the last active slot.
        slot = rng.randrange(remaining)
        rank = replacements.get(slot, slot)
        remaining -= 1
        last_rank = replacements.pop(remaining, remaining)
        if slot != remaining:
            replacements[slot] = last_rank
        left_rank, right_rank = divmod(rank, right_orders)
        solutions.append({'precedes': [_ordering_rows(left, left_rank), _ordering_rows(right, right_rank)]})
    return solutions
