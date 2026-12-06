import itertools
import math
import random


OBJECTIVE_SENSE = 'maximize'
ABS_TOL = 1e-6
REL_TOL = 1e-6


def _close(a, b):
    return abs(a - b) <= ABS_TOL + REL_TOL * max(abs(a), abs(b))


def _fits(weight, capacity):
    return weight <= capacity or _close(weight, capacity)


def _finite_number(value):
    return isinstance(value, int) or (isinstance(value, float) and math.isfinite(value))


def _read_selection(n, solution):
    selected = solution.get('selected') if isinstance(solution, dict) else None
    if not isinstance(selected, (list, tuple)) or len(selected) != n:
        return None, [f'selected must contain exactly {n} entries in item order.']

    values = []
    errors = []
    for item, value in enumerate(selected, start=1):
        if not _finite_number(value):
            values.append(None)
        elif _close(value, 0):
            values.append(0)
            continue
        elif _close(value, 1):
            values.append(1)
            continue
        else:
            values.append(value)
        errors.append(f'Item {item} must have a binary selection value.')
    return values, errors


def check_solution(data, solution):
    n = data['num_items']
    values, errors = _read_selection(n, solution)
    if values is None or None in values:
        return errors
    weights = data.get('weights')
    capacity = data.get('capacity')
    if (not isinstance(weights, (list, tuple)) or len(weights) != n
            or not all(_finite_number(w) for w in weights) or not _finite_number(capacity)):
        errors.append('The capacity row requires a finite capacity and one finite weight per item.')
        return errors
    total = sum(weights[i] * values[i] for i in range(n))
    if not _fits(total, capacity):
        errors.append(f'Total selection weight {total} exceeds knapsack capacity {capacity}.')
    return errors


def solution_objective(data, solution):
    values, errors = _read_selection(data['num_items'], solution)
    if errors:
        raise ValueError(' '.join(errors))
    chosen = [i for i, value in enumerate(values) if value == 1]
    linear = data['linear_profits']
    pairs = data['pair_profits']
    individual_profit = sum(linear[i] for i in chosen)
    pair_profit = sum(pairs[i][j - i - 1] for i, j in itertools.combinations(chosen, 2))
    return float(individual_profit + pair_profit)


def check_objects(data):
    n = data.get('num_items')
    if type(n) is not int or n < 0:
        return ['A nonnegative integer num_items is required to identify the items and their pairs.']
    errors = []
    weights = data.get('weights')
    if not isinstance(weights, (list, tuple)):
        weights = ()
    for i in range(max(n, len(weights))):
        if i >= n:
            errors.append(f'Weight entry {i + 1} has no corresponding item.')
        elif i >= len(weights):
            errors.append(f'Item {i + 1} is missing its nonnegative integer weight.')
        else:
            weight = weights[i]
            if (isinstance(weight, bool) or not _finite_number(weight)
                    or weight < 0 or int(weight) != weight):
                errors.append(f'Item {i + 1} must have a nonnegative integer weight.')

    rows = data.get('pair_profits')
    if not isinstance(rows, (list, tuple)):
        rows = ()
    for i in range(max(n - 1, len(rows))):
        row = rows[i] if i < len(rows) else ()
        if not isinstance(row, (list, tuple)):
            row = ()
        for offset in range(max(n - i - 1, len(row))):
            j = i + offset + 1
            pair = f'Pair ({i + 1}, {j + 1})'
            if j >= n:
                errors.append(f'{pair} refers to an item outside the instance.')
            elif offset >= len(row):
                errors.append(f'{pair} is missing its profit coefficient. Use zero for an absent interaction.')
            else:
                profit = row[offset]
                if isinstance(profit, bool) or not _finite_number(profit) or profit < 0:
                    errors.append(f'{pair} requires a positive finite profit or zero for an absent interaction.')
    return errors


def random_solutions(data, seed, count):
    if count <= 0:
        return []
    n = data['num_items']
    weights = data['weights']
    capacity = data['capacity']
    if not _fits(0, capacity):
        return []
    rng = random.Random(seed)
    order = [i for i in range(n) if _fits(weights[i], capacity)]
    results = []
    seen = set()

    def record(mask):
        if mask in seen:
            return False
        seen.add(mask)
        results.append({'selected': [(mask >> i) & 1 for i in range(n)]})
        return True

    misses = 0
    while len(results) < count and misses < 16:
        rng.shuffle(order)
        probability = rng.random()
        mask = 0
        total = 0
        for i in order:
            if rng.random() < probability and _fits(total + weights[i], capacity):
                mask |= 1 << i
                total += weights[i]
        if record(mask):
            misses = 0
        else:
            misses += 1

    if len(results) < count:
        # Each subset has one increasing sequence of positions in this shuffled order.
        rng.shuffle(order)
        stack = [(0, 0, 0)]
        while stack and len(results) < count:
            start, mask, total = stack.pop()
            record(mask)
            if len(results) == count:
                break
            for pos in range(len(order) - 1, start - 1, -1):
                i = order[pos]
                new_total = total + weights[i]
                if _fits(new_total, capacity):
                    stack.append((pos + 1, mask | (1 << i), new_total))
    return results
