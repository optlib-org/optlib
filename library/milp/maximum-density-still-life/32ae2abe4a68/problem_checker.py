import math
import random
import numpy as np


OBJECTIVE_SENSE = 'maximize'


_NEIGHBOURS = ((-1, -1), (-1, 0), (-1, 1), (0, -1), (0, 1), (1, -1), (1, 0), (1, 1))


_MOTIFS = (
    ('11', '11'),
    ('010', '101', '010'),
    ('110', '101', '010'),
    ('110', '101', '011'),
    ('0110', '1001', '0110'),
    ('0110', '1001', '0101', '0010'),
    ('0110', '1001', '1001', '0110'),
)


def _entry(container, index):
    if isinstance(container, dict) and index not in container:
        return container[str(index)]
    return container[index]


def _bit(value):
    if not isinstance(value, (int, float, np.integer, np.floating, np.bool_)):
        return None
    if value < -1 or value > 2:
        return None
    x = float(value)
    if math.isfinite(x):
        for b in (0, 1):
            if abs(x - b) <= 1e-6 + 1e-6 * max(abs(x), b):
                return b
    return None


def _read_board(n, solution):
    side = n + 2
    containers = (list, tuple, dict, np.ndarray)
    try:
        board = solution['cell_alive']
        if not isinstance(board, containers) or len(board) != side:
            return None, [f'cell_alive must contain {side} rows, including the ring.']
        live = set()
        for i in range(side):
            row = _entry(board, i)
            if not isinstance(row, containers) or len(row) != side:
                return None, [f'Row {i} must contain {side} cells, including the ring.']
            for j in range(side):
                bit = _bit(_entry(row, j))
                if bit is None:
                    return None, [f'Cell ({i}, {j}) must have a finite binary state.']
                if bit == 1:
                    live.add((i, j))
    except (KeyError, IndexError, TypeError):
        return None, [f'cell_alive must provide every row and column index from 0 through {n + 1}.']
    return live, []


def _life_errors(live):
    counts = {}
    for i, j in live:
        for di, dj in _NEIGHBOURS:
            cell = (i + di, j + dj)
            counts[cell] = counts.get(cell, 0) + 1
    errors = []
    for cell in live:
        neighbours = counts.get(cell, 0)
        if neighbours < 2 or neighbours > 3:
            errors.append(f'Live cell {cell} dies with {neighbours} live neighbours.')
            break
    for cell, neighbours in counts.items():
        if neighbours == 3 and cell not in live:
            errors.append(f'Dead cell {cell} becomes alive with exactly three live neighbours.')
            break
    return errors


def check_solution(data, solution):
    n = data['n']
    live, errors = _read_board(n, solution)
    if errors:
        return errors
    for i, j in live:
        if not (1 <= i <= n and 1 <= j <= n):
            errors.append(f'Ring cell ({i}, {j}) must be dead.')
            break
    errors.extend(_life_errors(live))
    return errors


def solution_objective(data, solution):
    n = data['n']
    live, errors = _read_board(n, solution)
    if errors:
        raise ValueError(errors[0])
    return float(sum(1 for i, j in live if 1 <= i <= n and 1 <= j <= n))


def _solution(n, live):
    board = [[0] * (n + 2) for _ in range(n + 2)]
    for i, j in live:
        board[i][j] = 1
    return {'cell_alive': board}


def _small_solutions(n, rng, count):
    cells = [(i, j) for i in range(1, n + 1) for j in range(1, n + 1)]
    limit = 1 << len(cells)
    mask = rng.randrange(limit)
    # An odd stride visits every mask exactly once modulo a power of two.
    stride = rng.randrange(1, limit, 2)
    result = []
    for _ in range(limit):
        live = {cell for k, cell in enumerate(cells) if mask & (1 << k)}
        if not _life_errors(live):
            result.append(_solution(n, live))
            if len(result) == count:
                break
        mask = (mask + stride) % limit
    return result


def _motif_variants():
    variants = set()
    for rows in _MOTIFS:
        cells = [(i, j) for i, row in enumerate(rows) for j, bit in enumerate(row) if bit == '1']
        for _ in range(4):
            for sign in (-1, 1):
                oriented = [(i, sign * j) for i, j in cells]
                top = min(i for i, j in oriented)
                left = min(j for i, j in oriented)
                variants.add(tuple(sorted((i - top, j - left) for i, j in oriented)))
            cells = [(j, -i) for i, j in cells]
    return [(cells, 1 + max(i for i, j in cells), 1 + max(j for i, j in cells)) for cells in sorted(variants)]


def random_solutions(data, seed, count):
    if count <= 0:
        return []
    n = data['n']
    rng = random.Random(seed)
    if n <= 4:
        return _small_solutions(n, rng, count)
    variants = _motif_variants()
    seen = set()
    result = []
    duplicates = 0
    while len(result) < count and duplicates < 64:
        live = set()
        for _ in range(rng.randint(0, n * n // 4)):
            cells, height, width = rng.choice(variants)
            top = rng.randint(1, n - height + 1)
            left = rng.randint(1, n - width + 1)
            candidate = live.union((top + i, left + j) for i, j in cells)
            if candidate != live and not _life_errors(candidate):
                live = candidate
        key = frozenset(live)
        if key in seen:
            duplicates += 1
        else:
            seen.add(key)
            result.append(_solution(n, live))
            duplicates = 0
    return result