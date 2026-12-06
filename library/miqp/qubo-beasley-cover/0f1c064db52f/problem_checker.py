import math
import random

OBJECTIVE_SENSE = 'maximize'
ABS_TOL = 1e-6
REL_TOL = 1e-6


def _size(data):
    n = data.get('num_variables') if isinstance(data, dict) else None
    if type(n) is not int or n < 1:
        raise ValueError('num_variables must be a positive integer.')
    return n


def _vector(data, solution):
    n = _size(data)
    values = solution.get('selected') if isinstance(solution, dict) else None
    if not isinstance(values, (list, tuple)) or len(values) != n:
        raise ValueError(f'selected must contain exactly {n} entries in index order.')
    return values


def _finite_number(value):
    return isinstance(value, int) or (isinstance(value, float) and math.isfinite(value))


def _bit(value):
    if isinstance(value, int):
        return int(value) if value in (0, 1) else None
    if _finite_number(value):
        for target in (0, 1):
            tolerance = ABS_TOL + REL_TOL * max(abs(value), target)
            if abs(value - target) <= tolerance:
                return target
    return None


def check_solution(data, solution):
    try:
        values = _vector(data, solution)
    except ValueError as error:
        return [str(error)]

    errors = []
    invalid = [str(i) for i, value in enumerate(values, 1) if _bit(value) is None]
    if invalid:
        errors.append('selected must be binary at indices ' + ', '.join(invalid) + '.')
    if all(_finite_number(value) for value in values):
        # Compare the submitted row activity before rounding individual entries.
        try:
            activity = math.fsum(values)
            below_bound = activity < 1.0 - ABS_TOL - REL_TOL
        except OverflowError:
            # Built-in numeric types have exact integer ratios with power-of-two denominators.
            ratios = [value.as_integer_ratio() for value in values]
            scale = max(denominator for _, denominator in ratios)
            numerator = sum(a * (scale // b) for a, b in ratios)
            limit, divisor = (1.0 - ABS_TOL - REL_TOL).as_integer_ratio()
            below_bound = numerator * divisor < limit * scale
        if below_bound:
            errors.append('The sum of selected entries must be at least 1.')
    return errors


def solution_objective(data, solution):
    bits = [_bit(value) for value in _vector(data, solution)]
    if None in bits:
        raise ValueError('The subset objective requires binary entries in selected.')
    total = 0
    for i, j, coefficient in data['quadratic_coefficients']:
        if bits[i - 1] and bits[j - 1]:
            total += coefficient if i == j else 2 * coefficient
    return float(total)


def random_solutions(data, seed, count):
    n = _size(data)
    rng = random.Random(seed)
    remaining = (1 << n) - 1
    moved = {}
    solutions = []
    # Sample nonzero masks without replacement using a sparse partial shuffle.
    for _ in range(min(count, remaining)):
        slot = rng.randrange(remaining)
        mask = moved.get(slot, slot + 1)
        last = remaining - 1
        replacement = moved.pop(last, remaining)
        if slot != last:
            moved[slot] = replacement
        remaining -= 1
        selected = [(mask >> index) & 1 for index in range(n)]
        solutions.append({'selected': selected})
    return solutions


def check_objects(data):
    name = 'Quadratic coefficient matrix'
    try:
        n = _size(data)
    except ValueError:
        n = None
    entries = data.get('quadratic_coefficients') if isinstance(data, dict) else None
    if not isinstance(entries, (list, tuple)):
        return [f'{name} needs coefficient triples to verify symmetric storage.',
                f'{name} needs coefficient triples to measure nonzero density.',
                f'{name} needs coefficient triples to verify coefficient values.']

    storage_issue = None if n is not None else 'a positive integer dimension is required'
    value_issue = None
    support_known = n is not None
    seen = set()
    nonzeros = 0
    for position, entry in enumerate(entries, 1):
        if not isinstance(entry, (list, tuple)) or len(entry) != 3:
            storage_issue = storage_issue or f'entry {position} must contain two indices and a value'
            value_issue = value_issue or f'entry {position} lacks a well-defined coefficient'
            support_known = False
            continue

        i, j, value = entry
        numeric = _finite_number(value) and not isinstance(value, bool)
        if not numeric or not (-200 <= value <= 200) or value % 2 != 0 or value == 0:
            value_issue = value_issue or f'entry {position} must store a nonzero even integer in [-200, 200]'
        if not numeric:
            support_known = False
            storage_issue = storage_issue or f'entry {position} has no finite numeric value to mirror'

        if n is None or type(i) is not int or type(j) is not int or not (1 <= i <= j <= n):
            storage_issue = storage_issue or f'entry {position} must satisfy 1 <= i <= j <= num_variables'
            support_known = False
            continue
        if (i, j) in seen:
            storage_issue = storage_issue or f'pair ({i}, {j}) occurs more than once'
            support_known = False
            continue
        seen.add((i, j))
        if numeric and value != 0:
            nonzeros += 1 if i == j else 2

    errors = []
    if storage_issue:
        errors.append(f'{name} has invalid symmetric upper-triangular storage because {storage_issue}.')
    if value_issue:
        errors.append(f'{name} violates the coefficient condition because {value_issue}.')
    if not support_known:
        errors.append(f'{name} needs a dimension and well-defined support to verify its nonzero density.')
    else:
        cells = n * n
        # One percentage point around 10%, plus one full-matrix cell for granularity.
        if abs(100 * nonzeros - 10 * cells) > cells + 100:
            errors.append(f'{name} has {nonzeros} nonzeros among {cells} ordered entries, outside the accepted band around 10%.')
    return errors
