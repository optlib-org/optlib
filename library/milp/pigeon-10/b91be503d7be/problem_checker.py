import math
import random
from itertools import combinations

OBJECTIVE_SENSE = 'maximize'
_PERMUTATIONS = ((0, 1, 2), (0, 2, 1), (1, 0, 2), (1, 2, 0), (2, 0, 1), (2, 1, 0))
_AXES = ('X', 'Y', 'Z')


def _sequence(value):
    return isinstance(value, (list, tuple))


def _finite_number(value):
    return type(value) is int or (type(value) is float and math.isfinite(value))


def _triple(value):
    return _sequence(value) and len(value) == 3 and all(_finite_number(x) for x in value)


def _ends_before(start, length, limit):
    # Compare start + length <= limit exactly for the supplied numeric values.
    a, b = start.as_integer_ratio()
    c, d = length.as_integer_ratio()
    e, f = limit.as_integer_ratio()
    return (a * d + c * b) * f <= e * b * d


def check_objects(data):
    errors = []
    container = data.get('container_dimensions')
    if not _triple(container) or any(x <= 0 for x in container):
        errors.append('The container must have three finite positive side lengths.')
    rows = data.get('box_dimensions')
    if not _sequence(rows):
        rows = ()
    count = data.get('box_count')
    if type(count) is not int or count < 0:
        errors.append('The available boxes cannot be identified from box_count.')
        count = len(rows)
    for i in range(max(count, len(rows))):
        row = rows[i] if i < len(rows) else None
        if not _triple(row) or any(x != 1 for x in row):
            errors.append(f'Box {i + 1} must have three unit side lengths.')
    return errors


def check_solution(data, solution):
    count = data['box_count']
    if not isinstance(solution, dict):
        return ['The solution must supply packed, orientation and lower_corner arrays.']
    errors = []
    for field in ('packed', 'orientation', 'lower_corner'):
        values = solution.get(field)
        if not _sequence(values) or len(values) != count:
            errors.append(f'{field} must have one entry for each of the {count} boxes.')
    if errors:
        return errors

    container = data['container_dimensions']
    placements = []
    for i, packed in enumerate(solution['packed']):
        label = i + 1
        rotation = solution['orientation'][i]
        corner = solution['lower_corner'][i]
        if type(packed) not in (bool, int, float) or packed not in (0, 1):
            errors.append(f'Box {label} must have a binary packed entry.')
            continue
        if packed == 0:
            if rotation is not None:
                errors.append(f'Unloaded box {label} must have a null orientation.')
            if corner is not None:
                errors.append(f'Unloaded box {label} must have a null lower corner.')
            continue

        sides = None
        if not _finite_number(rotation) or rotation not in (1, 2, 3, 4, 5, 6):
            errors.append(f'Packed box {label} needs one orientation numbered 1 through 6.')
        else:
            column = int(rotation) - 1
            if data['allowed_rotations'][i][column] != 1:
                errors.append(f'Orientation {int(rotation)} is forbidden for box {label}.')
            sides = tuple(data['box_dimensions'][i][a] for a in _PERMUTATIONS[column])

        if not _triple(corner):
            errors.append(f'Packed box {label} needs three finite lower-corner coordinates.')
            continue
        for axis, name in enumerate(_AXES):
            if corner[axis] < 0:
                errors.append(f'Box {label} starts below zero on {name}.')
            if sides is not None and not _ends_before(corner[axis], sides[axis], container[axis]):
                errors.append(f'Box {label} extends beyond the container on {name}.')
        if sides is not None:
            placements.append((label, corner, sides))

    for (i, first, size_i), (j, second, size_j) in combinations(placements, 2):
        if not any(_ends_before(first[a], size_i[a], second[a]) or
                   _ends_before(second[a], size_j[a], first[a]) for a in range(3)):
            errors.append(f'The interiors of boxes {i} and {j} overlap.')
    return errors


def solution_objective(data, solution):
    return float(sum(data['box_values'][i] for i in range(data['box_count'])
                     if solution['packed'][i] == 1))


def random_solutions(data, seed, count):
    if count <= 0:
        return []
    rng = random.Random(seed)
    n = data['box_count']
    container = data['container_dimensions']
    stack_axis = max(range(3), key=lambda a: container[a])
    choices = []
    for i in range(n):
        options = []
        for column, perm in enumerate(_PERMUTATIONS):
            if data['allowed_rotations'][i][column] == 1:
                sides = tuple(data['box_dimensions'][i][a] for a in perm)
                if all(sides[a] <= container[a] for a in range(3)):
                    options.append((column + 1, sides))
        choices.append(options)

    results = []
    seen = set()
    for attempt in range(10 * count + 10):
        packed = [0] * n
        orientations = [None] * n
        corners = [None] * n
        order = list(range(n))
        rng.shuffle(order)
        target = n if attempt == 0 else (0 if attempt == 1 else rng.randint(1, max(1, n)))
        end = 0
        loaded = 0
        for i in order:
            if loaded >= target:
                break
            fitting = [(r, size) for r, size in choices[i]
                       if _ends_before(end, size[stack_axis], container[stack_axis])]
            if not fitting:
                continue
            rotation, sides = rng.choice(fitting)
            corner = [0, 0, 0]
            for a in range(3):
                if a == stack_axis:
                    corner[a] = end
                else:
                    offset = rng.random() * (container[a] - sides[a])
                    if _ends_before(offset, sides[a], container[a]):
                        corner[a] = offset
            packed[i] = 1
            orientations[i] = rotation
            corners[i] = corner
            loaded += 1
            next_end = end + sides[stack_axis]
            if not _ends_before(end, sides[stack_axis], next_end):
                next_end = math.nextafter(next_end, math.inf)
            end = next_end

        key = tuple((orientations[i], tuple(corners[i])) if packed[i] else None for i in range(n))
        if key not in seen:
            candidate = {'packed': packed, 'orientation': orientations, 'lower_corner': corners}
            if not check_solution(data, candidate):
                seen.add(key)
                results.append(candidate)
        if len(results) == count or not any(choices):
            break
    return results
