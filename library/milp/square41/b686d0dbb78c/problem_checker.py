import random


OBJECTIVE_SENSE = 'minimize'


def _integer(value):
    return isinstance(value, int) and not isinstance(value, bool)


def _placements(n):
    for row in range(1, n + 1):
        for col in range(1, n + 1):
            largest = min(n - 1, n - row + 1, n - col + 1)
            for side in range(1, largest + 1):
                yield row, col, side


def _catalog(data, n):
    if 'candidate_placements' in data:
        return data['candidate_placements']
    return list(_placements(n))


def _prefix_sums(table):
    for row in range(1, len(table)):
        running = 0
        for col in range(1, len(table[row])):
            running += table[row][col]
            table[row][col] = running + table[row - 1][col]


def check_solution(data, solution):
    n = data.get('n')
    if not _integer(n) or n < 1:
        return ['The outer square requires a positive integer side length n.']
    values = solution.get('use_square') if isinstance(solution, dict) else None
    if not isinstance(values, (list, tuple)):
        return ['use_square must be a binary list.']

    # A square of side h has (n - h + 1) squared possible origins.
    expected = n * (n + 1) * (2 * n + 1) // 6 - 1
    if len(values) != expected:
        return [f'use_square has {len(values)} entries. The board requires {expected}.']
    labels = _catalog(data, n)
    if not isinstance(labels, (list, tuple)) or len(labels) != expected:
        return [f'The placement list must identify all {expected} binary entries.']

    errors = []
    delta = [[0] * (n + 2) for _ in range(n + 2)]
    for index, value in enumerate(values):
        if not isinstance(value, (int, float)) or value not in (0, 1):
            errors.append(f'use_square[{index}] must equal 0 or 1.')
            continue
        if value == 0:
            continue
        placement = labels[index]
        if not isinstance(placement, (tuple, list)) or len(placement) != 3:
            errors.append(f'Selected entry {index} lacks a row, column, and side triple.')
            continue
        row, col, side = placement
        if not _integer(side) or not 1 <= side < n:
            errors.append(f'Selected entry {index} requires an integer side from 1 through {n - 1}.')
        if not _integer(row) or not _integer(col):
            errors.append(f'Selected entry {index} requires an integer grid origin.')
            continue
        if not _integer(side) or side < 1:
            continue
        end_row, end_col = row + side, col + side
        if row < 1 or col < 1 or end_row > n + 1 or end_col > n + 1:
            errors.append(f'Selected square {tuple(placement)} extends outside the board.')

        # Even an out-of-bounds square can cover some cells inside the board.
        top, left = max(1, row), max(1, col)
        bottom, right = min(n + 1, end_row), min(n + 1, end_col)
        if top < bottom and left < right:
            delta[top][left] += 1
            delta[bottom][left] -= 1
            delta[top][right] -= 1
            delta[bottom][right] += 1

    _prefix_sums(delta)
    for row in range(1, n + 1):
        for col in range(1, n + 1):
            coverage = delta[row][col]
            if coverage != 1:
                errors.append(f'Cell ({row}, {col}) is covered {coverage} times and requires exactly one square.')
    return errors


def solution_objective(data, solution):
    return float(sum(solution['use_square']))


def check_objects(data):
    placements = data.get('candidate_placements')
    if not isinstance(placements, (list, tuple)):
        return ['candidate_placements is missing or is not a placement list.']
    n = data.get('n')
    valid_board = _integer(n) and n >= 1
    width = n if valid_board else 0
    present = [[0] * (width + 1) for _ in range(width + 1)]
    cells = data.get('grid_cells')
    if isinstance(cells, (list, tuple)):
        for cell in cells:
            if isinstance(cell, (list, tuple)) and len(cell) == 2:
                row, col = cell
                if _integer(row) and _integer(col) and 1 <= row <= width and 1 <= col <= width:
                    present[row][col] = 1
    _prefix_sums(present)

    errors = []
    for index, placement in enumerate(placements):
        name = f'candidate_placements[{index}] {placement!r}'
        if isinstance(placement, (list, tuple)) and len(placement) == 3:
            row, col, side = placement
        else:
            row, col, side = None, None, None

        proper_side = valid_board and _integer(side) and 1 <= side < width
        fits = (valid_board and _integer(row) and _integer(col) and _integer(side)
                and 1 <= row <= width - side + 1 and 1 <= col <= width - side + 1)
        if not proper_side:
            errors.append(f'{name} requires an integer side from 1 through n - 1 to define its square block.')
        elif not fits:
            errors.append(f'{name} does not identify a complete square block of board cells.')
        else:
            last_row, last_col = row + side - 1, col + side - 1
            cell_count = (present[last_row][last_col] - present[row - 1][last_col]
                          - present[last_row][col - 1] + present[row - 1][col - 1])
            if cell_count != side * side:
                errors.append(f'{name} is missing {side * side - cell_count} constituent unit cells in grid_cells.')
        if not fits:
            errors.append(f'{name} requires integer origin coordinates from 1 through n - h + 1 in both dimensions.')
    return errors


def _choices(heights, rng):
    n = len(heights)
    row = min(heights)
    col = heights.index(row)
    stop = col
    while stop < n and heights[stop] == row:
        stop += 1
    largest = min(stop - col, n - row, n - 1)
    sides = list(range(1, largest + 1))
    rng.shuffle(sides)
    return row, col, sides


def _tilings(n, rng):
    # Each column is filled from the top down. The first empty cell in
    # row-major order must be the upper-left corner of its covering tile.
    heights = [0] * n
    tiles = []
    stack = [_choices(heights, rng)]
    while stack:
        row, col, sides = stack[-1]
        if not sides:
            stack.pop()
            if tiles:
                old_row, old_col, old_side = tiles.pop()
                heights[old_col:old_col + old_side] = [old_row] * old_side
            continue
        side = sides.pop()
        tiles.append((row, col, side))
        heights[col:col + side] = [row + side] * side
        frame = _choices(heights, rng)
        if frame[0] == n:
            yield tuple(tiles)
        stack.append(frame)


def random_solutions(data, seed, count):
    n = data['n']
    if count <= 0 or n < 2:
        return []
    rng = random.Random(seed)
    labels = _catalog(data, n)
    position = {tuple(placement): index for index, placement in enumerate(labels)}
    solutions = []
    seen = set()
    remaining = _tilings(n, rng)
    for _ in range(count):
        tiles = next(_tilings(n, rng))
        if tiles in seen:
            # Resume a complete traversal to find a new tiling or establish exhaustion.
            tiles = next((candidate for candidate in remaining if candidate not in seen), None)
            if tiles is None:
                break
        seen.add(tiles)
        values = [0] * len(labels)
        for row, col, side in tiles:
            values[position[row + 1, col + 1, side]] = 1
        solutions.append({'use_square': values})
    return solutions