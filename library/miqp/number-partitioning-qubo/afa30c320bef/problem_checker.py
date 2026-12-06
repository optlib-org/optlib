import math
import random

OBJECTIVE_SENSE = 'minimize'


def _bit(value):
    if isinstance(value, int):
        return int(value) if value in (0, 1) else None
    if isinstance(value, float) and math.isfinite(value):
        for target in (0, 1):
            if abs(value - target) <= 1e-6 + 1e-6 * target:
                return target
    return None


def check_objects(data) -> list:
    numbers = data.get('numbers')
    n = data.get('n')
    if not isinstance(numbers, (list, tuple)):
        if type(n) is int and n > 0:
            return [f'Input entry {i + 1} is missing its positive integer value.' for i in range(n)]
        return ['The input entry list is missing or malformed.']
    issues = []
    for i, value in enumerate(numbers, start=1):
        if type(value) is not int or value < 1:
            issues.append(f'Input entry {i} must be an integer of value at least 1.')
    if type(n) is int:
        for i in range(len(numbers) + 1, n + 1):
            issues.append(f'Input entry {i} is missing its positive integer value.')
    return issues


def check_solution(data, solution) -> list:
    n = data.get('n')
    numbers = data.get('numbers')
    if type(n) is not int or n < 0 or not isinstance(numbers, (list, tuple)) or len(numbers) != n:
        return ['Checking assignment coverage requires exactly n input entries.']
    vector = solution.get('in_first_set') if isinstance(solution, dict) else None
    if not isinstance(vector, (list, tuple)):
        return ['Provide an in_first_set vector with one binary assignment per input entry.']
    issues = []
    if len(vector) != n:
        issues.append(f'in_first_set has {len(vector)} assignments for {n} input entries.')
    for i, value in enumerate(vector[:n], start=1):
        if _bit(value) is None:
            issues.append(f'Input entry {i} requires a binary assignment.')
    return issues


def solution_objective(data, solution) -> float:
    issues = check_objects(data) + check_solution(data, solution)
    if issues:
        raise ValueError(' '.join(issues))
    discrepancy = 0
    for number, value in zip(data['numbers'], solution['in_first_set']):
        discrepancy += number if _bit(value) == 1 else -number
    try:
        return float(discrepancy ** 2)
    except OverflowError:
        return math.inf


def random_solutions(data, seed, count) -> list:
    n = data['n']
    rng = random.Random(seed)
    remaining = 1 << n
    replacements = {}
    solutions = []
    for _ in range(min(count, remaining)):
        # Draw one unused mask and fill its slot with the last available mask.
        slot = rng.randrange(remaining)
        mask = replacements.get(slot, slot)
        remaining -= 1
        last = replacements.pop(remaining, remaining)
        if slot != remaining:
            replacements[slot] = last
        vector = [(mask >> i) & 1 for i in range(n)]
        solutions.append({'in_first_set': vector})
    return solutions
