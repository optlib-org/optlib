"""Solution checker for the capacitated multi-family lot-sizing problem of cmflsp50-24-8-8.

A lot [i, s, e, fraction] produces, in period s, the given fraction of every demand of item i in periods s through e.
Every positive demand is covered by lot fractions summing to one (row group R3). The fractions of an item's lots
starting in a period sum to at most one, and to zero unless the item is set up in that period (R2, R4); an item
setup needs a setup of its family in the same period (R1). In every period the produced quantity plus the setup
times of the item and family setups fits in the line's capacity (R5, R6). The objective is the item and family
setup costs plus the holding cost of the units made ahead of their demand period.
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


def _leq(a, b):
    return a <= b + TOLERANCE + TOLERANCE * max(abs(a), abs(b))


def _close(a, b):
    return abs(a - b) <= TOLERANCE + TOLERANCE * max(abs(a), abs(b))


def _pairs(solution, field, count, periods, label, issues):
    entries = solution.get(field) if isinstance(solution, dict) else None
    if not isinstance(entries, (list, tuple)):
        issues.append(f'{field} must be a list of [{label}, period] pairs.')
        return None
    active = set()
    for entry in entries:
        values = [_integer(v) for v in entry] if isinstance(entry, (list, tuple)) and len(entry) == 2 else None
        if values is None or None in values or not 1 <= values[0] <= count or not 1 <= values[1] <= periods:
            issues.append(f'{field} entry {entry!r} must be a [{label}, period] pair with {label} in 1..{count} '
                          f'and period in 1..{periods}.')
            continue
        if tuple(values) in active:
            issues.append(f'{field} lists {values} more than once.')
        active.add(tuple(values))
    return active


def _lots(data, solution, issues):
    entries = solution.get('lot_fractions') if isinstance(solution, dict) else None
    if not isinstance(entries, (list, tuple)):
        issues.append('lot_fractions must be a list of [item, start, end, fraction] entries.')
        return None
    n, periods = int(data['N']), int(data['T'])
    lots = {}
    for entry in entries:
        if not isinstance(entry, (list, tuple)) or len(entry) != 4:
            issues.append(f'lot_fractions entry {entry!r} must be [item, start, end, fraction].')
            continue
        i, s, e = (_integer(v) for v in entry[:3])
        fraction = _real(entry[3])
        if None in (i, s, e) or not 1 <= i <= n or not 1 <= s <= e <= periods:
            issues.append(f'lot_fractions entry {entry!r} needs an item in 1..{n} and periods 1 <= start <= end '
                          f'<= {periods}.')
            continue
        if fraction is None or not _leq(0.0, fraction) or not _leq(fraction, 1.0):
            issues.append(f'Lot {[i, s, e]} has fraction {entry[3]!r}; a lot fraction lies between 0 and 1.')
            continue
        if (i, s, e) in lots:
            issues.append(f'lot_fractions lists the lot {[i, s, e]} more than once.')
            continue
        lots[i, s, e] = fraction
    return lots


def check_solution(data, solution):
    n, families, periods = int(data['N']), int(data['F']), int(data['T'])
    demand = data['d']
    issues = []
    lots = _lots(data, solution, issues)
    items = _pairs(solution, 'item_setups', n, periods, 'item', issues)
    family_setups = _pairs(solution, 'family_setups', families, periods, 'family', issues)
    if lots is None or items is None or family_setups is None:
        return issues
    coverage = [[0.0] * periods for _ in range(n)]
    started = [[0.0] * periods for _ in range(n)]
    load = [0.0] * periods
    for (i, s, e), fraction in lots.items():
        started[i - 1][s - 1] += fraction
        load[s - 1] += fraction * math.fsum(demand[i - 1][s - 1:e])
        for r in range(s - 1, e):
            coverage[i - 1][r] += fraction
    for i in range(n):
        for r in range(periods):
            if demand[i][r] > 0 and not _close(coverage[i][r], 1.0):
                issues.append(f'Demand of item {i + 1} in period {r + 1} is covered by lot fractions summing to '
                              f'{coverage[i][r]:g}; it must be covered exactly once.')
        for s in range(periods):
            limit = 1.0 if (i + 1, s + 1) in items else 0.0
            if not _leq(started[i][s], limit):
                issues.append(f'Item {i + 1} starts lots with fractions summing to {started[i][s]:g} in period '
                              f'{s + 1}, ' + ('above 1.' if limit else 'where it has no setup.'))
    for i, s in sorted(items):
        f = data['family'][i - 1]
        if (f, s) not in family_setups:
            issues.append(f'Item {i} is set up in period {s} without a setup of its family {f}.')
        load[s - 1] += data['a'][i - 1]
    for f, s in family_setups:
        load[s - 1] += data['A'][f - 1]
    for s in range(periods):
        if not _leq(load[s], data['C']):
            issues.append(f'Period {s + 1} needs {load[s]:g} line-minutes, above the capacity {data["C"]:g}.')
    return issues


def solution_objective(data, solution):
    demand = data['d']
    total = []
    for entry in solution['lot_fractions']:
        i, s, e = (int(round(float(v))) for v in entry[:3])
        carried = math.fsum((r - s) * demand[i - 1][r - 1] for r in range(s, e + 1))
        total.append(data['h'][i - 1] * carried * float(entry[3]))
    total.extend(data['k'][int(round(float(i))) - 1] for i, _ in solution['item_setups'])
    total.extend(data['K'][int(round(float(f))) - 1] for f, _ in solution['family_setups'])
    return float(math.fsum(total))


def _plan(rng, data):
    """Each family produces on a random cycle and each item at its first demand and on its family's cycle, every
    setup covering the demands up to the item's next setup; overloaded periods then pass fractions of their lots to
    earlier setups of the same items that have spare capacity."""
    n, families, periods = int(data['N']), int(data['F']), int(data['T'])
    demand = data['d']
    capacity = float(data['C'])
    family = [f - 1 for f in data['family']]
    cycle = [rng.choice((1, 2, 2, 3, 3, 4)) for _ in range(families)]
    phase = [rng.randrange(c) for c in cycle]
    rows = []
    for i in range(n):
        first = next((r for r in range(periods) if demand[i][r] > 0), None)
        starts = [] if first is None else [first] + [
            s for s in range(first + 1, periods) if (s - phase[family[i]]) % cycle[family[i]] == 0]
        item_rows = {}
        for index, s in enumerate(starts):
            end = starts[index + 1] if index + 1 < len(starts) else periods
            item_rows[s] = [1.0 if s <= r < end else 0.0 for r in range(periods)]
        rows.append(item_rows)

    def quantity(i, s):
        return math.fsum(rows[i][s][r] * demand[i][r] for r in range(s, periods))

    def loads():
        load = [0.0] * periods
        setups = [set() for _ in range(periods)]
        for i in range(n):
            for s in rows[i]:
                load[s] += data['a'][i] + quantity(i, s)
                setups[s].add(family[i])
        for s in range(periods):
            load[s] += math.fsum(data['A'][f] for f in setups[s])
        return load

    load = loads()
    making = [[i for i in range(n) if s in rows[i]] for s in range(periods)]
    members = [[0] * periods for _ in range(families)]
    for i in range(n):
        for s in rows[i]:
            members[family[i]][s] += 1
    for _ in range(min(40 * n, 20000)):
        over = [s for s in range(periods) if load[s] > capacity]
        if not over:
            break
        s = rng.choice(over)
        moves = [(i, earlier) for i in making[s] for earlier in rows[i] if earlier < s and load[earlier] < capacity]
        if not moves:
            return None
        i, earlier = rng.choice(moves)
        row, target = rows[i][s], rows[i][earlier]
        amount = quantity(i, s)
        room = target[s - 1] - target[s]
        theta = 1.0 if amount <= 0 else min(1.0, room / row[s] if row[s] > 0 else 1.0,
                                            (capacity - load[earlier]) / amount)
        if theta < 1.0:
            theta = min(theta, (load[s] - capacity) / amount * rng.uniform(1.0, 1.5))
        if theta <= 0:
            continue
        for r in range(s, periods):
            target[r] += theta * row[r]
            row[r] -= theta * row[r]
        load[earlier] += theta * amount
        load[s] -= theta * amount
        if theta >= 1.0:
            del rows[i][s]
            making[s].remove(i)
            load[s] -= data['a'][i]
            members[family[i]][s] -= 1
            if not members[family[i]][s]:
                load[s] -= data['A'][family[i]]
    load = loads()
    if any(value > capacity for value in load):
        return None
    lots, item_setups, family_setups = [], [], set()
    for i in range(n):
        for s in sorted(rows[i]):
            row = rows[i][s] + [0.0]
            for e in range(s, periods):
                if row[e] - row[e + 1] > 1e-12:
                    lots.append([i + 1, s + 1, e + 1, row[e] - row[e + 1]])
            item_setups.append([i + 1, s + 1])
            family_setups.add((family[i] + 1, s + 1))
    return {'lot_fractions': lots, 'item_setups': item_setups,
            'family_setups': [list(pair) for pair in sorted(family_setups)]}


def random_solutions(data, seed, count):
    if count <= 0:
        return []
    rng = random.Random(seed)
    solutions = []
    seen = set()
    for _ in range(25 * count):
        if len(solutions) >= count:
            break
        candidate = _plan(rng, data)
        if candidate is None:
            continue
        key = repr(candidate)
        if key in seen or check_solution(data, candidate):
            continue
        seen.add(key)
        solutions.append(candidate)
    return solutions
