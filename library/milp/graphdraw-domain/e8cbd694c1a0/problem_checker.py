"""Solution checker for the graph-drawing placement problem of graphdraw-domain.

Each symbol takes an integer lower-left corner that keeps its outline inside the canvas [1, canvas] on both axes.
Every pair of symbols is separated, with the clearance between their outlines, along at least one axis in one
direction (row groups R2, R3, R5; the triangle rows R1 hold for every separated placement). Each connection's
length is the Manhattan distance between the centers of its two symbols (R4, R7, R8) and each symbol's displacement
is the Manhattan distance of its center from the canvas center (R6, R9). The objective weights the connection
lengths by 2 * (canvas + 1) and adds the displacements.
"""
import math
import random


OBJECTIVE_SENSE = 'minimize'
TOLERANCE = 1e-6


def _real(value):
    if value is None or isinstance(value, (str, bytes)):
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def _integer(value):
    number = _real(value)
    if number is None or abs(number - round(number)) > TOLERANCE:
        return None
    return int(round(number))


def _separated(data, pos, i, j):
    extent = [data['symbols'][i]['extent'], data['symbols'][j]['extent']]
    gap = data['clearance']
    for a in range(2):
        if pos[i][a] + extent[0][a] + gap <= pos[j][a] or pos[j][a] + extent[1][a] + gap <= pos[i][a]:
            return True
    return False


def check_solution(data, solution):
    canvas = data['canvas']
    symbols = data['symbols']
    n = len(symbols)
    raw = solution.get('positions') if isinstance(solution, dict) else None
    if not isinstance(raw, (list, tuple)) or len(raw) != n:
        return [f'positions must give one [horizontal, vertical] corner for each of the {n} symbols.']
    issues = []
    pos = []
    for i, corner in enumerate(raw):
        values = [_integer(v) for v in corner] if isinstance(corner, (list, tuple)) and len(corner) == 2 else None
        if values is None or None in values:
            issues.append(f'positions[{i}] must be two integer coordinates; got {corner!r}.')
            pos.append(None)
            continue
        pos.append(values)
        for a, axis in enumerate(('horizontal', 'vertical')):
            size = symbols[i]['extent'][a]
            if not 1 <= values[a] <= canvas - size:
                issues.append(f'Symbol {i} spans {values[a]} to {values[a] + size} on the {axis} axis, outside the '
                              f'canvas [1, {canvas}].')
    for i in range(n):
        for j in range(i + 1, n):
            if pos[i] is not None and pos[j] is not None and not _separated(data, pos, i, j):
                issues.append(f'Symbols {i} and {j} are not separated by the clearance {data["clearance"]} along '
                              'either axis.')
    return issues


def solution_objective(data, solution):
    canvas = data['canvas']
    symbols = data['symbols']
    centers = [[int(round(float(v))) + symbols[i]['extent'][a] / 2 for a, v in enumerate(corner)]
               for i, corner in enumerate(solution['positions'])]
    middle = (canvas + 1) / 2
    lengths = math.fsum(abs(centers[i][a] - centers[j][a]) for i, j in data['connections'] for a in range(2))
    displacement = math.fsum(abs(center[a] - middle) for center in centers for a in range(2))
    return float(2 * (canvas + 1) * lengths + displacement)


def _grid(rng, data):
    """Symbols in random cells of a grid whose cells hold the largest symbol with its clearance, each shifted at
    random within its cell."""
    canvas = data['canvas']
    symbols = data['symbols']
    gap = data['clearance']
    n = len(symbols)
    cell = [max(s['extent'][a] for s in symbols) + gap for a in range(2)]
    fit = [(canvas - 1 - (cell[a] - gap)) // cell[a] + 1 for a in range(2)]
    if fit[0] < 1 or fit[1] < 1 or fit[0] * fit[1] < n:
        return None
    slack = [canvas - 1 - (fit[a] - 1) * cell[a] - (cell[a] - gap) for a in range(2)]
    origin = [1 + rng.randint(0, slack[a]) for a in range(2)]
    slots = rng.sample(range(fit[0] * fit[1]), n)
    positions = []
    for i, slot in enumerate(slots):
        index = [slot % fit[0], slot // fit[0]]
        corner = []
        for a in range(2):
            room = cell[a] - gap - symbols[i]['extent'][a]
            corner.append(origin[a] + index[a] * cell[a] + rng.randint(0, room))
        positions.append(corner)
    return {'positions': positions}


def _scatter(rng, data):
    """Symbols placed one by one at random corners clear of those already placed."""
    canvas = data['canvas']
    symbols = data['symbols']
    positions = []
    for i, symbol in enumerate(symbols):
        width, height = symbol['extent']
        if canvas - width < 1 or canvas - height < 1:
            return None
        for _ in range(200):
            corner = [rng.randint(1, canvas - width), rng.randint(1, canvas - height)]
            trial = positions + [corner]
            if all(_separated(data, trial, j, i) for j in range(i)):
                positions.append(corner)
                break
        else:
            return None
    return {'positions': positions}


def random_solutions(data, seed, count):
    if count <= 0:
        return []
    rng = random.Random(seed)
    solutions = []
    seen = set()
    for attempt in range(20 * count):
        if len(solutions) >= count:
            break
        candidate = _scatter(rng, data) if attempt % 2 else _grid(rng, data)
        if candidate is None:
            continue
        key = repr(candidate)
        if key in seen or check_solution(data, candidate):
            continue
        seen.add(key)
        solutions.append(candidate)
    return solutions
