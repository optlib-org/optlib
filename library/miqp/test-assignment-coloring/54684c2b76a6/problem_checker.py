import math
import random
import numpy as np

OBJECTIVE_SENSE = 'minimize'
ABS_TOL = 1e-6
REL_TOL = 1e-6
NEARBY_DISTANCE_SQUARED = 4.24


def _close(a, b):
    return math.isfinite(a) and math.isfinite(b) and abs(a - b) <= ABS_TOL + REL_TOL * max(abs(a), abs(b))


def _size(value):
    if isinstance(value, (list, tuple)):
        return len(value)
    if isinstance(value, np.ndarray) and value.ndim > 0:
        return len(value)
    return -1


def _at(values, index):
    if 0 <= index < _size(values):
        return values[index]
    return None


def _number(value):
    if not isinstance(value, (int, float, np.integer, np.floating, np.bool_)):
        return None
    try:
        number = float(value)
    except (OverflowError, ValueError):
        return None
    return number if math.isfinite(number) else None


def _integer(value):
    if isinstance(value, (int, np.integer)) and not isinstance(value, (bool, np.bool_)):
        return int(value)
    return None


def check_solution(data, solution):
    desks = _integer(data.get('num_desks'))
    variants = _integer(data.get('num_variants'))
    students = _integer(data.get('num_students'))
    if desks is None or desks < 0 or variants is None or variants < 0:
        return ['Valid desk and variant counts are required to check the assignment.']
    if students is None or not 0 <= students <= desks:
        return ['The attendance count must be an integer between zero and the desk count.']

    rows = solution.get('desk_option') if isinstance(solution, dict) else None
    if _size(rows) != desks:
        return [f'desk_option must contain exactly {desks} desk rows.']

    errors = []
    empty_values = []
    for desk, row in enumerate(rows, 1):
        empty = _number(_at(row, 0))
        if empty is not None:
            empty_values.append(empty)
        if _size(row) != variants + 1:
            errors.append(f'Desk {desk} must have {variants + 1} option entries, including empty.')
            continue
        values = [_number(entry) for entry in row]
        for option, value in enumerate(values):
            if value is None or not (_close(value, 0.0) or _close(value, 1.0)):
                errors.append(f'Desk {desk}, option {option} must have a finite binary indicator.')
        if None not in values and not _close(sum(values), 1.0):
            errors.append(f'The option indicators for desk {desk} must sum to one.')

    if len(empty_values) == desks and not _close(sum(empty_values), desks - students):
        errors.append(f'Attendance requires {students} occupied desks, so the empty indicators must sum to {desks - students}.')
    return errors


def solution_objective(data, solution):
    rows = solution['desk_option']
    variants = data['num_variants']
    similarities = data['variant_similarities']
    choices = []
    for row in rows:
        selected = max(range(variants + 1), key=lambda option: row[option])
        choices.append(selected)
    penalties = []
    for edge, (first, second) in enumerate(data['desk_edges']):
        a = choices[first - 1]
        b = choices[second - 1]
        if a and b:
            penalties.append(float(data['proximity_weights'][edge]) * float(similarities[a - 1][b - 1]))
    return math.fsum(penalties)


def random_solutions(data, seed, count):
    desks = int(data['num_desks'])
    variants = int(data['num_variants'])
    students = int(data['num_students'])
    rng = random.Random(seed)
    target = min(count, math.comb(desks, students) * variants ** students)
    seen = set()
    solutions = []
    while len(solutions) < target:
        choices = [0] * desks
        for desk in rng.sample(range(desks), students):
            choices[desk] = rng.randint(1, variants)
        key = tuple(choices)
        if key in seen:
            continue
        seen.add(key)
        rows = []
        for selected in choices:
            row = [0] * (variants + 1)
            row[selected] = 1
            rows.append(row)
        solutions.append({'desk_option': rows})
    return solutions


