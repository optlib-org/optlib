import math
import random

OBJECTIVE_SENSE = 'minimize'


def _positive_integer(value):
    return type(value) is int and value >= 1


def _valid_cost(value):
    if type(value) is int:
        return value >= 0
    return type(value) is float and math.isfinite(value) and value >= 0


def check_objects(data):
    n = data.get('matrix_order')
    costs = data.get('service_costs')
    if not isinstance(costs, (list, tuple)):
        return ['service_costs must contain a square matrix of facility rows.']
    issues = []
    if not _positive_integer(n):
        issues.append('The dimensions of service_costs require a positive integer matrix_order.')
    elif len(costs) != n:
        issues.append(f'service_costs contains {len(costs)} facility rows, expected {n}.')
    for i, row in enumerate(costs):
        if not isinstance(row, (list, tuple)):
            issues.append(f'service_costs[{i}] must contain a row of client costs.')
            continue
        if _positive_integer(n) and len(row) != n:
            issues.append(f'service_costs[{i}] contains {len(row)} client entries, expected {n}.')
        for j, cost in enumerate(row):
            if not _valid_cost(cost):
                issues.append(f'service_costs[{i}][{j}] must be a finite nonnegative number.')
    return issues


def _instance_issues(data):
    issues = check_objects(data)
    n = data.get('matrix_order')
    p = data.get('p')
    if not _positive_integer(p) or (_positive_integer(n) and p > n):
        issues.append('p must be an integer from 1 through matrix_order.')
    return issues


def check_solution(data, solution):
    issues = _instance_issues(data)
    if issues:
        return issues
    n = data['matrix_order']
    p = data['p']
    flags = solution.get('open_facilities') if isinstance(solution, dict) else None
    if not isinstance(flags, (list, tuple)) or len(flags) != n:
        return [f'open_facilities must contain one binary entry for each of the {n} facilities.']
    for i, flag in enumerate(flags):
        if type(flag) not in (int, float, bool) or flag not in (0, 1):
            issues.append(f'open_facilities[{i}] must be 0 or 1.')
    if issues:
        return issues
    opened = flags.count(1)
    if opened != p:
        issues.append(f'Exactly {p} facilities must open. The vector opens {opened}.')
    if opened == 0:
        issues.append(f'All {n} clients have unserved unit demand because every facility is closed.')
    return issues


def solution_objective(data, solution):
    if check_solution(data, solution):
        return math.inf
    costs = data['service_costs']
    opened = [i for i, flag in enumerate(solution['open_facilities']) if flag == 1]
    try:
        return math.fsum(min(costs[i][j] for i in opened) for j in range(data['matrix_order']))
    except OverflowError:
        return math.inf


def _vector_from_rank(n, p, rank, total):
    # With a fixed prefix, a fraction p/n of the completions open the next facility.
    flags = [0] * n
    needed = p
    completions = total
    for i in range(n):
        if needed == 0:
            break
        with_site = completions * needed // (n - i)
        if rank < with_site:
            flags[i] = 1
            needed -= 1
            completions = with_site
        else:
            rank -= with_site
            completions -= with_site
    return flags


def random_solutions(data, seed, count):
    issues = _instance_issues(data)
    if issues:
        raise ValueError(' '.join(issues))
    n = data['matrix_order']
    p = data['p']
    total = math.comb(n, p)
    rng = random.Random(seed)
    remaining = total
    moved = {}
    solutions = []
    for _ in range(min(count, total)):
        # Draw a rank without replacement by moving the last rank into its slot.
        slot = rng.randrange(remaining)
        rank = moved.get(slot, slot)
        remaining -= 1
        last_rank = moved.pop(remaining, remaining)
        if slot != remaining:
            moved[slot] = last_rank
        flags = _vector_from_rank(n, p, rank, total)
        solutions.append({'open_facilities': flags})
    return solutions
