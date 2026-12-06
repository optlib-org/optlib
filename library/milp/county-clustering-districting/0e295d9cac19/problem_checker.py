import math
import random


OBJECTIVE_SENSE = 'maximize'
ABS_TOL = 1e-6
REL_TOL = 1e-6


def _le(a, b):
    return a <= b or a - b <= ABS_TOL + REL_TOL * max(abs(a), abs(b))


def _equal(a, b):
    return _le(a, b) and _le(b, a)


def _finite(value):
    return isinstance(value, (int, float)) and math.isfinite(value)


def _sequence(value):
    return isinstance(value, (list, tuple))


def _binary(value):
    if _equal(value, 0):
        return 0
    if _equal(value, 1):
        return 1
    return value


def _reachable(start, members, graph):
    seen = {start}
    stack = [start]
    while stack:
        vertex = stack.pop()
        for neighbor in graph[vertex]:
            if neighbor in members and neighbor not in seen:
                seen.add(neighbor)
                stack.append(neighbor)
    return seen


def _edge_valid(edge, indices):
    if not _sequence(edge) or len(edge) != 2:
        return False
    a, b = edge
    try:
        return a != b and a in indices and b in indices
    except TypeError:
        return False


def _graph(data):
    counties = data['counties']
    indices = {county: i for i, county in enumerate(counties)}
    if len(indices) != len(counties) or len(counties) != data['county_count']:
        raise ValueError('The county identifiers do not represent the declared number of distinct counties.')
    graph = [set() for county in counties]
    for position, edge in enumerate(data['county_edges']):
        if not _edge_valid(edge, indices):
            raise ValueError(f'County adjacency edge {position} must join two distinct listed counties.')
        a, b = edge
        i, j = indices[a], indices[b]
        graph[i].add(j)
        graph[j].add(i)
    return graph


def check_solution(data, solution):
    try:
        graph = _graph(data)
    except (KeyError, TypeError, ValueError) as error:
        return [f'Cannot construct the county graph from the instance ({error}).']
    n = len(graph)
    counties = data['counties']
    populations = data.get('county_populations')
    if not _sequence(populations) or len(populations) != n or not all(_finite(p) for p in populations):
        return ['Population balance requires one finite population per county.']
    if not isinstance(solution, dict):
        return ['The solution must supply county_assignment and cluster_district_counts.']
    errors = []
    matrix = solution.get('county_assignment')
    counts = solution.get('cluster_district_counts')
    x = [[None] * n for i in range(n)]
    y = [None] * n
    if not _sequence(matrix) or len(matrix) != n:
        errors.append(f'county_assignment must have {n} county rows.')
    if not _sequence(counts) or len(counts) != n:
        errors.append(f'cluster_district_counts must have {n} entries.')
    for i, county in enumerate(counties):
        if _sequence(matrix) and i < len(matrix):
            row = matrix[i]
            if not _sequence(row) or len(row) != n:
                errors.append(f'County {county!r} must have {n} assignment entries.')
            if _sequence(row):
                for j, value in enumerate(row[:n]):
                    if _finite(value):
                        x[i][j] = _binary(value)
                    if x[i][j] not in (0, 1):
                        errors.append(f'Assignment of county {county!r} to root {counties[j]!r} must be binary.')
            if None not in x[i] and not _equal(sum(x[i]), 1):
                errors.append(f'County {county!r} must be assigned to exactly one cluster.')
        if _sequence(counts) and i < len(counts):
            value = counts[i]
            if _finite(value):
                nearest = round(value)
                y[i] = nearest if _equal(value, nearest) else value
            if y[i] is None or y[i] < 0 or y[i] != round(y[i]):
                errors.append(f'The district count at {county!r} must be a nonnegative integer.')
    if None not in y and not _equal(sum(y), data['district_count']):
        errors.append(f'The district counts must sum to {data["district_count"]}.')
    for j, root in enumerate(counties):
        diagonal = x[j][j]
        column = [row[j] for row in x]
        for i, value in enumerate(column):
            if value is None:
                continue
            if diagonal is not None and not _le(value, diagonal):
                errors.append(f'County {counties[i]!r} has an assignment exceeding the root indicator at {root!r}.')
            if i < j and not _le(value, 0):
                errors.append(f'County {counties[i]!r} precedes its proposed root {root!r}.')
        if y[j] is not None:
            if diagonal == 1 and not _le(1, y[j]):
                errors.append(f'Selected root {root!r} must receive at least one district.')
            if diagonal == 0 and not _equal(y[j], 0):
                errors.append(f'Unused root {root!r} must receive zero districts.')
        if None in column:
            continue
        if diagonal == 1:
            members = {i for i, value in enumerate(column) if value == 1}
            unreachable = members - _reachable(j, members, graph)
            if unreachable:
                missing = [counties[i] for i in sorted(unreachable)]
                errors.append(f'Counties {missing!r} cannot reach root {root!r} within its cluster.')
        if y[j] is not None:
            population = sum(p * value for p, value in zip(populations, column))
            lower = data['min_district_population'] * y[j]
            upper = data['max_district_population'] * y[j]
            if not _le(lower, population):
                errors.append(f'Population {population} at root {root!r} is below {lower}.')
            if not _le(population, upper):
                errors.append(f'Population {population} at root {root!r} exceeds {upper}.')
    return errors


