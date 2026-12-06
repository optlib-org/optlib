import random


OBJECTIVE_SENSE = 'minimize'


def check_objects(data):
    errors = []
    n = data.get('num_nodes')
    edges = data.get('edges')
    if not isinstance(edges, (list, tuple)):
        return ['The direct communication links must be supplied in edges.']
    valid_count = type(n) is int and n >= 0
    occurrences = {}
    for index, edge in enumerate(edges):
        label = f'edges[{index}]'
        if not isinstance(edge, (list, tuple)) or len(edge) != 2:
            errors.append(f'{label} must encode an undirected, one-hop link as a pair of node indices.')
            continue
        u, v = edge
        if type(u) is not int or type(v) is not int:
            errors.append(f'{label} must have two integer node indices.')
            continue
        if not valid_count or not (0 <= u < n and 0 <= v < n):
            errors.append(f'{label} must have both endpoints in the declared node range.')
        if u == v:
            errors.append(f'{label} is a loop at node {u}.')
        elif u > v:
            errors.append(f'{label} must store the smaller node index first.')
        pair = (min(u, v), max(u, v))
        occurrences.setdefault(pair, []).append(index)
    for pair, indices in occurrences.items():
        if len(indices) > 1:
            for index in indices:
                errors.append(f'edges[{index}] repeats the unordered link {pair}.')
    return errors


def _instance_errors(data):
    errors = check_objects(data)
    n = data.get('num_nodes')
    if type(n) is not int or n < 0:
        errors.append('num_nodes must be a nonnegative integer.')
    if data.get('hop_limit') != 2:
        errors.append('hop_limit must equal two.')
    return errors


def _nonadjacent_pairs(data):
    n = data['num_nodes']
    neighbors = [0] * n
    for u, v in data['edges']:
        neighbors[u] |= 1 << v
        neighbors[v] |= 1 << u
    for u in range(n):
        for v in range(u + 1, n):
            if not (neighbors[u] & (1 << v)):
                yield u, v, neighbors[u] & neighbors[v]


def _selection(data, solution):
    values = solution.get('relay_selected') if isinstance(solution, dict) else None
    if not isinstance(values, (list, tuple)):
        return 0, ['relay_selected must be a binary list in node order.']
    errors = []
    n = data['num_nodes']
    if len(values) != n:
        errors.append(f'relay_selected has {len(values)} entries. Expected {n}.')
    selected = 0
    for node, value in enumerate(values):
        if not isinstance(value, (bool, int, float)) or value not in (0, 1):
            errors.append(f'relay_selected[{node}] must equal zero or one.')
        elif node < n and value == 1:
            selected |= 1 << node
    return selected, errors


def check_solution(data, solution):
    errors = _instance_errors(data)
    if errors:
        return errors
    selected, errors = _selection(data, solution)
    if errors:
        return errors
    for u, v, common in _nonadjacent_pairs(data):
        if not (common & selected):
            errors.append(f'Nodes {u} and {v} have no direct link and no selected common neighbor.')
    return errors


def solution_objective(data, solution):
    selected, errors = _selection(data, solution)
    if errors:
        raise ValueError(' '.join(errors))
    return float(selected.bit_count())


def random_solutions(data, seed, count):
    if count <= 0 or _instance_errors(data):
        return []
    rng = random.Random(seed)
    n = data['num_nodes']
    full = (1 << n) - 1
    requirements = sorted({common for _, _, common in _nonadjacent_pairs(data)})
    if 0 in requirements:
        return []
    results = []
    seen = set()

    def record(mask):
        if mask not in seen:
            seen.add(mask)
            results.append({'relay_selected': [(mask >> node) & 1 for node in range(n)]})

    # Repair random starting sets by adding a common neighbor for each uncovered pair.
    for attempt in range(2 * count + 4):
        density = rng.random() if attempt else 0.0
        selected = sum(1 << node for node in range(n) if rng.random() < density)
        rng.shuffle(requirements)
        for common in requirements:
            if not (selected & common):
                candidates = common
                for _ in range(rng.randrange(common.bit_count())):
                    candidates &= candidates - 1
                selected |= candidates & -candidates
        record(selected)
        if len(results) == count:
            return results
        # A small solution space can cause repeated repairs to return the same sets.
        if attempt >= 3 and len(results) * 2 < attempt + 1:
            break

    # Enumerate feasible deletions in a seeded node order. Every subset has one deletion order.
    order = list(range(n))
    rng.shuffle(order)
    stack = [(full, 0)]
    while stack:
        mask, start = stack.pop()
        record(mask)
        if len(results) == count:
            break
        for position in range(n - 1, start - 1, -1):
            child = mask ^ (1 << order[position])
            if all(child & common for common in requirements):
                stack.append((child, position + 1))
    return results