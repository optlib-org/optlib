import random


OBJECTIVE_SENSE = None


def _is_list(value):
    return isinstance(value, (list, tuple))


def _integer_vector(value, length):
    return (_is_list(value) and len(value) == length
            and all(type(item) is int for item in value))


def _board_errors(data):
    holes = data.get('holes')
    if not _is_list(holes):
        return ['The board needs an ordered list of playable holes.']
    errors = []
    if any(not _integer_vector(point, 2) for point in holes):
        errors.append('Each playable hole needs an integer column and row.')
    elif len({tuple(point) for point in holes}) != len(holes):
        errors.append('Multiple hole indices identify the same board position.')
    for field in ('start_occupancy', 'finish_occupancy'):
        values = data.get(field)
        if not _integer_vector(values, len(holes)) or any(v not in (0, 1) for v in values):
            errors.append(f'{field} must give one binary peg count per playable hole.')
    return errors


def _jump_error(holes, triple):
    if not _integer_vector(triple, 3):
        return 'the jump needs three integer hole indices in departure, jumped-over, landing order'
    if not _is_list(holes) or any(h < 0 or h >= len(holes) for h in triple):
        return 'the jump references a hole outside the board'
    points = [holes[h] for h in triple]
    if any(not _integer_vector(point, 2) for point in points):
        return 'the consecutive-hole condition cannot be checked because a referenced hole lacks integer coordinates'
    (x0, y0), (x1, y1), (x2, y2) = points
    dx, dy = x1 - x0, y1 - y0
    if abs(dx) + abs(dy) != 1 or (x2 - x1, y2 - y1) != (dx, dy):
        return 'the three holes must take two identical unit steps along one row or column'
    return None


def check_objects(data):
    jumps = data.get('jump_triples')
    if not _is_list(jumps):
        return ['The directed candidate jump field jump_triples is missing or is not a list.']
    holes = data.get('holes')
    errors = []
    for j, triple in enumerate(jumps):
        reason = _jump_error(holes, triple)
        if reason:
            errors.append(f'Directed candidate jump jump_triples[{j}] is invalid because {reason}.')
    return errors


def check_solution(data, solution):
    errors = _board_errors(data)
    sequence = solution.get('jump_sequence') if isinstance(solution, dict) else None
    jumps = data.get('jump_triples')
    if not _is_list(sequence):
        errors.append('jump_sequence must give one jump index per turn in chronological order.')
    if not _is_list(jumps):
        errors.append('The jump index table jump_triples is missing or is not a list.')
    if errors:
        return errors

    holes = data['holes']
    state = list(data['start_occupancy'])
    target = list(data['finish_occupancy'])
    turns = sum(state) - sum(target)
    if turns < 0:
        errors.append('The finish requires more pegs than the start, but each jump removes one peg.')
    elif len(sequence) != turns:
        errors.append(f'The peg counts require {turns} jumps. The sequence contains {len(sequence)}.')

    replay_valid = True
    for t, j in enumerate(sequence):
        if type(j) is not int or not 0 <= j < len(jumps):
            errors.append(f'Turn {t} must select exactly one valid integer index into jump_triples.')
            replay_valid = False
            continue
        reason = _jump_error(holes, jumps[j])
        if reason:
            errors.append(f'Turn {t} selects invalid jump {j} because {reason}.')
            replay_valid = False
            continue
        if not replay_valid:
            continue
        departure, middle, landing = jumps[j]
        failures = []
        if state[departure] != 1:
            failures.append(f'departure hole {departure} is empty')
        if state[middle] != 1:
            failures.append(f'jumped-over hole {middle} is empty')
        if state[landing] != 0:
            failures.append(f'landing hole {landing} is occupied')
        if failures:
            errors.append(f'Turn {t} cannot play jump {j} because ' + ' and '.join(failures) + '.')
            replay_valid = False
            continue
        state[departure], state[middle], state[landing] = 0, 0, 1

    if replay_valid and state != target:
        wrong = [h for h in range(len(holes)) if state[h] != target[h]]
        errors.append(f'The final occupancy differs from finish_occupancy at holes {wrong}.')
    return errors


def solution_objective(data, solution):
    return 0.0


def _occupancy_mask(values):
    return sum(1 << h for h, occupied in enumerate(values) if occupied)


def _indexed_moves(data):
    holes = data['holes']
    position = {tuple(point): h for h, point in enumerate(holes)}
    indices = {}
    for j, triple in enumerate(data['jump_triples']):
        if _integer_vector(triple, 3):
            indices.setdefault(tuple(triple), []).append(j)
    moves = []
    for a, (x, y) in enumerate(holes):
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            b = position.get((x + dx, y + dy))
            c = position.get((x + 2 * dx, y + 2 * dy))
            if b is None or c is None:
                continue
            pair = (1 << a) | (1 << b)
            landing = 1 << c
            for j in indices.get((a, b, c), ()):
                moves.append((j, pair | landing, pair, landing))
    return moves


def _branches(left, right, remaining, moves, rng):
    forward = []
    backward = []
    # Every target peg currently missing needs a landing in a remaining turn.
    for j, footprint, pair, landing in moves:
        if left & footprint == pair:
            after = left ^ footprint
            missing = (right & ~after).bit_count()
            if missing < remaining:
                forward.append((missing, j, after, right))
        if right & footprint == landing:
            before = right ^ footprint
            missing = (before & ~left).bit_count()
            if missing < remaining:
                backward.append((missing, j, left, before))
    # Every completion has both a first and a last jump. Either end suffices.
    use_forward = len(forward) < len(backward)
    if len(forward) == len(backward):
        use_forward = bool(rng.getrandbits(1))
    options = forward if use_forward else backward
    rng.shuffle(options)
    options.sort(key=lambda option: option[0])
    return use_forward, iter(options)


def random_solutions(data, seed, count):
    if count <= 0 or _board_errors(data) or not _is_list(data.get('jump_triples')):
        return []
    start = _occupancy_mask(data['start_occupancy'])
    goal = _occupancy_mask(data['finish_occupancy'])
    turns = start.bit_count() - goal.bit_count()
    if start == goal:
        return [{'jump_sequence': []}]
    if turns <= 0 or (goal & ~start).bit_count() > turns:
        return []

    moves = _indexed_moves(data)
    rng = random.Random(seed)
    results = []
    path = [None] * turns
    dead = set()
    stack = []
    expanded = 0
    expansion_limit = 100000 + 1000 * min(count, 100)

    def push(left, right, begin, end):
        forward, options = _branches(left, right, end - begin, moves, rng)
        stack.append((left, right, begin, end, forward, options, len(results)))

    push(start, goal, 0, turns)
    while stack and len(results) < count:
        left, right, begin, end, forward, options, previous_count = stack[-1]
        option = next(options, None)
        if option is None:
            if len(results) == previous_count:
                dead.add((left, right))
            stack.pop()
            continue
        _, j, next_left, next_right = option
        if (next_left, next_right) in dead:
            continue
        if forward:
            path[begin] = j
            next_begin, next_end = begin + 1, end
        else:
            path[end - 1] = j
            next_begin, next_end = begin, end - 1
        if next_begin == next_end:
            if next_left == next_right:
                candidate = {'jump_sequence': path.copy()}
                if not check_solution(data, candidate):
                    results.append(candidate)
            continue
        if expanded >= expansion_limit:
            break
        expanded += 1
        push(next_left, next_right, next_begin, next_end)
    return results
