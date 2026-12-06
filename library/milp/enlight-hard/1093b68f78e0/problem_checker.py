import random
import numpy as np


OBJECTIVE_SENSE = 'minimize'


def _sequence(value):
    return isinstance(value, (list, tuple)) or (isinstance(value, np.ndarray) and value.ndim > 0)


def _binary(value):
    return isinstance(value, (bool, int, float, np.bool_, np.integer, np.floating)) and value in (0, 1)


def _grid_errors(grid, n, name):
    if not _sequence(grid) or len(grid) != n:
        return [f'{name} must have {n} rows.']
    for r, row in enumerate(grid):
        if not _sequence(row) or len(row) != n:
            return [f'{name} row {r} must have {n} cells.']
        for c, value in enumerate(row):
            if not _binary(value):
                return [f'{name}[{r}][{c}] must be a binary value.']
    return []


def check_objects(data):
    n = data.get('board_size')
    if isinstance(n, (bool, np.bool_)) or not isinstance(n, (int, np.integer)) or n < 1:
        return ['The board requires a positive integer board_size.']
    return _grid_errors(data.get('initial_states'), int(n), 'Board initial_states')


def check_solution(data, solution):
    errors = check_objects(data)
    if errors:
        return errors
    n = int(data['board_size'])
    pressed = solution.get('pressed') if isinstance(solution, dict) else None
    errors = _grid_errors(pressed, n, 'pressed')
    if errors:
        return errors
    lights = [[int(bit) for bit in row] for row in data['initial_states']]
    for r, row in enumerate(pressed):
        for c, press in enumerate(row):
            if press:
                for i, j in ((r, c), (r - 1, c), (r + 1, c), (r, c - 1), (r, c + 1)):
                    if 0 <= i < n and 0 <= j < n:
                        lights[i][j] ^= 1
    return [f'Bulb ({r}, {c}) remains on.' for r in range(n) for c in range(n) if lights[r][c]]


def solution_objective(data, solution):
    pressed = solution.get('pressed') if isinstance(solution, dict) else None
    errors = _grid_errors(pressed, int(data['board_size']), 'pressed')
    if errors:
        raise ValueError(errors[0])
    return float(sum(int(press) for row in pressed for press in row))


def _chase(states, first, mask):
    # Bit c represents column c. Once a press row is chosen, the next is forced.
    above = 0
    current = first
    presses = []
    for state in states:
        presses.append(current)
        horizontal = ((current << 1) & mask) ^ (current >> 1)
        below = state ^ above ^ current ^ horizontal
        above, current = current, below
    # A press below the board is impossible, so the last residual must vanish.
    return presses, current


def _first_row_space(states, n, mask):
    blank = [0] * n
    pivots = {}
    kernel = []
    for c in range(n):
        first = 1 << c
        _, effect = _chase(blank, first, mask)
        while effect:
            pivot = effect.bit_length() - 1
            if pivot not in pivots:
                pivots[pivot] = (effect, first)
                break
            other_effect, other_first = pivots[pivot]
            effect ^= other_effect
            first ^= other_first
        if effect == 0:
            # This dependency contains column c and only earlier columns besides c.
            kernel.append(first)

    _, residual = _chase(states, 0, mask)
    particular = 0
    while residual:
        pivot = residual.bit_length() - 1
        if pivot not in pivots:
            return None, kernel
        effect, first = pivots[pivot]
        residual ^= effect
        particular ^= first
    return particular, kernel


def random_solutions(data, seed, count):
    if count <= 0:
        return []
    errors = check_objects(data)
    if errors:
        raise ValueError(errors[0])
    n = int(data['board_size'])
    mask = (1 << n) - 1
    states = [sum(int(bit) << c for c, bit in enumerate(row)) for row in data['initial_states']]
    particular, kernel = _first_row_space(states, n, mask)
    if particular is None:
        return []

    rng = random.Random(seed)
    remaining = 1 << len(kernel)
    replacements = {}
    solutions = []
    for _ in range(min(count, remaining)):
        # Draw a kernel combination without replacement using a partial shuffle.
        index = rng.randrange(remaining)
        combination = replacements.get(index, index)
        remaining -= 1
        last = replacements.pop(remaining, remaining)
        if index != remaining:
            replacements[index] = last
        first = particular
        while combination:
            bit = combination & -combination
            first ^= kernel[bit.bit_length() - 1]
            combination ^= bit
        rows, _ = _chase(states, first, mask)
        pressed = [[(row >> c) & 1 for c in range(n)] for row in rows]
        solutions.append({'pressed': pressed})
    return solutions
