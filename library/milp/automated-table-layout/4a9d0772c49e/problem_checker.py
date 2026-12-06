import math
import random


OBJECTIVE_SENSE = 'minimize'


def _sequence(value):
    return isinstance(value, (list, tuple))


def _at(seq, index):
    if _sequence(seq) and 0 <= index < len(seq):
        return seq[index]
    return None


def _number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def _tolerance(a, b):
    return 1e-6 + 1e-6 * max(abs(a), abs(b))


def _equal(a, b):
    return abs(a - b) <= _tolerance(a, b)


def _le(a, b):
    return a <= b or a - b <= _tolerance(a, b)


def _rectangle(value):
    return _sequence(value) and len(value) == 2 and all(_number(x) for x in value)


def _dimensions(solution, field, size, errors):
    values = solution.get(field)
    if not _sequence(values) or len(values) != size:
        errors.append(f'{field} must contain exactly {size} entries.')
    result = []
    for i in range(size):
        value = _at(values, i)
        if not _number(value):
            errors.append(f'{field}[{i}] must be a finite number.')
            value = None
        elif not _le(0, value):
            errors.append(f'{field}[{i}] must be nonnegative.')
        result.append(value)
    return result


def check_solution(data, solution):
    if not isinstance(solution, dict):
        return ['The solution must provide chosen_configuration, column_widths and row_heights.']
    nr = data['num_rows']
    nc = data['num_columns']
    errors = []
    widths = _dimensions(solution, 'column_widths', nc, errors)
    heights = _dimensions(solution, 'row_heights', nr, errors)
    choices = solution.get('chosen_configuration')
    if not _sequence(choices) or len(choices) != nr:
        errors.append(f'chosen_configuration must contain exactly {nr} rows.')
    column_values = [[] for _ in range(nc)]
    row_values = [[] for _ in range(nr)]
    for r in range(nr):
        row = _at(choices, r)
        if not _sequence(row) or len(row) != nc:
            errors.append(f'chosen_configuration[{r}] must contain exactly {nc} entries.')
        for c in range(nc):
            cell = _at(_at(data.get('cell_configurations'), r), c)
            value = _at(row, c)
            if not _number(value) or not _equal(value, round(value)):
                errors.append(f'Cell ({r}, {c}) needs one integer configuration index.')
                continue
            k = round(value)
            rect = _at(cell, k)
            if not _rectangle(rect):
                errors.append(f'Cell ({r}, {c}) has no listed rectangle at index {k}.')
                continue
            column_values[c].append(rect[0])
            row_values[r].append(rect[1])
    for axis, groups, reported, expected_count in (
        ('Column', column_values, widths, nr),
        ('Row', row_values, heights, nc),
    ):
        for i, values in enumerate(groups):
            if reported[i] is None or not values:
                continue
            largest = max(values)
            if not _le(largest, reported[i]):
                errors.append(f'{axis} {i} is smaller than its largest selected cell dimension {largest}.')
            elif len(values) == expected_count and not _equal(reported[i], largest):
                errors.append(f'{axis} {i} exceeds its largest selected cell dimension {largest}.')
    page = data['page_width']
    reported_over = all(w is not None for w in widths) and not _le(math.fsum(widths), page)
    selected_over = all(column_values) and not _le(math.fsum(max(v) for v in column_values), page)
    if reported_over or selected_over:
        errors.append('The combined column widths exceed the page width.')
    return errors


def solution_objective(data, solution):
    return math.fsum(solution['row_heights'])


def _wrapped_rectangle(words, limit):
    lines = 1
    current = 0
    longest = 0
    for word in words:
        width = len(word)
        if width > limit:
            return None
        if current and current + 1 + width > limit:
            longest = max(longest, current)
            lines += 1
            current = 0
        current = current + 1 + width if current else width
    return max(longest, current), lines


