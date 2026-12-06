import math
import random
import numpy as np


OBJECTIVE_SENSE = 'maximize'
ABS_TOL = 1e-6
REL_TOL = 1e-6


def _tolerance(a, b):
    return ABS_TOL + REL_TOL * max(abs(a), abs(b))


def _close(a, b):
    return abs(a - b) <= _tolerance(a, b)


def _number(value):
    if not isinstance(value, (int, float, np.integer, np.floating, np.bool_)):
        return None
    try:
        value = float(value)
    except (OverflowError, ValueError):
        return None
    return value if math.isfinite(value) else None


def _has_length(value, n):
    if isinstance(value, np.ndarray):
        return value.ndim > 0 and len(value) == n
    return isinstance(value, (list, tuple)) and len(value) == n


def _read_board(solution, field, n, errors):
    board = solution.get(field)
    if not _has_length(board, n) or any(not _has_length(row, n) for row in board):
        errors.append(f'{field} must have {n} rows and {n} columns per row.')
        return None
    values = []
    valid = True
    for r, row in enumerate(board):
        parsed = []
        for c, entry in enumerate(row):
            value = _number(entry)
            if value is None or not (_close(value, 0.0) or _close(value, 1.0)):
                errors.append(f'{field} at ({r + 1}, {c + 1}) must be binary.')
                valid = False
            parsed.append(value)
        values.append(parsed)
    return values if valid else None


def _lines(row, col):
    return (row, col, row - col, row + col)


def check_solution(data, solution):
    n = data['n']
    if not isinstance(solution, dict):
        return ['The solution must contain black_queen, white_queen and army_size.']
    errors = []
    black = _read_board(solution, 'black_queen', n, errors)
    white = _read_board(solution, 'white_queen', n, errors)
    size = _number(solution.get('army_size'))
    if size is None or not _close(size, round(size)) or size < -_tolerance(size, 0.0):
        errors.append('army_size must be a nonnegative integer.')
    if size is not None:
        for color, board in (('Black', black), ('White', white)):
            if board is not None:
                total = math.fsum(value for row in board for value in row)
                if not _close(total, size):
                    errors.append(f'{color} queen count {total:g} differs from army_size {size:g}.')
    if black is None or white is None:
        return errors

    # The largest black entry on a line gives its tightest constraint for each white entry.
    maxima = [{} for _ in range(4)]
    for r in range(n):
        for c in range(n):
            for direction, line in enumerate(_lines(r, c)):
                best = maxima[direction].get(line)
                if best is None or black[r][c] > best[0]:
                    maxima[direction][line] = (black[r][c], r, c)
    for r in range(n):
        for c in range(n):
            for direction, line in enumerate(_lines(r, c)):
                value, br, bc = maxima[direction][line]
                pair_sum = value + white[r][c]
                if pair_sum > 1.0 + _tolerance(pair_sum, 1.0):
                    errors.append(f'Black at ({br + 1}, {bc + 1}) and white at ({r + 1}, {c + 1}) violate the opposing-queen constraint.')
                    return errors
    return errors


def solution_objective(data, solution):
    return float(solution['army_size'])


def _make_solution(n, black, white):
    solution = {'army_size': len(black)}
    for field, squares in (('black_queen', black), ('white_queen', white)):
        board = [[0] * n for _ in range(n)]
        for r, c in squares:
            board[r][c] = 1
        solution[field] = board
    return solution


def random_solutions(data, seed, count):
    if count <= 0:
        return []
    rng = random.Random(seed)
    n = data['n']
    if n <= 2:
        return [_make_solution(n, [], [])]
    squares = [(r, c) for r in range(n) for c in range(n)]
    solutions = []
    seen = set()
    for _ in range(32 + 8 * count):
        order = squares.copy()
        rng.shuffle(order)
        black = []
        safe_white = squares
        for r, c in order:
            remaining = [(wr, wc) for wr, wc in safe_white if wr != r and wc != c and abs(wr - r) != abs(wc - c)]
            if len(remaining) > len(black):
                black.append((r, c))
                safe_white = remaining
        size = len(black)
        if rng.randrange(3) == 0:
            size = rng.randint(0, size)
        black = rng.sample(black, size)
        white = rng.sample(safe_white, size)
        key = (frozenset(black), frozenset(white))
        if key in seen:
            continue
        seen.add(key)
        solutions.append(_make_solution(n, black, white))
        if len(solutions) == count:
            break
    return solutions