def solution_objective(data, solution):
    x = solution['county_assignment']
    return float(sum(x[j][j] for j in range(data['county_count'])))


def check_objects(data):
    errors = []
    counties = data.get('counties')
    if not _sequence(counties):
        return ['County objects cannot be identified without the ordered county list.']
    indices = {county: i for i, county in enumerate(counties)}
    n = len(counties)
    if len(indices) != n or data.get('county_count') != n:
        errors.append('The county identifiers must represent the declared number of distinct counties.')
    cells = [set() for county in counties]
    tract_counts = [0] * n
    totals = [0] * n
    geometry_known = [True] * n
    population_known = [True] * n
    owner = {}
    tracts = data.get('tracts')
    if _sequence(tracts):
        for tract in tracts:
            if not _sequence(tract) or len(tract) < 3:
                geometry_known = [False] * n
                population_known = [False] * n
                continue
            county = tract[2]
            if county not in indices:
                continue
            i = indices[county]
            tract_counts[i] += 1
            if len(tract) > 4 and _finite(tract[4]):
                totals[i] += tract[4]
            else:
                population_known[i] = False
            row, col = tract[:2]
            if not isinstance(row, int) or not isinstance(col, int):
                geometry_known[i] = False
                continue
            point = (row, col)
            if point in owner and owner[point] != i:
                geometry_known[i] = False
                geometry_known[owner[point]] = False
            owner[point] = i
            cells[i].add(point)
    borders = set()
    for (row, col), i in owner.items():
        for neighbor in ((row + 1, col), (row, col + 1)):
            j = owner.get(neighbor)
            if j is not None and j != i:
                borders.add((min(i, j), max(i, j)))
    populations = data.get('county_populations')
    for i, county in enumerate(counties):
        if not cells[i] or not geometry_known[i]:
            errors.append(f'County {county!r} lacks unambiguous tract geometry to verify contiguity.')
        else:
            start = next(iter(cells[i]))
            seen = {start}
            stack = [start]
            while stack:
                row, col = stack.pop()
                for cell in ((row - 1, col), (row + 1, col), (row, col - 1), (row, col + 1)):
                    if cell in cells[i] and cell not in seen:
                        seen.add(cell)
                        stack.append(cell)
            if len(seen) != len(cells[i]):
                errors.append(f'County {county!r} has disconnected constituent tracts.')
        population = populations[i] if _sequence(populations) and i < len(populations) else None
        if not _finite(population) or not _le(0, population):
            errors.append(f'County {county!r} requires a finite nonnegative population.')
        if not tract_counts[i] or not population_known[i] or not _finite(population):
            errors.append(f'County {county!r} lacks the population data needed to check its tract sum.')
        elif not _equal(population, totals[i]):
            errors.append(f'County {county!r} has population {population} and tract population sum {totals[i]}.')
    edges = data.get('county_edges')
    if not _sequence(edges):
        errors.append('County adjacency edge objects cannot be checked without the edge list.')
        return errors
    for position, edge in enumerate(edges):
        if not _edge_valid(edge, indices):
            errors.append(f'County adjacency edge {position} {edge!r} must join two distinct listed counties.')
            continue
        i, j = (indices[county] for county in edge)
        if (min(i, j), max(i, j)) not in borders:
            errors.append(f'County adjacency edge {position} {edge!r} lacks evidence of a shared side or a documented connectivity repair.')
    return errors


def _district_range(population, k, lower, upper):
    # Both population inequalities are monotone in the integer allocation.
    left, right = 1, k + 1
    while left < right:
        mid = (left + right) // 2
        if _le(population, upper * mid):
            right = mid
        else:
            left = mid + 1
    minimum = left
    left, right = 0, k
    while left < right:
        mid = (left + right + 1) // 2
        if _le(lower * mid, population):
            left = mid
        else:
            right = mid - 1
    return minimum, left


