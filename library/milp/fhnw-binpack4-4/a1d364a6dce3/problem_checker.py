"""Solution checker for the three-dimensional packing problem of fhnw-binpack4-4.

Every box is packed upright in the container, its short horizontal side along the length axis or, rotated, its
long side (the rotation bits and containment rows, R4). The boxes lie within the container (R4) and no two
overlap: each pair is separated along at least one axis (separation rows R1 and disjunctions R2). Identical boxes
are interchangeable, so their order (R3) does not restrict the packing. The problem has no objective: it asks for
a feasible packing.
"""
import math
import random


OBJECTIVE_SENSE = None
TOLERANCE = 1e-6


def _real(value):
    if value is None or isinstance(value, (str, bytes)):
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def _leq(a, b):
    return a <= b + TOLERANCE + TOLERANCE * max(abs(a), abs(b))


def _extent(box, turned):
    short, long, height = box
    return [long, short, height] if turned else [short, long, height]


def check_solution(data, solution):
    n = int(data['n'])
    container = data['container']
    boxes = data['boxes']
    positions = solution.get('positions') if isinstance(solution, dict) else None
    rotated = solution.get('rotated') if isinstance(solution, dict) else None
    issues = []
    if not isinstance(positions, (list, tuple)) or len(positions) != n:
        issues.append(f'positions must list one [length, width, height] corner for each of the {n} boxes.')
    if not isinstance(rotated, (list, tuple)) or len(rotated) != n:
        issues.append(f'rotated must give one 0/1 rotation for each of the {n} boxes.')
    if issues:
        return issues
    corners, extents = [], []
    for i in range(n):
        corner = [_real(v) for v in positions[i]] if isinstance(positions[i], (list, tuple)) else []
        turn = _real(rotated[i])
        if len(corner) != 3 or None in corner:
            issues.append(f'positions[{i}] must be three finite coordinates.')
            corner = None
        if turn is None or min(abs(turn), abs(turn - 1)) > TOLERANCE:
            issues.append(f'rotated[{i}] must be 0 or 1; got {rotated[i]!r}.')
            turn = None
        if corner is None or turn is None:
            corners.append(None)
            extents.append(None)
            continue
        extent = _extent(boxes[i], round(turn))
        corners.append(corner)
        extents.append(extent)
        for a, axis in enumerate(('length', 'width', 'height')):
            if not _leq(0.0, corner[a]) or not _leq(corner[a] + extent[a], container[a]):
                issues.append(f'Box {i} spans {corner[a]:g} to {corner[a] + extent[a]:g} on the {axis} axis, '
                              f'outside the container [0, {container[a]:g}].')
    for i in range(n):
        if corners[i] is None:
            continue
        for j in range(i + 1, n):
            if corners[j] is None:
                continue
            if not any(_leq(corners[i][a] + extents[i][a], corners[j][a])
                       or _leq(corners[j][a] + extents[j][a], corners[i][a]) for a in range(3)):
                issues.append(f'Boxes {i} and {j} overlap.')
    return issues


def solution_objective(data, solution):
    return 0.0


def _stacks(rng, boxes, height):
    """Boxes of one footprint stacked into columns no taller than the container, in a random first-fit order."""
    groups = {}
    for i, box in enumerate(boxes):
        groups.setdefault((box[0], box[1]), []).append(i)
    columns = []
    for (short, long), members in groups.items():
        rng.shuffle(members)
        if rng.random() < 0.5:
            members.sort(key=lambda i: -boxes[i][2])
        own = []
        for i in members:
            fitting = [c for c in own if c[3] + boxes[i][2] <= height]
            if not fitting and boxes[i][2] > height:
                return None
            if fitting:
                column = fitting[0] if rng.random() < 0.7 else rng.choice(fitting)
                column[2].append(i)
                column[3] += boxes[i][2]
            else:
                own.append([short, long, [i], boxes[i][2]])
        columns.extend(own)
    return columns


def _place(rng, columns, length, width):
    """Bottom-left placement of the column footprints on the container floor, in random order and orientation."""
    order = columns[:]
    rng.shuffle(order)
    if rng.random() < 0.5:
        order.sort(key=lambda c: -c[0] * c[1])
    placed = []
    for column in order:
        xs = sorted({0} | {spot[0] + spot[2] for spot in placed})
        ys = sorted({0} | {spot[1] + spot[3] for spot in placed})
        turns = [0, 1]
        rng.shuffle(turns)
        spot = None
        for y in ys:
            for x in xs:
                for turn in turns:
                    dx, dy = (column[1], column[0]) if turn else (column[0], column[1])
                    if x + dx > length or y + dy > width:
                        continue
                    if all(x + dx <= p[0] or p[0] + p[2] <= x or y + dy <= p[1] or p[1] + p[3] <= y
                           for p in placed):
                        spot = (x, y, dx, dy, turn)
                        break
                if spot:
                    break
            if spot:
                break
        if spot is None:
            return None
        placed.append(spot + (column,))
    return placed


def _packing(rng, data):
    n = int(data['n'])
    length, width, height = data['container']
    boxes = data['boxes']
    columns = _stacks(rng, boxes, height)
    if columns is None:
        return None
    placed = _place(rng, columns, length, width)
    if placed is None:
        return None
    flip_x, flip_y = rng.random() < 0.5, rng.random() < 0.5
    positions = [None] * n
    rotated = [0] * n
    for x, y, dx, dy, turn, column in placed:
        if flip_x:
            x = length - x - dx
        if flip_y:
            y = width - y - dy
        members = column[2][:]
        rng.shuffle(members)
        z = 0
        for i in members:
            positions[i] = [x, y, z]
            rotated[i] = turn
            z += boxes[i][2]
    return {'positions': positions, 'rotated': rotated}


def random_solutions(data, seed, count):
    if count <= 0:
        return []
    rng = random.Random(seed)
    solutions = []
    seen = set()
    for _ in range(400 * count):
        if len(solutions) >= count:
            break
        candidate = _packing(rng, data)
        if candidate is None:
            continue
        key = repr(candidate)
        if key in seen or check_solution(data, candidate):
            continue
        seen.add(key)
        solutions.append(candidate)
    return solutions
