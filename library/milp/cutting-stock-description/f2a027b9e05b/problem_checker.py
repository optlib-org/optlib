"""Solution checker for one-dimensional cutting stock.

Pieces are cut from identical stock rolls of length stock_length. The pieces cut from one roll fit its length,
and every item type gets at least its demanded number of pieces. The objective is the number of rolls used.
"""
import math
import random


OBJECTIVE_SENSE = 'minimize'
TOLERANCE = 1e-6

SOLUTION_FIELDS = {
    'rolls': 'rolls[r] lists the zero-based item types of the pieces cut from stock roll r, one entry per piece '
             '(a type cut twice from the roll appears twice). Every listed roll counts as a used roll.'
}


def _integer(value):
    if value is None or isinstance(value, (str, bytes)):
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(number) or abs(number - round(number)) > TOLERANCE:
        return None
    return int(round(number))


def _leq(a, b):
    return a <= b + TOLERANCE + TOLERANCE * max(abs(a), abs(b))


def check_solution(data, solution):
    lengths = data['item_lengths']
    stock = data['stock_length']
    rolls = solution.get('rolls') if isinstance(solution, dict) else None
    if not isinstance(rolls, (list, tuple)):
        return ['rolls must be a list with one list of item types per used roll.']
    issues = []
    cut = [0] * len(lengths)
    for r, roll in enumerate(rolls):
        if not isinstance(roll, (list, tuple)):
            issues.append(f'rolls[{r}] must be a list of item types.')
            continue
        used = 0
        for value in roll:
            i = _integer(value)
            if i is None or not 0 <= i < len(lengths):
                issues.append(f'rolls[{r}] names {value!r}, which is not an item type in 0..{len(lengths) - 1}.')
                continue
            cut[i] += 1
            used += lengths[i]
        if not _leq(used, stock):
            issues.append(f'Roll {r} holds pieces of total length {used:g}, above the stock length {stock:g}.')
    for i, (pieces, wanted) in enumerate(zip(cut, data['demand'])):
        if pieces < wanted:
            issues.append(f'Item type {i} gets {pieces} pieces; its demand is {wanted}.')
    return issues


def solution_objective(data, solution):
    return float(len(solution['rolls']))


def _pack(rng, data):
    """The demanded pieces in a randomly perturbed decreasing order, each put into a random roll among the first
    few it fits, or into a new roll."""
    lengths = data['item_lengths']
    stock = data['stock_length']
    pieces = [i for i, wanted in enumerate(data['demand']) for _ in range(int(wanted))]
    if any(lengths[i] > stock for i in pieces):
        return None
    noise = rng.uniform(0.0, 0.3)
    pieces.sort(key=lambda i: -lengths[i] * (1 + noise * rng.random()))
    reach = rng.choice((1, 1, 2, 3))
    rolls, loads = [], []
    for i in pieces:
        fitting = [r for r in range(len(rolls)) if loads[r] + lengths[i] <= stock][:reach]
        if fitting:
            r = rng.choice(fitting)
            rolls[r].append(i)
            loads[r] += lengths[i]
        else:
            rolls.append([i])
            loads.append(lengths[i])
    rng.shuffle(rolls)
    return {'rolls': [sorted(roll) for roll in rolls]}


def random_solutions(data, seed, count):
    if count <= 0:
        return []
    rng = random.Random(seed)
    bound = data.get('num_rolls')
    solutions = []
    seen = set()
    for _ in range(30 * count):
        if len(solutions) >= count:
            break
        candidate = _pack(rng, data)
        if candidate is None:
            return solutions
        if bound is not None and len(candidate['rolls']) > bound:
            continue
        key = repr(candidate)
        if key in seen or check_solution(data, candidate):
            continue
        seen.add(key)
        solutions.append(candidate)
    return solutions