def _allocate(ranges, k, rng):
    low = sum(a for a, b in ranges)
    high = sum(b for a, b in ranges)
    if not low <= k <= high or any(a > b for a, b in ranges):
        return None
    order = list(range(len(ranges)))
    rng.shuffle(order)
    counts = [0] * len(order)
    remaining = k
    for i in order:
        a, b = ranges[i]
        low -= a
        high -= b
        counts[i] = rng.randint(max(a, remaining - high), min(b, remaining - low))
        remaining -= counts[i]
    return counts


def _cut(group, districts, graph, populations, limits, rng):
    if len(group) < 2 or districts < 2:
        return None
    total = sum(populations[i] for i in group)

    def allocation(population):
        a, b = limits(population)
        c, d = limits(total - population)
        low = max(a, districts - d)
        high = min(b, districts - c)
        return rng.randint(low, high) if low <= high else None

    vertices = sorted(group)
    if len(vertices) <= 10:
        # Fix the first vertex on one side and try each nontrivial bipartition once.
        masks = list(range(1, 1 << (len(vertices) - 1)))
        rng.shuffle(masks)
        for mask in masks:
            side = {v for bit, v in enumerate(vertices[1:]) if mask & (1 << bit)}
            size = allocation(sum(populations[i] for i in side))
            if size is None or _reachable(min(side), side, graph) != side:
                continue
            other = group - side
            if _reachable(vertices[0], other, graph) == other:
                return [(side, size), (other, districts - size)]
        return None
    # Cutting a spanning-tree edge leaves both pieces connected in the county graph.
    start = rng.choice(vertices)
    parent = {start: None}
    children = {v: [] for v in vertices}
    order = []
    stack = [start]
    while stack:
        v = stack.pop()
        order.append(v)
        neighbors = sorted(graph[v].intersection(group).difference(parent))
        rng.shuffle(neighbors)
        for w in neighbors:
            parent[w] = v
            children[v].append(w)
            stack.append(w)
    weights = {v: populations[v] for v in vertices}
    for v in reversed(order[1:]):
        weights[parent[v]] += weights[v]
    candidates = order[1:]
    rng.shuffle(candidates)
    for v in candidates:
        size = allocation(weights[v])
        if size is None:
            continue
        side = {v}
        stack = [v]
        while stack:
            descendants = children[stack.pop()]
            side.update(descendants)
            stack.extend(descendants)
        return [(side, size), (group - side, districts - size)]
    return None


def random_solutions(data, seed, count):
    if count <= 0:
        return []
    rng = random.Random(seed)
    graph = _graph(data)
    n = len(graph)
    k = data['district_count']
    populations = data['county_populations']
    lower = data['min_district_population']
    upper = data['max_district_population']
    cache = {}

    def limits(population):
        if population not in cache:
            cache[population] = _district_range(population, k, lower, upper)
        return cache[population]

    components = []
    remaining = set(range(n))
    while remaining:
        component = _reachable(min(remaining), remaining, graph)
        remaining.difference_update(component)
        components.append(component)
    ranges = [limits(sum(populations[i] for i in component)) for component in components]
    results = []
    seen = set()

    def record(groups):
        roots = [0] * n
        sizes = [0] * n
        for members, districts in groups:
            root = min(members)
            sizes[root] = districts
            for i in members:
                roots[i] = root
        key = (tuple(roots), tuple(sizes))
        if key in seen:
            return
        seen.add(key)
        matrix = [[0] * n for i in range(n)]
        for i, root in enumerate(roots):
            matrix[i][root] = 1
        candidate = {'county_assignment': matrix, 'cluster_district_counts': sizes}
        if not check_solution(data, candidate):
            results.append(candidate)

    for attempt in range(max(32, 12 * count)):
        allocation = _allocate(ranges, k, rng)
        if allocation is None:
            break
        groups = list(zip(components, allocation))
        history = [groups]
        while len(groups) < min(k, n):
            indices = list(range(len(groups)))
            rng.shuffle(indices)
            for i in indices:
                members, districts = groups[i]
                pieces = _cut(members, districts, graph, populations, limits, rng)
                if pieces is not None:
                    groups = groups[:i] + pieces + groups[i + 1:]
                    history.append(groups)
                    break
            else:
                break
        rng.shuffle(history)
        for groups in history:
            record(groups)
            if len(results) >= count:
                return results
        if len(components) == min(n, k) and all(a == b for a, b in ranges):
            break
    return results
