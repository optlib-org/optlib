import math
import random

OBJECTIVE_SENSE = 'maximize'


def _binary_value(value):
    if isinstance(value, int):
        return int(value) if value in (0, 1) else None
    if isinstance(value, float) and math.isfinite(value):
        for bit in (0, 1):
            tolerance = 1e-6 + 1e-6 * max(abs(value), bit)
            if abs(value - bit) <= tolerance:
                return bit
    return None


def check_solution(data, solution):
    n = data['n']
    x = solution.get('x') if isinstance(solution, dict) else None
    if not isinstance(x, (list, tuple)):
        return [f'Solution field x must be a binary vector of length {n}.']
    errors = []
    if len(x) != n:
        errors.append(f'x has length {len(x)}. The required length is {n}.')
    for i, value in enumerate(x[:n], start=1):
        if _binary_value(value) is None:
            errors.append(f'x[{i}] must equal 0 or 1 within solver tolerance.')
    return errors


def solution_objective(data, solution):
    errors = check_solution(data, solution)
    if errors:
        raise ValueError(' '.join(errors))
    selected = [i for i, value in enumerate(solution['x']) if _binary_value(value) == 1]
    q = data['q']
    return float(sum(q[i][j] for i in selected for j in selected))


def random_solutions(data, seed, count):
    n = data['n']
    rng = random.Random(seed)
    remaining = 1 << n
    replacements = {}
    solutions = []
    for _ in range(min(count, remaining)):
        # Draw a mask without replacement by moving the last mask into the drawn slot.
        slot = rng.randrange(remaining)
        mask = replacements.get(slot, slot)
        remaining -= 1
        last_mask = replacements.pop(remaining, remaining)
        if slot != remaining:
            replacements[slot] = last_mask
        solutions.append({'x': [(mask >> i) & 1 for i in range(n)]})
    return solutions


def check_objects(data):
    n = data.get('n')
    q = data.get('q')
    valid_n = type(n) is int and n > 0
    if not isinstance(q, (list, tuple)):
        return ['Coefficient matrix q is missing or unreadable. Its required n-by-n shape and symmetry cannot be checked.', 'Coefficient matrix q has no readable entries to check for integrality and coefficient bounds.']

    errors = []
    square = valid_n and len(q) == n and all(isinstance(row, (list, tuple)) and len(row) == n for row in q)
    if not square:
        errors.append('Coefficient matrix q must have n rows and n columns for the declared positive integer n.')
    else:
        mismatch = next(((i, j) for i in range(n) for j in range(i + 1, n) if q[i][j] != q[j][i]), None)
        if mismatch is not None:
            i, j = mismatch
            errors.append(f'Coefficient matrix q violates symmetry at ({i + 1}, {j + 1}) and ({j + 1}, {i + 1}).')

    missing_entries = valid_n and len(q) < n
    for i, row in enumerate(q):
        if not isinstance(row, (list, tuple)):
            missing_entries = True
            continue
        if valid_n and i < n and len(row) < n:
            missing_entries = True
        for j, value in enumerate(row):
            bound = 100 if i == j else 50
            integral = type(value) is int or (type(value) is float and value.is_integer())
            if not integral or not -bound <= value <= bound:
                errors.append(f'Coefficient matrix q entry ({i + 1}, {j + 1}) must be an integer in [{-bound}, {bound}].')
                return errors
    if missing_entries:
        errors.append('Coefficient matrix q has missing entries whose integrality and coefficient bounds cannot be checked.')
    return errors
