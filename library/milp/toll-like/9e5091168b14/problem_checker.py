import random
from collections import deque


OBJECTIVE_SENSE = 'minimize'


def _array(value):
    return isinstance(value, (list, tuple))


def _count(value):
    return type(value) is int and value >= 0


def _binary(value):
    return isinstance(value, (int, float)) and value in (0, 1)


def check_objects(data):
    errors = []
    n = data.get('num_vertices')
    m = data.get('num_edges')
    pairs = data.get('edge_endpoints')
    signs = data.get('edge_signs')
    if not _count(n):
        errors.append('num_vertices must be a nonnegative integer.')
    if not _count(m):
        errors.append('num_edges must be a nonnegative integer.')
    if not _array(pairs):
        errors.append('edge_endpoints must be an indexed array of endpoint pairs.')
        pairs = ()
    if not _array(signs):
        errors.append('edge_signs must be an indexed array of signs.')
        signs = ()

    for e in range(max(m if _count(m) else 0, len(pairs), len(signs))):
        defects = []
        if _count(m) and e >= m:
            defects.append('index lies outside the declared edge count')
        pair = pairs[e] if e < len(pairs) else None
        if not _array(pair) or len(pair) != 2:
            defects.append('requires two endpoint identifiers')
        elif not _count(n) or any(type(v) is not int or not 0 <= v < n for v in pair):
            defects.append('both endpoints must identify declared vertices')
        sign = signs[e] if e < len(signs) else None
        if type(sign) not in (int, float) or sign not in (-1, 1):
            defects.append('requires one sign of +1 or -1 at the matching index')
        if defects:
            errors.append(f'Signed edge {e}: ' + ', '.join(defects) + '.')
    return errors


def _decisions(solution, field, size, errors):
    values = solution.get(field)
    if not _array(values):
        errors.append(f'{field} must be an indexed array of {size} binary values.')
        return ()
    if len(values) != size:
        errors.append(f'{field} has {len(values)} entries and requires {size}.')
    for i, value in enumerate(values):
        if not _binary(value):
            errors.append(f'{field}[{i}] must equal 0 or 1.')
    return values


def check_solution(data, solution):
    errors = check_objects(data)
    if errors:
        return errors
    if not isinstance(solution, dict):
        return ['The solution must contain vertex_colors and deleted_edges arrays.']
    colors = _decisions(solution, 'vertex_colors', data['num_vertices'], errors)
    deleted = _decisions(solution, 'deleted_edges', data['num_edges'], errors)
    for e, (u, v) in enumerate(data['edge_endpoints']):
        if e >= len(deleted) or not _binary(deleted[e]) or deleted[e] == 1:
            continue
        if max(u, v) >= len(colors) or not (_binary(colors[u]) and _binary(colors[v])):
            continue
        same = colors[u] == colors[v]
        if data['edge_signs'][e] == 1 and not same:
            errors.append(f'Retained positive edge {e} requires equal colors on vertices {u} and {v}.')
        elif data['edge_signs'][e] == -1 and same:
            errors.append(f'Retained negative edge {e} requires different colors on vertices {u} and {v}.')
    return errors


def solution_objective(data, solution):
    errors = []
    deleted = _decisions(solution, 'deleted_edges', data['num_edges'], errors)
    if errors:
        raise ValueError(' '.join(errors))
    return float(sum(int(flag) for flag in deleted))


def _variants(data, colors, rng, extra_deletions):
    deleted = [0] * data['num_edges']
    optional = []
    for e, (u, v) in enumerate(data['edge_endpoints']):
        wants_equal = data['edge_signs'][e] == 1
        if (colors[u] == colors[v]) != wants_equal:
            deleted[e] = 1
        else:
            optional.append(e)
            if extra_deletions:
                deleted[e] = rng.getrandbits(1)
    yield {'vertex_colors': colors.copy(), 'deleted_edges': deleted.copy()}

    rng.shuffle(optional)
    # Gray-code order visits each other subset by toggling one optional edge.
    for step in range(1, 1 << len(optional)):
        position = (step & -step).bit_length() - 1
        deleted[optional[position]] ^= 1
        yield {'vertex_colors': colors.copy(), 'deleted_edges': deleted.copy()}


def random_solutions(data, seed, count):
    if count <= 0:
        return []
    errors = check_objects(data)
    if errors:
        raise ValueError(' '.join(errors))
    rng = random.Random(seed)
    n = data['num_vertices']
    coloring_count = 1 << n
    mask = coloring_count - 1
    coloring = rng.getrandbits(n)
    # An odd stride visits every coloring once modulo 2**n.
    stride = rng.getrandbits(n) | 1
    results = []
    pending = deque()
    for i in range(min(count, coloring_count)):
        colors = [(coloring >> v) & 1 for v in range(n)]
        variants = _variants(data, colors, rng, extra_deletions=bool(i % 2))
        results.append(next(variants))
        if count > coloring_count:
            pending.append(variants)
        coloring = (coloring + stride) & mask
    while pending and len(results) < count:
        variants = pending.popleft()
        candidate = next(variants, None)
        if candidate is not None:
            results.append(candidate)
            pending.append(variants)
    return results
