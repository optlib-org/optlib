import math
import random
import numpy as np


OBJECTIVE_SENSE = 'minimize'
ABS_TOL = 1e-6
REL_TOL = 1e-6


def _grid_size(data):
    p = data.get('grid_size')
    if isinstance(p, (bool, np.bool_)) or not isinstance(p, (int, np.integer)) or p < 2 or p % 2:
        raise ValueError('grid_size must be an even integer of at least two.')
    return int(p)


def _sequence(value):
    return isinstance(value, (list, tuple)) or (isinstance(value, np.ndarray) and value.ndim > 0)


def _finite_real(value):
    if isinstance(value, (bool, np.bool_)) or not isinstance(value, (int, float, np.integer, np.floating)):
        return None
    try:
        number = float(value)
    except OverflowError:
        return None
    return number if math.isfinite(number) else None


def _close(a, b):
    return abs(a - b) <= ABS_TOL + REL_TOL * max(abs(a), abs(b))


def _distance(p, i, j):
    return min(i - 1, p - i, j - 1, p - j) / (p - 1)


def _read_heights(p, solution, check_bounds):
    n = p - 2
    rows = solution.get('interior_heights') if isinstance(solution, dict) else None
    if not _sequence(rows):
        return None, ['interior_heights must contain one row for each interior grid row.']
    values = np.zeros((n, n), dtype=float)
    errors = []
    if len(rows) != n:
        errors.append(f'interior_heights has {len(rows)} rows and requires {n}.')
    for r in range(min(n, len(rows))):
        i = r + 2
        row = rows[r]
        if not _sequence(row):
            errors.append(f'Interior row {i} must contain {n} heights.')
            continue
        if len(row) != n:
            errors.append(f'Interior row {i} contains {len(row)} heights and requires {n}.')
        for s in range(min(n, len(row))):
            j = s + 2
            value = _finite_real(row[s])
            if value is None:
                errors.append(f'Height at ({i}, {j}) must be a finite real number.')
                continue
            values[r, s] = value
            if check_bounds and i > p // 2:
                limit = _distance(p, i, j)
                if abs(value) > limit and not _close(abs(value), limit):
                    errors.append(f'Height {value} at ({i}, {j}) lies outside [{-limit}, {limit}].')
    return values, errors


def check_solution(data, solution):
    try:
        p = _grid_size(data)
    except ValueError as exc:
        return [str(exc)]
    _, errors = _read_heights(p, solution, True)
    return errors


def solution_objective(data, solution):
    p = _grid_size(data)
    heights, errors = _read_heights(p, solution, False)
    if errors:
        raise ValueError(errors[0])
    if p == 2:
        return 0.0
    force = _finite_real(data.get('force_constant'))
    if force is None:
        raise ValueError('force_constant must be a finite real number.')
    linear = -force / (p - 1) ** 2
    # Each interior edge belongs to two node groups. Each edge to a fixed zero belongs to one.
    row_steps = np.diff(heights, axis=0)
    column_steps = np.diff(heights, axis=1)
    interior_energy = np.sum((0.5 * row_steps) * row_steps) + np.sum((0.5 * column_steps) * column_steps)
    sides = (heights[0, :], heights[-1, :], heights[:, 0], heights[:, -1])
    boundary_energy = sum(np.sum((0.5 * side) ** 2) for side in sides)
    return float(interior_energy + boundary_energy + np.sum(linear * heights))


def random_solutions(data, seed, count):
    p = _grid_size(data)
    if count <= 0:
        return []
    if p == 2:
        return [{'interior_heights': []}]
    rng = random.Random(seed)
    solutions = []
    for _ in range(count):
        heights = []
        for i in range(2, p):
            row = []
            for j in range(2, p):
                if i <= p // 2:
                    value = rng.uniform(-1.0, 1.0)
                else:
                    limit = _distance(p, i, j)
                    draw = rng.random()
                    if draw < 0.1:
                        value = -limit
                    elif draw < 0.2:
                        value = limit
                    else:
                        value = rng.uniform(-limit, limit)
                row.append(value)
            heights.append(row)
        solutions.append({'interior_heights': heights})
    return solutions


def check_objects(data):
    try:
        p = _grid_size(data)
    except ValueError as exc:
        return [str(exc)]
    rows = data.get('grid_nodes')
    if not _sequence(rows):
        return ['grid_nodes must supply the mesh corners and their coordinates.']
    errors = []
    coordinates = {}
    for i in range(1, max(p, len(rows)) + 1):
        row = rows[i - 1] if i <= len(rows) else None
        width = len(row) if _sequence(row) else 0
        if i > p and width == 0:
            errors.append(f'Grid row {i} lies outside the mesh.')
        expected_width = p if i <= p else 0
        for j in range(1, max(expected_width, width) + 1):
            label = f'Grid node ({i}, {j})'
            if i > p or j > p:
                errors.append(f'{label} has no mesh corner at its index.')
                continue
            if j > width:
                errors.append(f'{label} is missing from its mesh corner.')
                continue
            point = row[j - 1]
            pair = None
            if _sequence(point) and len(point) == 2:
                x, y = (_finite_real(value) for value in point)
                if x is not None and y is not None:
                    pair = (x, y)
            coordinates[i, j] = pair
            if pair is None:
                errors.append(f'{label} needs two finite coordinates to locate its mesh corner.')
            elif not (_close(pair[0], (i - 1) / (p - 1)) and _close(pair[1], (j - 1) / (p - 1))):
                errors.append(f'{label} is displaced from its indexed mesh corner.')
    h = 1.0 / (p - 1)
    for (i, j), center in coordinates.items():
        if i in (1, p) or j in (1, p):
            continue
        bad = []
        for di, dj in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            index = (i + di, j + dj)
            neighbor = coordinates.get(index)
            if center is None or neighbor is None:
                bad.append(index)
            elif not (_close(neighbor[0] - center[0], di * h) and _close(neighbor[1] - center[1], dj * h)):
                bad.append(index)
        if bad:
            errors.append(f'Grid node ({i}, {j}) lacks verifiable axial neighbors one mesh step away at {bad}.')
    return errors
