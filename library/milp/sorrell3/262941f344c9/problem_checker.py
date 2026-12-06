import random


OBJECTIVE_SENSE = 'maximize'


def check_solution(data, solution):
    n = data['num_vertices']
    if not isinstance(solution, dict) or 'selected_vertices' not in solution:
        return ['The solution must provide selected_vertices.']
    values = solution['selected_vertices']
    if not isinstance(values, (list, tuple)):
        return ['selected_vertices must be a vector in vertex identifier order.']

    issues = []
    if len(values) != n:
        issues.append(f'Expected {n} vertex indicators, received {len(values)}.')

    selected = set()
    for vertex in range(min(n, len(values))):
        value = values[vertex]
        if not isinstance(value, (int, float)) or value not in (0, 1):
            issues.append(f'The indicator for vertex {vertex} must be 0 or 1.')
        elif value == 1:
            selected.add(vertex)

    for u, v in data['graph']:
        if u in selected and v in selected:
            issues.append(f'Both endpoints of edge ({u}, {v}) are selected.')
    return issues


def solution_objective(data, solution):
    values = solution['selected_vertices']
    return float(sum(values[v] == 1 for v in range(data['num_vertices'])))


def random_solutions(data, seed, count):
    if count <= 0:
        return []
    rng = random.Random(seed)
    n = data['num_vertices']
    order = list(range(n))
    rng.shuffle(order)
    position = {vertex: i for i, vertex in enumerate(order)}
    neighbors = [0] * n
    for u, v in data['graph']:
        i, j = position[u], position[v]
        neighbors[i] |= 1 << j
        neighbors[j] |= 1 << i

    # Each pending branch stores selected vertices and vertices still eligible.
    pending = [(0, (1 << n) - 1)]
    results = []
    while pending and len(results) < count:
        index = rng.randrange(len(pending))
        pending[index], pending[-1] = pending[-1], pending[index]
        selected, eligible = pending.pop()
        while eligible:
            bit = eligible & -eligible
            i = bit.bit_length() - 1
            remaining = eligible ^ bit
            exclude = (selected, remaining)
            include = (selected | bit, remaining & ~neighbors[i])
            if rng.getrandbits(1):
                pending.append(exclude)
                selected, eligible = include
            else:
                pending.append(include)
                selected, eligible = exclude

        values = [0] * n
        while selected:
            bit = selected & -selected
            values[order[bit.bit_length() - 1]] = 1
            selected ^= bit
        results.append({'selected_vertices': values})
    return results