def check_objects(data):
    errors = []
    rows = data.get('cell_configurations')
    if not _sequence(rows):
        return ['cell_configurations is missing or is not a sequence of rows.']
    for r, row in enumerate(rows):
        if not _sequence(row):
            errors.append(f'Configuration row {r} cannot be inspected.')
            continue
        for c, cell in enumerate(row):
            if not _sequence(cell):
                errors.append(f'The configurations of cell ({r}, {c}) cannot be inspected.')
                continue
            words = _at(_at(data.get('cell_texts'), r), c)
            has_text = (r < data['num_rows'] and c < data['num_columns'] and _sequence(words)
                        and len(words) > 0 and all(isinstance(w, str) and w for w in words))
            for k, rect in enumerate(cell):
                name = f'Configuration ({r}, {c}, {k})'
                if not has_text:
                    errors.append(f'{name} lacks the corresponding ordered cell words needed to verify its line breaking.')
                    continue
                if not _rectangle(rect):
                    errors.append(f'{name} lacks a finite width and height for its line breaking.')
                    continue
                width, height = rect
                actual = _wrapped_rectangle(words, round(width))
                if actual is None:
                    errors.append(f'{name} cannot fit a word of its own cell at width {width}.')
                elif not (_equal(width, actual[0]) and _equal(height, actual[1])):
                    errors.append(f'{name} gives ({width}, {height}) but its wrapped text gives {actual}.')
    return errors


def _layout(cells, choices, nr, nc):
    selected = [[cells[r][c][choices[r][c]] for c in range(nc)] for r in range(nr)]
    return {
        'chosen_configuration': choices,
        'column_widths': [max(row[c][0] for row in selected) for c in range(nc)],
        'row_heights': [max(rect[1] for rect in row) for row in selected],
    }


def random_solutions(data, seed, count):
    if count <= 0:
        return []
    rng = random.Random(seed)
    nr, nc = data['num_rows'], data['num_columns']
    cells = data['cell_configurations']
    page = data['page_width']
    positions = [(r, c) for r in range(nr) for c in range(nc)]
    if any(not cells[r][c] for r, c in positions):
        return []
    base = [[min(range(len(cell)), key=lambda k: cell[k][0]) for cell in row] for row in cells]
    minimum = _layout(cells, base, nr, nc)['column_widths']
    minimum_total = math.fsum(minimum)
    if not _le(minimum_total, page):
        return []
    results = []
    seen = set()

    def record(choices):
        key = tuple(tuple(row) for row in choices)
        if key in seen:
            return False
        seen.add(key)
        results.append(_layout(cells, choices, nr, nc))
        return True

    duplicates = 0
    while len(results) < count and duplicates < 5:
        choices = [row[:] for row in base]
        widths = minimum[:]
        total = minimum_total
        rng.shuffle(positions)
        for r, c in positions:
            cell = cells[r][c]
            feasible = [k for k, rect in enumerate(cell)
                        if _le(total + max(0, rect[0] - widths[c]), page)]
            k = rng.choice(feasible)
            choices[r][c] = k
            increase = max(0, cell[k][0] - widths[c])
            total += increase
            widths[c] += increase
        duplicates = 0 if record(choices) else duplicates + 1

    # All feasible layouts connect to the narrowest layout by single-cell changes.
    cursor = 0
    while len(results) < count and cursor < len(results):
        parent = results[cursor]
        cursor += 1
        choices = parent['chosen_configuration']
        widths = parent['column_widths']
        total = math.fsum(widths)
        rng.shuffle(positions)
        for r, c in positions:
            cell = cells[r][c]
            alternatives = list(range(len(cell)))
            rng.shuffle(alternatives)
            for k in alternatives:
                if k == choices[r][c] or not _le(total + max(0, cell[k][0] - widths[c]), page):
                    continue
                neighbor = [row[:] for row in choices]
                neighbor[r][c] = k
                record(neighbor)
                if len(results) == count:
                    return results
    return results
