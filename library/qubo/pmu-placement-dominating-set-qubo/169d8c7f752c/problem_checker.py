import random


OBJECTIVE_SENSE = 'minimize'
ABS_TOL = 1e-6
REL_TOL = 1e-6


def _sequence(value):
    return isinstance(value, (list, tuple))


def _read_graph(data):
    issues = []
    n = data.get('num_buses')
    valid_count = type(n) is int and n >= 0
    if not valid_count:
        issues.append('num_buses must be a nonnegative integer.')
    branches = data.get('branches')
    if not _sequence(branches):
        return [], issues + ['branches must list the endpoint pairs.']

    closed = [{i} for i in range(n)] if valid_count else []
    for index, branch in enumerate(branches):
        if not _sequence(branch) or len(branch) != 2:
            issues.append(f'Branch {index} must have exactly two bus endpoints.')
            continue
        u, v = branch
        if not valid_count or any(type(i) is not int or not 0 <= i < n for i in branch):
            issues.append(f'Branch {index} must have two endpoints identifying buses in the grid.')
        elif u == v:
            issues.append(f'Branch {index} must join two distinct buses, but both endpoints are bus {u}.')
        else:
            closed[u].add(v)
            closed[v].add(u)
    return closed, issues


def check_objects(data):
    return _read_graph(data)[1]


def _binary(value):
    if not isinstance(value, (int, float)) or not -1 <= value <= 2:
        return False
    target = 0 if value < 0.5 else 1
    return abs(value - target) <= ABS_TOL + REL_TOL * max(abs(value), target)


def _check_vector(values, length, name, issues, check_bits=True):
    if not _sequence(values):
        issues.append(f'{name} must be a list with {length} entries.')
        return
    if len(values) != length:
        issues.append(f'{name} has {len(values)} entries and requires {length}.')
    if check_bits:
        for index, value in enumerate(values):
            if not _binary(value):
                issues.append(f'{name}[{index}] must be binary.')


def _solution_issues(closed, solution):
    if not isinstance(solution, dict):
        return ['The solution must contain pmu_placed and surplus_bits.']
    issues = []
    n = len(closed)
    _check_vector(solution.get('pmu_placed'), n, 'pmu_placed', issues)
    rows = solution.get('surplus_bits')
    _check_vector(rows, n, 'surplus_bits', issues, check_bits=False)
    if _sequence(rows):
        for i, (row, neighborhood) in enumerate(zip(rows, closed)):
            width = (len(neighborhood) - 1).bit_length()
            _check_vector(row, width, f'surplus_bits[{i}]', issues)
    return issues


def check_solution(data, solution):
    closed, issues = _read_graph(data)
    if issues:
        return issues
    return _solution_issues(closed, solution)


def solution_objective(data, solution):
    closed, issues = _read_graph(data)
    if not issues:
        issues = _solution_issues(closed, solution)
    if issues:
        raise ValueError(' '.join(issues))
    placed = solution['pmu_placed']
    energy = sum(placed)
    for i, row in enumerate(solution['surplus_bits']):
        observed_by = sum(placed[j] for j in closed[i])
        surplus = sum((1 << mu) * bit for mu, bit in enumerate(row))
        energy += 2 * (observed_by - 1 - surplus) ** 2
    return float(energy)


def random_solutions(data, seed, count):
    if count <= 0:
        return []
    closed, issues = _read_graph(data)
    if issues:
        raise ValueError(' '.join(issues))
    n = len(closed)
    if n == 0:
        return [{'pmu_placed': [], 'surplus_bits': []}]

    rng = random.Random(seed)
    order = list(range(n))
    rng.shuffle(order)
    placed = [0] * n
    observed = set()
    for i in order:
        if i not in observed:
            bus = rng.choice(sorted(closed[i]))
            placed[bus] = 1
            observed.update(closed[bus])

    widths = [(len(row) - 1).bit_length() for row in closed]
    flat = placed.copy()
    for neighborhood, width in zip(closed, widths):
        surplus = sum(placed[j] for j in neighborhood) - 1
        flat.extend((surplus >> mu) & 1 for mu in range(width))

    # Start with the zero-penalty assignment. An odd stride then visits every
    # binary assignment exactly once modulo the size of the assignment space.
    total_bits = len(flat)
    space = 1 << total_bits
    state = int(''.join(map(str, flat)), 2)
    stride = rng.getrandbits(total_bits) | 1
    results = []
    for _ in range(min(count, space)):
        bits = [int(c) for c in format(state, f'0{total_bits}b')]
        rows = []
        offset = n
        for width in widths:
            rows.append(bits[offset:offset + width])
            offset += width
        results.append({'pmu_placed': bits[:n], 'surplus_bits': rows})
        state = (state + stride) % space
    return results
