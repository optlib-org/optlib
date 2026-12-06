import math
import random

OBJECTIVE_SENSE = 'maximize'
_OFFSETS = ((0, 0), (1, 0), (-1, 0), (0, 1), (0, -1))


def _sequence(value):
    return isinstance(value, (list, tuple))


def _number(value):
    return type(value) is int or (type(value) is float and math.isfinite(value))


def _row(rows, i):
    return rows[i] if _sequence(rows) and 0 <= i < len(rows) else None


def _geometry(data):
    n = data['num_blocks']
    cells = [None] * n
    occupants = {}
    for i in range(n):
        block = _row(data.get('blocks'), i)
        if not isinstance(block, dict):
            continue
        cell = tuple(block.get(key) for key in ('x', 'y', 'depth'))
        if all(type(v) is int for v in cell) and cell[2] >= 0:
            cells[i] = cell
            occupants.setdefault(cell, []).append(i)
    parents = [[] for _ in range(n)]
    complete = [False] * n
    for i, cell in enumerate(cells):
        if cell is None or len(occupants[cell]) != 1:
            continue
        x, y, depth = cell
        complete[i] = True
        if depth == 0:
            continue
        for dx, dy in _OFFSETS:
            above = occupants.get((x + dx, y + dy, depth - 1), ())
            if len(above) == 1:
                parents[i].append(above[0])
            else:
                complete[i] = False
    return cells, occupants, parents, complete


def _closure(i, parents, readable):
    reached = {i}
    pending = [i]
    while pending:
        child = pending.pop()
        if not readable[child]:
            return None
        for parent in parents[child]:
            if parent not in reached:
                reached.add(parent)
                pending.append(parent)
    return reached


def check_objects(data):
    n = data['num_blocks']
    blocks = data.get('blocks')
    listed = data.get('immediate_predecessors')
    cells, occupants, expected, complete = _geometry(data)
    errors = []
    sizes = []
    frequencies = {}
    for i in range(n):
        block = _row(blocks, i)
        size = None
        if isinstance(block, dict):
            pair = (block.get('width_m'), block.get('height_m'))
            if all(_number(v) and v > 0 for v in pair):
                size = pair
                frequencies[size] = frequencies.get(size, 0) + 1
        sizes.append(size)
    peak = max(frequencies.values(), default=0)
    common = [size for size in frequencies if frequencies[size] == peak]
    names = data.get('attribute_names')
    named = (_sequence(names) and all(isinstance(a, str) for a in names)
             and len(set(names)) == len(names) and 'rock' in names and 'ore' in names)
    actual = [[] for _ in range(n)]
    readable = [False] * n
    for i in range(n):
        label = f'Mine block {i + 1}'
        block = _row(blocks, i)
        reasons = []
        if not isinstance(block, dict) or type(block.get('id')) is not int or block['id'] != i + 1:
            reasons.append('missing or incorrect block ID')
        if cells[i] is None:
            reasons.append('missing or invalid grid coordinates')
        elif len(occupants[cells[i]]) != 1:
            reasons.append(f'shared grid cell {cells[i]}')
        if sizes[i] is None:
            reasons.append('missing or invalid cell dimensions')
        elif len(common) != 1 or sizes[i] != common[0]:
            reasons.append('inconsistent dimensions on the regular grid')
        if reasons:
            errors.append(label + ' violates the grid-cell condition (' + ', '.join(reasons) + ').')
        tonnes = _row(data.get('block_tonnages'), i)
        if not (named and _sequence(tonnes) and len(tonnes) == len(names)
                and all(_number(q) and q >= 0 for q in tonnes)):
            errors.append(label + ' needs a nonnegative finite tonnage for every named attribute, including rock and ore.')
        elif tonnes[names.index('ore')] > tonnes[names.index('rock')]:
            errors.append(label + ' has more ore than total rock tonnage.')
        row = _row(listed, i)
        if (_sequence(row) and all(type(j) is int and 1 <= j <= n for j in row)
                and len(set(row)) == len(row)):
            actual[i] = [j - 1 for j in row]
            readable[i] = True
    for i in range(n):
        label = f'Immediate predecessor set for block {i + 1}'
        if not complete[i]:
            errors.append(label + ' cannot be established from unique cells at the required grid positions.')
        elif not readable[i]:
            errors.append(label + ' requires a list of distinct, existing block IDs.')
        elif set(actual[i]) != set(expected[i]):
            missing = sorted(j + 1 for j in set(expected[i]) - set(actual[i]))
            extra = sorted(j + 1 for j in set(actual[i]) - set(expected[i]))
            errors.append(f'{label} has missing IDs {missing} and unexpected IDs {extra}.')
        else:
            cone = _closure(i, expected, complete)
            if cone is None or _closure(i, actual, readable) != cone:
                errors.append(label + ' fails to establish the full required overlying cone.')
    for rows, kind in ((blocks, 'Mine block'), (listed, 'Immediate predecessor set')):
        if _sequence(rows):
            for i in range(n, len(rows)):
                errors.append(f'{kind} at position {i + 1} has no corresponding block in the declared range.')
    return errors


