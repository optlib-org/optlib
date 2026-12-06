import math
import random
from itertools import combinations

OBJECTIVE_SENSE = 'maximize'


def _array(value):
    return isinstance(value, (list, tuple))


def _integer(value):
    return isinstance(value, int) or (isinstance(value, float) and value.is_integer())


def _positive_count(value):
    return type(value) is int and value > 0


def check_objects(data):
    errors = []
    n = data.get('crew_count')
    crew = data.get('c')
    members = {i for i in crew if type(i) is int and _positive_count(n) and 1 <= i <= n} if _array(crew) else set()
    for field, width in (('w2', 2), ('w3', 3)):
        objects = data.get(field)
        if not _array(objects):
            errors.append(f'{field} must contain an array of candidate watches.')
            continue
        for index, group in enumerate(objects):
            valid = (_array(group) and len(group) == width
                     and all(type(i) is int and i in members for i in group)
                     and all(a < b for a, b in zip(group, group[1:])))
            if not valid:
                errors.append(f'{field}[{index}] = {group!r} must contain {width} distinct crew members from c in increasing identifier order.')
    return errors


def _bits(solution, field, rows, slots, errors):
    matrix = solution.get(field)
    if not _array(matrix) or len(matrix) != rows:
        errors.append(f'{field} must have {rows} rows.')
        return None
    valid = True
    for i, row in enumerate(matrix):
        if not _array(row) or len(row) != slots:
            errors.append(f'{field}[{i}] must contain {slots} slot entries.')
            valid = False
            continue
        for s, value in enumerate(row):
            if not isinstance(value, (int, float)) or value not in (0, 1):
                errors.append(f'{field}[{i}][{s}] must be binary.')
                valid = False
    return matrix if valid else None


def check_solution(data, solution):
    errors = []
    n, h = data.get('crew_count'), data.get('shift_count')
    if not _positive_count(n) or not _positive_count(h):
        return ['Positive integer crew_count and shift_count are required to identify the crew and slots.']
    if not isinstance(solution, dict):
        return ['The solution must be an object containing the watch arrays and shifts_per_member.']
    crew = range(1, n + 1)
    pairs = list(combinations(crew, 2))
    triples = list(combinations(crew, 3))
    x = _bits(solution, 'crew_on_watch', n, h, errors)
    y2 = _bits(solution, 'two_person_watch_selected', len(pairs), h, errors)
    y3 = _bits(solution, 'three_person_watch_selected', len(triples), h, errors)
    z = _bits(solution, 'pair_contact_witness', len(pairs), h, errors)
    k = solution.get('shifts_per_member')
    if not _integer(k):
        errors.append('shifts_per_member must be an integer.')
    if z is not None:
        for pair, row in zip(pairs, z):
            if row[-1] != 1:
                errors.append(f'Pair {pair} must have a final-slot witness of one.')
    if n < 5 or h < 3:
        errors.append('The fixed assignments require members 1 through 5 and slots 1 and 2.')
    if x is None:
        return errors

    watches = [tuple(i for i in crew if x[i - 1][s]) for s in range(h)]
    for s, group in enumerate(watches):
        if len(group) not in (2, 3):
            errors.append(f'Slot {s} has {len(group)} members and requires two or three.')
    for field, groups, matrix in (('two_person_watch_selected', pairs, y2), ('three_person_watch_selected', triples, y3)):
        if matrix is not None:
            for group, row in zip(groups, matrix):
                for s, bit in enumerate(row):
                    if bit != (group == watches[s]):
                        errors.append(f'{field} for {group} in slot {s} disagrees with the assigned crew.')

    for s, required in ((1, (1, 2, 3)), (2, (4, 5))):
        if s < h:
            for member in required:
                if member <= n and member not in watches[s]:
                    errors.append(f'Member {member} must serve in slot {s}.')
    for i, row in enumerate(x, 1):
        worked = sum(row)
        if _integer(k) and worked != k:
            errors.append(f'Member {i} works {worked} watches and shifts_per_member is {k}.')
        for s in range(h):
            if row[s] + row[(s + 1) % h] > 1:
                errors.append(f'Member {i} works consecutive watches starting at slot {s}.')
            if sum(row[(s + d) % h] for d in range(6)) > 2:
                errors.append(f'Member {i} works more than twice in the six-slot window starting at {s}.')
    for index, (i, j) in enumerate(pairs):
        met = False
        for s in range(h):
            if x[i - 1][s] and x[j - 1][s]:
                met = True
            if z is not None and z[index][s] and not met:
                errors.append(f'Pair {(i, j)} claims contact by slot {s} before serving together.')
        if not met:
            errors.append(f'Members {i} and {j} never serve together.')
    return errors


def solution_objective(data, solution):
    return float(solution['shifts_per_member'])


