import math
import random
import numpy as np


OBJECTIVE_SENSE = 'minimize'


def _edges(data):
    parameters = data.get('graph_parameters', {})
    if parameters.get('geometric', False):
        points = data['vertex_positions']
        radius_squared = parameters['radius'] ** 2
        for i in range(data['num_vertices']):
            x, y = points[i]
            for j in range(i + 1, data['num_vertices']):
                dx = x - points[j][0]
                dy = y - points[j][1]
                if dx * dx + dy * dy <= radius_squared:
                    yield i, j
    else:
        yield from data['edges']


def _selection(data, solution):
    n = data['num_vertices']
    values = solution.get('selected_vertices') if isinstance(solution, dict) else None
    if not isinstance(values, (list, tuple, np.ndarray)):
        return None, ['selected_vertices must be an array.']
    if isinstance(values, np.ndarray) and values.ndim != 1:
        return None, ['selected_vertices must be one-dimensional.']
    if len(values) != n:
        return None, [f'selected_vertices has length {len(values)}. Expected {n}.']

    bits = []
    errors = []
    for i, value in enumerate(values):
        bit = None
        if isinstance(value, (int, float, np.integer, np.floating, np.bool_)):
            if -1e-6 <= value <= 1e-6:
                bit = 0
            elif 1.0 - 2e-6 <= value <= 1.0 + 2e-6:
                bit = 1
        bits.append(bit)
        if bit is None:
            errors.append(f'selected_vertices[{i}] must be a binary value within tolerance.')
    return bits, errors


def check_solution(data, solution):
    bits, errors = _selection(data, solution)
    if bits is not None:
        for i, j in _edges(data):
            if bits[i] == 0 and bits[j] == 0:
                errors.append(f'Edge [{i}, {j}] has no selected endpoint.')
    return errors


def solution_objective(data, solution):
    bits, errors = _selection(data, solution)
    if errors:
        raise ValueError(' '.join(errors))
    weight = math.fsum(data['vertex_weights'][i] for i, bit in enumerate(bits) if bit)
    uncovered = sum(bits[i] == 0 and bits[j] == 0 for i, j in _edges(data))
    return float(weight + data['penalty'] * uncovered)


def random_solutions(data, seed, count):
    if count <= 0:
        return []
    rng = random.Random(seed)
    n = data['num_vertices']
    neighbors = [0] * n
    for i, j in _edges(data):
        neighbors[i] |= 1 << j
        neighbors[j] |= 1 << i

    # Each mask records omitted vertices. It represents a cover exactly when
    # those vertices form an independent set.
    seen = set()
    solutions = []

    def record(omitted):
        if omitted in seen:
            return False
        seen.add(omitted)
        selected = [1 - ((omitted >> i) & 1) for i in range(n)]
        solutions.append({'selected_vertices': selected})
        return True

    order = list(range(n))
    repeats = 0
    while len(solutions) < count and repeats < 12:
        rng.shuffle(order)
        omission_probability = rng.random()
        omitted = 0
        for i in order:
            if not (neighbors[i] & omitted) and rng.random() < omission_probability:
                omitted |= 1 << i
        if record(omitted):
            repeats = 0
        else:
            repeats += 1

    if len(solutions) < count:
        # Enumerate the remaining possibilities without retrying random draws.
        # Each child adds a vertex after every previously omitted vertex.
        record(0)
        stack = [(0, (1 << n) - 1)]
        while stack and len(solutions) < count:
            omitted, candidates = stack.pop()
            if not candidates:
                continue
            bit = candidates & -candidates
            remaining = candidates ^ bit
            vertex = bit.bit_length() - 1
            child = omitted | bit
            record(child)
            stack.append((omitted, remaining))
            stack.append((child, remaining & ~neighbors[vertex]))
    return solutions