def check_solution(data, solution):
    n, periods = data['num_blocks'], data['num_periods']
    matrix = solution.get('mined_by_period') if isinstance(solution, dict) else None
    if not _sequence(matrix) or len(matrix) != n:
        return [f'mined_by_period must contain exactly {n} block rows.']
    errors = []
    extraction = [periods] * n
    valid = [True] * n
    for i, row in enumerate(matrix):
        if not _sequence(row) or len(row) != periods:
            errors.append(f'Block {i + 1} must have exactly {periods} statuses.')
            valid[i] = False
            continue
        if any(type(v) not in (int, float, bool) or v not in (0, 1) for v in row):
            errors.append(f'Block {i + 1} has a nonbinary mined status.')
            valid[i] = False
            continue
        if 1 in row:
            first = row.index(1)
            extraction[i] = first
            if 0 in row[first + 1:]:
                errors.append(f'Block {i + 1} returns to unmined status after extraction in period {first + 1}.')
    _, _, parents, complete = _geometry(data)
    names = data['attribute_names']
    loads = [[0] * len(names) for _ in range(periods)]
    for i, t in enumerate(extraction):
        if t == periods:
            continue
        if not complete[i]:
            errors.append(f'Block {i + 1} has an indeterminate required predecessor set at extraction.')
        late = sorted(j + 1 for j in parents[i] if valid[j] and extraction[j] > t)
        if late:
            errors.append(f'Block {i + 1} is extracted in period {t + 1} before required blocks {late}.')
        for a in range(len(names)):
            loads[t][a] += data['block_tonnages'][i][a]
    for t, row in enumerate(loads):
        for a, load in enumerate(row):
            limit = data['period_capacities'][t][a]
            if load > limit:
                errors.append(f'Period {t + 1} uses {load} tonnes of {names[a]}, exceeding {limit}.')
    return errors


def solution_objective(data, solution):
    rows = solution['mined_by_period']
    cash = data['discounted_cash_flows']
    return math.fsum(cash[i][row.index(1)] for i, row in enumerate(rows) if 1 in row)


def _schedules(data, geometry, rng):
    cells, _, parents, complete = geometry
    n, periods = data['num_blocks'], data['num_periods']
    tonnes, limits = data['block_tonnages'], data['period_capacities']
    attributes = range(len(data['attribute_names']))
    order = list(range(n))
    rng.shuffle(order)
    order.sort(key=lambda i: cells[i][2] if cells[i] is not None else -1)
    extraction = [periods] * n
    loads = [[0 for _ in attributes] for _ in range(periods)]
    inclusion = rng.random()
    stack = []
    level = 0
    while level >= 0:
        if level == n:
            yield tuple(extraction)
            level -= 1
            continue
        i = order[level]
        old = extraction[i]
        if old < periods:
            for a in attributes:
                loads[old][a] -= tonnes[i][a]
            extraction[i] = periods
        if len(stack) == level:
            options = []
            if complete[i]:
                earliest = max((extraction[j] for j in parents[i]), default=0)
                for t in range(earliest, periods):
                    if all(loads[t][a] + tonnes[i][a] <= limits[t][a] for a in attributes):
                        options.append(t)
            rng.shuffle(options)
            if rng.random() < inclusion:
                options.append(periods)
            else:
                options.insert(0, periods)
            stack.append(iter(options))
        choice = next(stack[level], None)
        if choice is None:
            stack.pop()
            level -= 1
            continue
        extraction[i] = choice
        if choice < periods:
            for a in attributes:
                loads[choice][a] += tonnes[i][a]
        level += 1


def random_solutions(data, seed, count):
    if count <= 0:
        return []
    rng = random.Random(seed)
    geometry = _geometry(data)
    periods = data['num_periods']
    results, seen = [], set()
    stream = _schedules(data, geometry, rng)
    duplicates = 0
    while len(results) < count:
        times = next(stream, None)
        if times is None:
            break
        if times in seen:
            duplicates += 1
        else:
            seen.add(times)
            matrix = [[int(t >= first) for t in range(periods)] for first in times]
            results.append({'mined_by_period': matrix})
        if duplicates < 5 and len(results) < count:
            stream = _schedules(data, geometry, rng)
    return results