def _base_roster(n, h):
    # Each word is a complete watch. These small cyclic schedules can also repeat.
    small = {
        (7, 20): '16 45 12 57 23 67 134 56 24 15 37 26 147 36 25 14 35 27 46 37',
        (7, 23): '17 36 124 57 26 34 15 37 126 45 27 36 15 47 12 456 23 67 13 47 25 46 35',
        (8, 28): '18 236 147 56 24 38 15 67 148 257 34 28 16 37 45 267 358 12 68 47 15 23 458 136 78 46 25 37'
    }
    for (size, period), text in small.items():
        if n == size and h % period == 0:
            return [tuple(int(d) for d in word) for word in text.split()] * (h // period)
    if n == 8 and h % 32 == 0:
        block = ((0, 1), (2, 3, 5), (0, 4), (6, 7))
        cycle = [tuple(1 + (i + r) % n for i in group) for r in range(n) for group in block]
        return cycle * (h // 32)
    if n >= 9:
        half = (n - 1) // 2
        modulus = 2 * half + 1
        rounds, remainder = divmod(h, half)
        if remainder == 0 and rounds >= modulus:
            roster = []
            for turn in range(rounds):
                center = min(turn, modulus - 1)
                for offset in range(1, half + 1):
                    group = [1 + (center - offset) % modulus, 1 + (center + offset) % modulus]
                    if offset == 1:
                        group.append(1 + center)
                    if offset == 2 and n > modulus:
                        group.append(n)
                    roster.append(tuple(group))
            return roster
    return None


def _penalty(roster, n):
    h = len(roster)
    contacts = set()
    times = [[] for _ in range(n + 1)]
    for s, group in enumerate(roster):
        contacts.update(combinations(sorted(group), 2))
        for i in group:
            times[i].append(s)
    score = n * (n - 1) // 2 - len(contacts)
    for row in times[1:]:
        if row:
            cycle = row + [s + h for s in row] + [row[0] + 2 * h]
            for p, s in enumerate(row):
                score += int(cycle[p + 1] - s < 2) + int(cycle[p + 2] - s < 6)
    return score


def _search_roster(n, h, rng):
    # A fixed starting triple requires at least one more assignment than 2*h.
    lower = max((2 * h + n) // n, n // 2)
    upper = min(3 * h // n, h // 3)
    loads = [k for k in range(lower, upper + 1)
             if h + 2 * (n * k - 2 * h) >= n * (n - 1) // 2]
    if not loads:
        return None
    rng.shuffle(loads)
    for restart in range(max(6, len(loads))):
        k = loads[restart % len(loads)]
        triples = n * k - 2 * h
        sizes = [3] * triples + [2] * (h - triples)
        rng.shuffle(sizes)
        order = list(range(1, n + 1))
        rng.shuffle(order)
        members = order * k
        start = 0
        roster = []
        for size in sizes:
            roster.append(set(members[start:start + size]))
            start += size
        score = _penalty(roster, n)
        steps = max(1500, 12 * h)
        for step in range(steps):
            if score == 0:
                return roster
            a, b = rng.sample(range(h), 2)
            left, right = roster[a], roster[b]
            outgoing = sorted(left - right)
            incoming = sorted(right - left)
            if not outgoing:
                continue
            i = rng.choice(outgoing)
            if len(left) == 3 and len(right) == 2 and rng.random() < 0.5:
                roster[a], roster[b] = left - {i}, right | {i}
            elif incoming:
                j = rng.choice(incoming)
                roster[a], roster[b] = (left - {i}) | {j}, (right - {j}) | {i}
            else:
                continue
            candidate = _penalty(roster, n)
            temperature = 0.05 + 0.95 * (1 - step / steps) ** 2
            if candidate <= score or rng.random() < math.exp((score - candidate) / temperature):
                score = candidate
            else:
                roster[a], roster[b] = left, right
        if score == 0:
            return roster
    return None


def _align(roster, n, rng):
    h = len(roster)
    anchor = rng.choice([s for s, group in enumerate(roster) if len(group) == 3])
    direction = rng.choice((-1, 1))
    first = sorted(roster[anchor])
    second = sorted(roster[(anchor + direction) % h])
    rng.shuffle(first)
    rng.shuffle(second)
    assigned = first + second[:2]
    remaining = [i for i in range(1, n + 1) if i not in assigned]
    rng.shuffle(remaining)
    label = {i: j for j, i in enumerate(assigned + remaining, 1)}
    return tuple(tuple(sorted(label[i] for i in roster[(anchor + direction * (s - 1)) % h])) for s in range(h))


def _encode(watches, n, rng):
    h = len(watches)
    crew = range(1, n + 1)
    pairs = list(combinations(crew, 2))
    triples = list(combinations(crew, 3))
    pair_index = {pair: p for p, pair in enumerate(pairs)}
    triple_index = {group: p for p, group in enumerate(triples)}
    x = [[0] * h for _ in crew]
    y2 = [[0] * h for _ in pairs]
    y3 = [[0] * h for _ in triples]
    first_contact = [h] * len(pairs)
    for s, group in enumerate(watches):
        for i in group:
            x[i - 1][s] = 1
        if len(group) == 2:
            y2[pair_index[group]][s] = 1
        else:
            y3[triple_index[group]][s] = 1
        for pair in combinations(group, 2):
            p = pair_index[pair]
            first_contact[p] = min(first_contact[p], s)
    z = [[0] * h for _ in pairs]
    for row, first in zip(z, first_contact):
        for s in range(first, h - 1):
            row[s] = rng.getrandbits(1)
        row[-1] = 1
    return {'crew_on_watch': x, 'two_person_watch_selected': y2,
            'three_person_watch_selected': y3, 'pair_contact_witness': z,
            'shifts_per_member': sum(x[0])}


def random_solutions(data, seed, count):
    n, h = data.get('crew_count'), data.get('shift_count')
    if count <= 0 or not _positive_count(n) or not _positive_count(h) or n < 7 or h < 3:
        return []
    rng = random.Random(seed)
    base = _base_roster(n, h)
    if base is None or _penalty(base, n) != 0:
        base = _search_roster(n, h, rng)
    if base is None:
        return []
    result = []
    seen = set()
    for attempt in range(12 * count + 12):
        watches = _align(base, n, rng)
        if watches in seen:
            continue
        proposal = _encode(watches, n, rng)
        if not check_solution(data, proposal):
            seen.add(watches)
            result.append(proposal)
            if len(result) == count:
                break
    return result