def _position(positions, desk):
    point = _at(positions, desk - 1)
    if _size(point) != 2:
        return None
    x, y = (_number(value) for value in point)
    if x is None or y is None:
        return None
    return x, y


def _edge_errors(data):
    edges = data.get('desk_edges')
    weights = data.get('proximity_weights')
    positions = data.get('desk_positions')
    desks = _integer(data.get('num_desks'))
    if _size(edges) < 0:
        return ['desk_edges must supply the list of nearby desk pairs.']

    reasons = [[] for edge in edges]
    seen = set()
    measured = []
    weight_ranges = {}
    for index, edge in enumerate(edges):
        weight = _number(_at(weights, index))
        if weight is None or weight <= 0:
            reasons[index].append('the proximity weight must be present, finite and strictly positive')
        if _size(edge) != 2:
            reasons[index].append('the edge must have two desk identifiers')
            continue
        first, second = (_integer(endpoint) for endpoint in edge)
        if desks is None or first is None or second is None or not (1 <= first <= desks and 1 <= second <= desks):
            reasons[index].append('both endpoints must identify desks in the classroom')
            continue
        if first == second:
            reasons[index].append('the two desks must be distinct')
            continue
        if first > second:
            reasons[index].append('desk identifiers must be stored in increasing order')
        pair = (min(first, second), max(first, second))
        if pair in seen:
            reasons[index].append('this undirected desk pair already has an edge')
        seen.add(pair)
        p = _position(positions, first)
        q = _position(positions, second)
        if p is None or q is None:
            reasons[index].append(f'finite two-dimensional positions for desks {first} and {second} are required to check proximity')
            continue
        distance = math.dist(p, q)
        limit = math.sqrt(NEARBY_DISTANCE_SQUARED)
        if distance > limit and not _close(distance, limit):
            reasons[index].append(f'desks {first} and {second} exceed the nearby distance limit')
        if weight is not None and weight > 0 and math.isfinite(distance):
            measured.append((index, distance, weight))
            low, high = weight_ranges.get(distance, (weight, weight))
            weight_ranges[distance] = (min(low, weight), max(high, weight))

    for index, distance, weight in measured:
        for other_distance, (low, high) in weight_ranges.items():
            if _close(distance, other_distance):
                continue
            if (other_distance < distance and low <= weight) or (other_distance > distance and high >= weight):
                reasons[index].append('a closer desk pair must have a strictly greater proximity weight than a farther pair')
                break

    errors = [f'Nearby desk pair at desk_edges[{index}] ' + ' and '.join(items) + '.'
              for index, items in enumerate(reasons) if items]
    for index in range(len(edges), _size(weights)):
        errors.append(f'Proximity weight at index {index} has no corresponding desk pair.')
    return errors


def _similarity_errors(data):
    variants = _integer(data.get('num_variants'))
    if variants is None or variants < 0:
        return ['A valid variant count is required to check the exam variant pairs.']
    matrix = data.get('variant_similarities')
    errors = []
    for a in range(variants):
        for b in range(a, variants):
            forward = _number(_at(_at(matrix, a), b))
            reverse = _number(_at(_at(matrix, b), a))
            reasons = []
            if forward is None or reverse is None or min(forward, reverse) <= 0:
                reasons.append('every required similarity entry must be present, finite and strictly positive')
            if forward is not None and reverse is not None and not _close(forward, reverse):
                reasons.append('the two matrix orientations must have equal similarity')
            if reasons:
                errors.append(f'Exam variant pair ({a + 1}, {b + 1}) ' + ' and '.join(reasons) + '.')
    for a in range(_size(matrix)):
        row = matrix[a]
        for b in range(_size(row)):
            if a >= variants or b >= variants:
                errors.append(f'Exam variant pair ({a + 1}, {b + 1}) refers to a variant outside the classroom variant set.')
        if a >= variants and _size(row) <= 0:
            errors.append(f'Similarity row {a + 1} has no corresponding exam variant.')
    return errors


def check_objects(data):
    return _edge_errors(data) + _similarity_errors(data)
