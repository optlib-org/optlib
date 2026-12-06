import math
import random


OBJECTIVE_SENSE = 'minimize'


def _integer(value):
    return type(value) is int or (type(value) is float and value.is_integer())


def _finite_number(value):
    return type(value) is int or (type(value) is float and math.isfinite(value))


def check_objects(data):
    if not isinstance(data, dict):
        return ['The strip width and rectangular item records are missing.']
    errors = []
    width = data.get('strip_width')
    if not _integer(width) or width <= 0:
        errors.append('The strip must have a fixed positive integer width in columns.')
    count = data.get('num_items')
    valid_count = _integer(count) and count >= 0
    if not valid_count:
        errors.append('num_items must be a nonnegative integer.')
    items = data.get('item_dimensions')
    if not isinstance(items, (list, tuple)):
        errors.append('item_dimensions must supply the ordered dimensions of the rectangular items.')
        return errors
    if valid_count and len(items) != count:
        errors.append(f'num_items declares {int(count)} rectangular items, but item_dimensions contains {len(items)} records.')
    for j, pair in enumerate(items):
        if not isinstance(pair, (list, tuple)) or len(pair) != 2:
            errors.append(f'Rectangular item {j} must have an ordered pair [width, height].')
            continue
        item_width, height = pair
        if not _integer(item_width) or item_width <= 0:
            errors.append(f'Rectangular item {j} must have a positive integer width in unit slices.')
        if not _finite_number(height) or height <= 0:
            errors.append(f'Rectangular item {j} must have a finite positive slice height.')
    return errors


def _height_units(items):
    # Binary floating-point heights have power-of-two denominators, so the largest
    # denominator is a common scale. Integer data keep their original units.
    ratios = [height.as_integer_ratio() for _, height in items]
    scale = max((denominator for _, denominator in ratios), default=1)
    units = [numerator * (scale // denominator) for numerator, denominator in ratios]
    return scale, units


def _load_segments(blocks):
    # A block contributes to every column from its start up to its exclusive end.
    changes = {}
    for start, end, height in blocks:
        changes[start] = changes.get(start, 0) + height
        changes[end] = changes.get(end, 0) - height
    load = 0
    previous = 0
    for column in sorted(changes):
        if previous < column and load > 0:
            yield previous, column, load
        load += changes[column]
        previous = column


def check_solution(data, solution):
    errors = check_objects(data)
    if errors:
        return errors
    if not isinstance(solution, dict):
        return ['The solution must supply start_column and makespan.']
    limit = solution.get('makespan')
    valid_limit = _finite_number(limit) and limit >= 0
    if not valid_limit:
        errors.append('makespan must be a finite nonnegative number.')
    starts = solution.get('start_column')
    if not isinstance(starts, (list, tuple)):
        errors.append('start_column must be an array with one integer start per item.')
        return errors
    items = data['item_dimensions']
    if len(starts) != len(items):
        errors.append(f'start_column has {len(starts)} entries and must have exactly {len(items)}.')
    strip_width = int(data['strip_width'])
    scale, heights = _height_units(items)
    blocks = []
    for j, (start, pair) in enumerate(zip(starts, items)):
        width = int(pair[0])
        if not _integer(start):
            errors.append(f'Item {j} must have a single integer starting column.')
            continue
        start = int(start)
        if start < 0 or start + width > strip_width:
            errors.append(f'Item {j} starting at {start} with width {width} does not fit within the strip of width {strip_width}.')
            continue
        blocks.append((start, start + width, heights[j]))
    if valid_limit:
        numerator, denominator = limit.as_integer_ratio()
        for first, end, load in _load_segments(blocks):
            if load * denominator > numerator * scale:
                for column in range(first, end):
                    errors.append(f'The total slice height in column {column} exceeds makespan {limit}.')
    return errors


def solution_objective(data, solution):
    return float(solution['makespan'])


def random_solutions(data, seed, count):
    if count <= 0:
        return []
    errors = check_objects(data)
    if errors:
        raise ValueError(' '.join(errors))
    rng = random.Random(seed)
    items = data['item_dimensions']
    widths = [int(pair[0]) for pair in items]
    strip_width = int(data['strip_width'])
    choices = [strip_width - width + 1 for width in widths]
    if any(size <= 0 for size in choices):
        return []
    scale, heights = _height_units(items)
    total = math.prod(choices)
    results = []
    slack = 0
    while len(results) < count:
        # Sample distinct mixed-radix placement indices without materializing the space.
        batch = min(total, count - len(results))
        selected = set()
        for upper in range(total - batch, total):
            rank = rng.randrange(upper + 1)
            if rank in selected:
                rank = upper
            selected.add(rank)
            starts = []
            for size in choices:
                rank, start = divmod(rank, size)
                starts.append(start)
            blocks = ((p, p + w, h) for p, w, h in zip(starts, widths, heights))
            peak = max((load for _, _, load in _load_segments(blocks)), default=0)
            makespan = (peak + scale - 1) // scale + slack
            results.append({'start_column': starts, 'makespan': makespan})
        slack += 1
    rng.shuffle(results)
    return results