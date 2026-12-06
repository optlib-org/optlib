import math
import random
import numpy as np

OBJECTIVE_SENSE = 'minimize'


def _triple(i, n, second, third):
    return (i, 1 + (second * i - 1) % n, 1 + (third * i - 1) % n)


def _vector(value):
    return isinstance(value, (list, tuple)) or (isinstance(value, np.ndarray) and value.ndim == 1)


def _integer(value):
    return isinstance(value, (int, np.integer)) and not isinstance(value, (bool, np.bool_))


def check_objects(data):
    errors = []
    n = data.get('n')
    known_n = _integer(n) and n >= 0
    if known_n:
        n = int(n)
    kinds = (('objective_indices', 'Objective group', 2, 3), ('constraint_indices', 'Equality row', 4, 5))
    for field, label, second, third in kinds:
        table = data.get(field)
        ordered = isinstance(table, (list, tuple)) or (isinstance(table, np.ndarray) and table.ndim >= 1)
        actual = len(table) if ordered else 0
        if not known_n:
            for i in range(1, actual + 1):
                errors.append(f'{label} {i} cannot verify its modular triple without a valid variable count n.')
            if not actual:
                errors.append(f'{field} cannot be checked without a valid variable count n.')
            continue
        expected = n if field == 'objective_indices' else 3 * (n // 4)
        for i in range(1, max(actual, expected) + 1):
            if i > expected:
                errors.append(f'{label} {i} lies outside the defined range of {expected} objects.')
                continue
            target = _triple(i, n, second, third)
            row = table[i - 1] if i <= actual else None
            if not (_vector(row) and len(row) == 3 and all(_integer(v) and v == j for v, j in zip(row, target))):
                errors.append(f'{label} {i} must contain the ordered variable indices {target}.')
    return errors


def _read_x(solution, n):
    raw = solution.get('x') if isinstance(solution, dict) else None
    if not _vector(raw) or len(raw) != n:
        raise ValueError(f'x must be a vector with exactly {n} entries.')
    x = []
    for entry in raw:
        value = math.nan
        if isinstance(entry, (int, float, np.integer, np.floating)) and not isinstance(entry, (bool, np.bool_)):
            try:
                value = float(entry)
            except OverflowError:
                pass
        x.append(value)
    return x


def _close(value, target):
    return math.isfinite(value) and abs(value - target) <= 1e-6 + 1e-6 * max(abs(value), abs(target))


def check_solution(data, solution):
    n = int(data['n'])
    try:
        x = _read_x(solution, n)
    except ValueError as error:
        return [str(error)]
    errors = []
    for j, value in enumerate(x, 1):
        if not math.isfinite(value):
            errors.append(f'Variable {j} must have a finite real value.')
        elif value < 0.1 and not _close(value, 0.1):
            errors.append(f'Variable {j} is below its lower bound of 0.1 (value {value!r}).')
        elif value > 10.0 and not _close(value, 10.0):
            errors.append(f'Variable {j} exceeds its upper bound of 10 (value {value!r}).')
    for i in range(1, 3 * (n // 4) + 1):
        a, b, c = _triple(i, n, 4, 5)
        activity = x[a - 1] + 2.0 * x[b - 1] + 3.0 * x[c - 1]
        if not _close(activity, 6.0):
            errors.append(f'Equality row {i} requires activity 6 (value {activity!r}).')
    return errors


def solution_objective(data, solution):
    n = int(data['n'])
    x = _read_x(solution, n)
    if not all(math.isfinite(value) for value in x):
        raise ValueError('The objective requires finite real variable values.')
    def contributions():
        for i in range(1, n + 1):
            a, b, c = _triple(i, n, 2, 3)
            total = x[a - 1] + x[b - 1] + x[c - 1]
            yield (0.5 * i) * total * total
    return math.fsum(contributions())


def _sampling_rows(n):
    rows = []
    degree = [0] * n
    for i in range(1, 3 * (n // 4) + 1):
        row = {}
        for j, coefficient in zip(_triple(i, n, 4, 5), (1, 2, 3)):
            column = j - 1
            row[column] = row.get(column, 0) + coefficient
        for column in row:
            degree[column] += 1
        rows.append(row)
    return rows, degree


def _direction_sampler(n, rows, degree):
    if n <= 32:
        matrix = np.zeros((len(rows), n))
        for i, row in enumerate(rows):
            for j, coefficient in row.items():
                matrix[i, j] = coefficient
        _, singular, vectors = np.linalg.svd(matrix, full_matrices=True)
        threshold = max(matrix.shape) * np.finfo(float).eps * singular[0]
        basis = vectors[int(np.count_nonzero(singular > threshold)):]
        def sample(rng):
            weights = [rng.gauss(0.0, 1.0) for _ in basis]
            return (np.asarray(weights) @ basis).tolist()
        return sample

    # A column present in just one row can balance all other changes in that row.
    fixed = set()
    pivots = []
    for row in rows:
        pivot = next((j for j in row if degree[j] == 1), None)
        if pivot is None:
            fixed.update(row)
        else:
            pivots.append((pivot, row))
    dependent = {pivot for pivot, row in pivots}
    free = [j for j in range(n) if degree[j] and j not in fixed and j not in dependent]
    def sample(rng):
        direction = [0.0] * n
        for j in free:
            direction[j] = rng.uniform(-1.0, 1.0)
        for pivot, row in pivots:
            other_terms = sum(c * direction[j] for j, c in row.items() if j != pivot)
            direction[pivot] = -other_terms / row[pivot]
        return direction
    return sample


def random_solutions(data, seed, count):
    if count <= 0:
        return []
    n = int(data['n'])
    if n == 0:
        return [{'x': []}]
    rng = random.Random(seed)
    rows, degree = _sampling_rows(n)
    if not rows:
        return [{'x': [rng.uniform(0.1, 10.0) for _ in range(n)]} for _ in range(count)]
    sample = _direction_sampler(n, rows, degree)
    unused = [j for j, frequency in enumerate(degree) if frequency == 0]
    results = []
    for _ in range(count):
        direction = sample(rng)
        for j in unused:
            direction[j] = 0.0
        # Start at x = 1 and scale a homogeneous direction to fit both bounds.
        inverse_limit = max(max(direction) / 9.0, -min(direction) / 0.9)
        step = rng.uniform(0.2, 1.0) / inverse_limit if inverse_limit > 0.0 else 0.0
        x = [1.0 + step * value for value in direction]
        for j in unused:
            x[j] = rng.uniform(0.1, 10.0)
        results.append({'x': x})
    return results
