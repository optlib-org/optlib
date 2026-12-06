import random
import numpy as np


OBJECTIVE_SENSE = 'minimize'
ATOL = 1e-6
RTOL = 1e-6


def _integer(value):
    return isinstance(value, (int, np.integer)) and not isinstance(value, (bool, np.bool_))


def check_objects(data):
    errors = []
    n = data.get('block_order')
    side = int(n) ** 2 if _integer(n) and n > 0 else None
    clues = data.get('clues')
    if not isinstance(clues, (list, tuple)):
        return ['The clues field must contain a collection of clue triples.']
    if side is None:
        errors.append('The block order must be a positive integer.')
    groups = {}
    valid = []
    for index, clue in enumerate(clues):
        label = f'Clue {index + 1} ({clue!r})'
        if not isinstance(clue, (list, tuple)) or len(clue) != 3:
            errors.append(f'{label} must give a row, column and symbol.')
            continue
        if not all(_integer(x) for x in clue):
            errors.append(f'{label} must have integer coordinates and symbol.')
            continue
        if side is None:
            errors.append(f'{label} cannot be located without a valid block order.')
            continue
        if not all(1 <= x <= side for x in clue):
            errors.append(f'{label} must have all three entries in 1 through {side}.')
            continue
        r, c, k = (int(x) - 1 for x in clue)
        block = (r // n) * n + c // n
        keys = (('cell', r, c), ('row', r, k), ('column', c, k), ('block', block, k))
        for key in keys:
            groups.setdefault(key, []).append(index)
        valid.append((index, label, keys))
    for index, label, keys in valid:
        peers = set()
        for key in keys:
            peers.update(groups[key])
        peers.discard(index)
        if peers:
            others = ', '.join(str(j + 1) for j in sorted(peers))
            errors.append(f'{label} duplicates a given cell or conflicts with another given placement (clue indices {others}).')
    return errors


def _array(data, solution):
    side = int(data['block_order']) ** 2
    if not isinstance(solution, dict) or 'cell_number_selected' not in solution:
        raise ValueError('The full cell_number_selected array is required.')
    try:
        values = np.asarray(solution['cell_number_selected'])
    except (TypeError, ValueError, OverflowError):
        raise ValueError('cell_number_selected must be a rectangular numeric array.')
    if values.shape != (side, side, side):
        raise ValueError(f'cell_number_selected must have shape ({side}, {side}, {side}), received {values.shape}.')
    if values.dtype.kind not in 'biuf':
        raise ValueError('Every indicator must be a real number.')
    return values.astype(float)


def _close(values, target):
    return np.isclose(values, target, atol=ATOL, rtol=RTOL)


def check_solution(data, solution):
    errors = check_objects(data)
    if errors:
        return errors
    try:
        values = _array(data, solution)
    except ValueError as exc:
        return [str(exc)]
    n = int(data['block_order'])
    side = n * n
    zeros = _close(values, 0)
    ones = _close(values, 1)
    for r, c, k in np.argwhere(~(zeros | ones)):
        errors.append(f'Indicator ({r + 1}, {c + 1}, {k + 1}) must be binary.')
    bits = np.where(zeros, 0.0, np.where(ones, 1.0, values))
    with np.errstate(invalid='ignore', over='ignore'):
        cells = bits.sum(axis=2)
        rows = bits.sum(axis=1)
        columns = bits.sum(axis=0)
        blocks = bits.reshape(n, n, n, n, side).sum(axis=(1, 3)).reshape(side, side)
    for r, c in np.argwhere(~_close(cells, 1)):
        errors.append(f'Cell ({r + 1}, {c + 1}) must contain exactly one symbol.')
    for kind, totals in (('Row', rows), ('Column', columns), ('Block', blocks)):
        for unit, k in np.argwhere(~_close(totals, 1)):
            errors.append(f'{kind} {unit + 1} must contain symbol {k + 1} exactly once.')
    for row, column, symbol in data['clues']:
        r, c, k = row - 1, column - 1, symbol - 1
        if not ones[r, c, k] or not zeros[r, c, :k].all() or not zeros[r, c, k + 1:].all():
            errors.append(f'Clue ({row}, {column}, {symbol}) requires its symbol alone in the given cell.')
    return errors


def solution_objective(data, solution):
    values = _array(data, solution)
    n = int(data['block_order'])
    blocks = values.reshape(n, n, n, n, n * n)
    diagonal = float(np.square(values).sum())

    def pair_products(totals):
        return (float(np.square(totals).sum()) - diagonal) * 0.5

    conflicts = pair_products(values.sum(axis=2))
    conflicts += pair_products(values.sum(axis=1))
    conflicts += pair_products(values.sum(axis=0))
    conflicts += pair_products(blocks.sum(axis=(1, 3)))
    # Remove the extra copy of each same-symbol row/block or column/block pair.
    conflicts -= pair_products(blocks.sum(axis=3))
    conflicts -= pair_products(blocks.sum(axis=1))
    return float(-values.sum() + data['penalty_weight'] * conflicts)


def _hint(data):
    hint = data.get('feasibility_witness')
    if not isinstance(hint, dict):
        return None
    side = int(data['block_order']) ** 2
    bits = np.zeros((side, side, side), dtype=int)
    for r, c, k in data['clues']:
        bits[r - 1, c - 1, k - 1] = 1
    for r in range(side):
        for c in range(side):
            for k in range(side):
                if hint.get(f'z_{r + 1}_{c + 1}_{k + 1}') == 1:
                    bits[r, c, k] = 1
    if check_solution(data, {'cell_number_selected': bits}):
        return None
    return tuple(int(k) for k in bits.argmax(axis=2).flat)


def _encode(grid, side):
    bits = np.zeros((side * side, side), dtype=int)
    bits[np.arange(side * side), list(grid)] = 1
    return {'cell_number_selected': bits.reshape(side, side, side).tolist()}


def random_solutions(data, seed, count):
    if count <= 0 or check_objects(data):
        return []
    rng = random.Random(seed)
    n = int(data['block_order'])
    side = n * n
    cells = side * side
    hint = _hint(data)
    if hint is None and not data['clues']:
        symbols = rng.sample(range(side), side)
        hint = tuple(symbols[(n * (r % n) + r // n + c) % side] for r in range(side) for c in range(side))
    found = [] if hint is None else [hint]
    seen = set(found)
    # A placement covers one cell and three distinct unit-symbol requirements.
    columns = {key: set() for key in range(4 * cells)}
    covers = []
    for r in range(side):
        for c in range(side):
            block = (r // n) * n + c // n
            for k in range(side):
                keys = (r * side + c, cells + r * side + k, 2 * cells + c * side + k, 3 * cells + block * side + k)
                placement = len(covers)
                covers.append(keys)
                for key in keys:
                    columns[key].add(placement)

    def select(placement):
        removed = []
        for key in covers[placement]:
            members = columns.pop(key)
            removed.append((key, members))
            for member in members:
                for other in covers[member]:
                    if other in columns:
                        columns[other].remove(member)
        return removed

    def restore(removed):
        for key, members in reversed(removed):
            for member in members:
                for other in covers[member]:
                    if other in columns:
                        columns[other].add(member)
            columns[key] = members

    grid = [-1] * cells
    for r, c, k in data['clues']:
        cell = (r - 1) * side + c - 1
        grid[cell] = k - 1
        select(cell * side + k - 1)
    priority = list(columns)
    rng.shuffle(priority)
    ranks = {key: rank for rank, key in enumerate(priority)}
    target = count + 1 if hint is not None else count
    remaining = max(12000, 8 * cells * min(target, 20))

    def search():
        nonlocal remaining
        if remaining <= 0 or len(found) >= target:
            return
        remaining -= 1
        if not columns:
            candidate = tuple(grid)
            if candidate not in seen:
                seen.add(candidate)
                found.append(candidate)
            return
        key = min(columns, key=lambda item: (len(columns[item]), ranks[item]))
        options = sorted(columns[key])
        rng.shuffle(options)
        if hint is not None:
            options.sort(key=lambda p: hint[p // side] != p % side)
        for placement in options:
            cell, symbol = divmod(placement, side)
            grid[cell] = symbol
            removed = select(placement)
            search()
            restore(removed)
            grid[cell] = -1
            if len(found) >= target or remaining <= 0:
                break

    search()
    rng.shuffle(found)
    return [_encode(grid_values, side) for grid_values in found[:count]]