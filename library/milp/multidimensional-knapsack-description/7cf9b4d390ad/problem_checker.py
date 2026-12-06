import random


OBJECTIVE_SENSE = 'maximize'


def check_solution(data, solution):
    n = data['num_items']
    m = data['num_resources']
    if not isinstance(solution, dict) or not isinstance(solution.get('selected'), list):
        return ['The solution must contain a selected list with one binary decision per item.']

    selected = solution['selected']
    issues = []
    if len(selected) != n:
        issues.append(f'Expected {n} item decisions, received {len(selected)}.')

    picked = []
    for j in range(min(n, len(selected))):
        value = selected[j]
        if not isinstance(value, (int, float)) or value not in (0, 1):
            issues.append(f'Item {j} must have a binary decision.')
        elif value == 1:
            picked.append(j)

    for i in range(m):
        row = data['resource_consumptions'][i]
        used = sum(row[j] for j in picked)
        capacity = data['resource_capacities'][i]
        if used > capacity:
            issues.append(f'Resource {i} uses {used} units, exceeding its capacity of {capacity}.')
    return issues


def solution_objective(data, solution):
    n = data['num_items']
    selected = solution['selected']
    if not isinstance(selected, list) or len(selected) != n:
        raise ValueError('Expected a list with one decision per item.')
    if any(not isinstance(x, (int, float)) or x not in (0, 1) for x in selected):
        raise ValueError('Each item decision must be binary.')
    return float(sum(data['profits'][j] for j in range(n) if selected[j] == 1))


def random_solutions(data, seed, count):
    if count <= 0:
        return []
    rng = random.Random(seed)
    n = data['num_items']
    m = data['num_resources']
    rows = data['resource_consumptions']
    capacities = data['resource_capacities']
    order = list(range(n))
    results = []
    seen = set()

    # Sample both sparse and dense subsets, checking every resource before insertion.
    repeats = 0
    while len(results) < count and repeats < 8:
        rng.shuffle(order)
        probability = rng.random()
        remaining = list(capacities)
        selected = [0] * n
        for j in order:
            if rng.random() < probability and all(rows[i][j] <= remaining[i] for i in range(m)):
                selected[j] = 1
                for i in range(m):
                    remaining[i] -= rows[i][j]
        key = bytes(selected)
        if key in seen:
            repeats += 1
        else:
            seen.add(key)
            results.append({'selected': selected})
            repeats = 0

    if len(results) == count:
        return results

    # With nonnegative consumption, every feasible subset is reachable from the empty one by feasible additions.
    empty = bytes(n)
    if empty not in seen:
        seen.add(empty)
        results.append({'selected': [0] * n})
    cursor = 0
    while cursor < len(results) and len(results) < count:
        selected = results[cursor]['selected']
        cursor += 1
        picked = [j for j in range(n) if selected[j]]
        remaining = [capacities[i] - sum(rows[i][j] for j in picked) for i in range(m)]
        rng.shuffle(order)
        for j in order:
            if selected[j] or any(rows[i][j] > remaining[i] for i in range(m)):
                continue
            candidate = selected.copy()
            candidate[j] = 1
            key = bytes(candidate)
            if key in seen:
                continue
            seen.add(key)
            results.append({'selected': candidate})
            if len(results) == count:
                break
    return results
