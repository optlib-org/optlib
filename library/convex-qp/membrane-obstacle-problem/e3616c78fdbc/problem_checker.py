import math
import random
import numpy as np


OBJECTIVE_SENSE = 'minimize'


def _length(value):
    if isinstance(value, (list, tuple, np.ndarray)):
        try:
            return len(value)
        except TypeError:
            pass
    return -1


def _real(value):
    if isinstance(value, (bool, np.bool_)) or not isinstance(value, (int, float, np.integer, np.floating)):
        return None
    try:
        number = float(value)
    except (ValueError, OverflowError):
        return None
    return number if math.isfinite(number) else None


def _tolerance(a, b):
    return 1e-6 + 1e-6 * max(abs(a), abs(b))


def _dimensions(data):
    sizes = (data.get('py'), data.get('px'))
    for size in sizes:
        if isinstance(size, (bool, np.bool_)) or not isinstance(size, (int, np.integer)) or size < 2:
            raise ValueError('The unit-square grid requires integer py and px of at least two.')
    return int(sizes[0]), int(sizes[1])


def _obstacle_factors(data, py, px):
    hy, hx = 1.0 / (py - 1), 1.0 / (px - 1)
    row_sine = [math.sin(data['obstacle_frequency_1'] * (i * hy)) for i in range(py)]
    column_sine = [math.sin(data['obstacle_frequency_2'] * (j * hx)) for j in range(px)]
    return row_sine, column_sine


def _read_deflection(solution, py, px):
    field = solution.get('deflection') if isinstance(solution, dict) else None
    rows = _length(field)
    errors = []
    if rows < 0:
        return [], ['The solution must contain a two-dimensional deflection array.']
    if rows != py:
        errors.append(f'Deflection must have {py} rows and has {rows}.')
    values = []
    for i in range(min(rows, py)):
        row = field[i]
        columns = _length(row)
        if columns != px:
            errors.append(f'Deflection row {i + 1} must contain {px} node heights.')
        parsed = []
        for j in range(min(columns, px)):
            height = _real(row[j])
            if height is None:
                errors.append(f'Deflection at node [{i + 1},{j + 1}] must be a finite real number.')
            parsed.append(height)
        values.append(parsed)
    return values, errors


def check_solution(data, solution):
    py, px = _dimensions(data)
    values, errors = _read_deflection(solution, py, px)
    row_sine, column_sine = _obstacle_factors(data, py, px)
    for i, row in enumerate(values):
        for j, height in enumerate(row):
            if height is None:
                continue
            if i in (0, py - 1) or j in (0, px - 1):
                if abs(height) > _tolerance(height, 0.0):
                    errors.append(f'Boundary node [{i + 1},{j + 1}] has height {height} and must have height zero.')
                continue
            lower = row_sine[i] * column_sine[j]
            if lower - height > _tolerance(height, lower):
                errors.append(f'Interior node [{i + 1},{j + 1}] has height {height} below its obstacle {lower}.')
            if height - 2000.0 > _tolerance(height, 2000.0):
                errors.append(f'Interior node [{i + 1},{j + 1}] has height {height} above 2000.')
    return errors


def solution_objective(data, solution):
    py, px = _dimensions(data)
    values, errors = _read_deflection(solution, py, px)
    if errors:
        raise ValueError(errors[0])
    hx, hy = 1.0 / (px - 1), 1.0 / (py - 1)
    load = -float(data['force_constant']) * hx * hy
    row_weight = hy / (4.0 * hx)
    column_weight = hx / (4.0 * hy)

    def terms():
        for i in range(1, py - 1):
            for j in range(1, px - 1):
                v = values[i][j]
                row_term = (values[i - 1][j] - v) ** 2 + (values[i + 1][j] - v) ** 2
                column_term = (values[i][j - 1] - v) ** 2 + (values[i][j + 1] - v) ** 2
                yield load * v + row_weight * row_term + column_weight * column_term

    return math.fsum(terms())


def random_solutions(data, seed, count):
    if count <= 0:
        return []
    py, px = _dimensions(data)
    if min(py, px) == 2:
        return [{'deflection': [[0.0] * px for _ in range(py)]}]
    rng = random.Random(seed)
    row_sine, column_sine = _obstacle_factors(data, py, px)
    samples = []
    for _ in range(count):
        values = [[0.0] * px for _ in range(py)]
        for i in range(1, py - 1):
            for j in range(1, px - 1):
                lower = row_sine[i] * column_sine[j]
                values[i][j] = rng.uniform(lower, 2000.0)
        samples.append({'deflection': values})
    return samples


def check_objects(data):
    points = data.get('discretized_point')
    rows = _length(points)
    try:
        py, px = _dimensions(data)
    except ValueError as exc:
        errors = [str(exc)]
        for i in range(rows):
            for j in range(_length(points[i])):
                errors.append(f'Grid node [{i + 1},{j + 1}] cannot be checked as a cell corner without valid grid dimensions.')
        return errors

    issues = {}
    owners = {}
    layout_errors = []
    if rows != py:
        layout_errors.append(f'The grid node array must have {py} rows.')
    for i in range(max(py, rows)):
        row = points[i] if i < rows else None
        columns = _length(row)
        if i >= py and columns <= 0:
            layout_errors.append(f'Grid row {i + 1} lies outside the declared grid.')
        expected_columns = px if i < py else 0
        for j in range(max(expected_columns, columns)):
            reasons = []
            if i >= py or j >= px:
                reasons.append('lies outside the declared grid index range')
            if j >= columns:
                reasons.append('is missing its grid-corner coordinates')
            else:
                point = row[j]
                pair = tuple(_real(value) for value in point) if _length(point) == 2 else ()
                if len(pair) != 2 or None in pair:
                    reasons.append('requires a pair of finite real corner coordinates')
                else:
                    owners.setdefault(pair, []).append((i, j))
                    if i < py and j < px:
                        expected = (i / (py - 1), j / (px - 1))
                        if any(abs(a - b) > _tolerance(a, b) for a, b in zip(pair, expected)):
                            reasons.append(f'has coordinates {pair} but its indexed cell corner is {expected}')
            if reasons:
                issues[i, j] = reasons
    for positions in owners.values():
        if len(positions) > 1:
            for position in positions:
                issues.setdefault(position, []).append('shares its coordinate pair with another grid node')
    for (i, j), reasons in sorted(issues.items()):
        layout_errors.append(f'Grid node [{i + 1},{j + 1}] ' + ' and '.join(reasons) + '.')
    return layout_errors
