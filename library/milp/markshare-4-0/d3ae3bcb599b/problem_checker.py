"""Solution checker for the market-split problem of markshare-4-0.

Each account goes, with all its purchases, either to the designated distributor or to the other one. For every
product the designated distributor's sales from its accounts stay within its target, and the shortfall below the
target is the slack of the product's row (row group R1). The objective is the total shortfall over the products.
"""
import math
import random


OBJECTIVE_SENSE = 'minimize'
TOLERANCE = 1e-6


def _real(value):
    if value is None or isinstance(value, (str, bytes)):
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def _integer(value):
    number = _real(value)
    if number is None or abs(number - round(number)) > TOLERANCE:
        return None
    return int(round(number))


def _leq(a, b):
    return a <= b + TOLERANCE + TOLERANCE * max(abs(a), abs(b))


def _selected(data, solution):
    raw = solution.get('selected_accounts') if isinstance(solution, dict) else None
    if not isinstance(raw, (list, tuple)):
        return None, ['selected_accounts must be a list of account indices.']
    n = int(data['n_accounts'])
    issues = []
    chosen = set()
    for value in raw:
        j = _integer(value)
        if j is None or not 0 <= j < n:
            issues.append(f'selected_accounts entry {value!r} must be an account index in 0..{n - 1}.')
        elif j in chosen:
            issues.append(f'Account {j} is selected more than once.')
        else:
            chosen.add(j)
    return chosen, issues


def check_solution(data, solution):
    chosen, issues = _selected(data, solution)
    if chosen is None:
        return issues
    for i, target in enumerate(data['target']):
        sold = math.fsum(data['sales'][j][i] for j in chosen)
        if not _leq(sold, target):
            issues.append(f'Product {i}: the selected accounts buy {sold:g} units, above the target {target:g}.')
    return issues


def solution_objective(data, solution):
    chosen, issues = _selected(data, solution)
    if issues:
        raise ValueError('The objective needs distinct valid account indices.')
    return float(math.fsum(target - math.fsum(data['sales'][j][i] for j in chosen)
                           for i, target in enumerate(data['target'])))


def random_solutions(data, seed, count):
    if count <= 0:
        return []
    rng = random.Random(seed)
    n = int(data['n_accounts'])
    sales = data['sales']
    targets = data['target']
    solutions = []
    seen = set()
    for _ in range(10 * count):
        if len(solutions) >= count:
            break
        order = list(range(n))
        rng.shuffle(order)
        totals = [0] * len(targets)
        chosen = []
        for j in order[:rng.randint(0, n)]:
            if all(totals[i] + sales[j][i] <= targets[i] for i in range(len(targets))):
                chosen.append(j)
                for i in range(len(targets)):
                    totals[i] += sales[j][i]
        key = tuple(sorted(chosen))
        if key in seen:
            continue
        candidate = {'selected_accounts': list(key)}
        if check_solution(data, candidate):
            continue
        seen.add(key)
        solutions.append(candidate)
    return solutions
