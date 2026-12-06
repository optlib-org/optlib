import math
import random


OBJECTIVE_SENSE = 'minimize'


def _sequence(value):
    return isinstance(value, (list, tuple))


def _integer(value):
    return isinstance(value, int) and not isinstance(value, bool)


def _close(value, target):
    if not isinstance(value, (int, float)):
        return False
    try:
        return math.isfinite(value) and abs(value - target) <= 1e-6 + 1e-6 * max(abs(value), abs(target))
    except OverflowError:
        return False


def _pattern_errors(data):
    errors = []
    if not _close(data.get('charging_power_kw'), 3.3):
        errors.append('charging_power_kw must specify 3.3 kW')
    duration = data.get('charging_duration_slots')
    if not _integer(duration) or duration != 16:
        errors.append('charging_duration_slots must specify 16 consecutive slots')
    if not _close(data.get('slot_minutes'), 15):
        errors.append('slot_minutes must specify 15 minutes')
    return errors


def _fits(data, start):
    slots = data.get('num_slots')
    duration = data.get('charging_duration_slots')
    return (_integer(start) and _integer(slots) and _integer(duration)
            and duration > 0 and 0 <= start <= slots - duration)


def check_objects(data):
    rows = data.get('admissible_start_slots')
    if not _sequence(rows):
        return ['admissible_start_slots must contain the profile list for each EV.']
    errors = []
    n = data.get('num_evs')
    if not _integer(n) or n < 0 or len(rows) != n:
        errors.append('The number of EV profile lists must equal num_evs.')
    pattern = _pattern_errors(data)
    for i, row in enumerate(rows):
        if not _sequence(row):
            errors.append(f'EV {i} has no readable list of charging profiles.')
            continue
        for k, start in enumerate(row):
            name = f'EV {i}, profile {k} (start {start!r})'
            if pattern:
                errors.append(f'{name} cannot represent the required fixed charging pattern because ' + ' and '.join(pattern) + '.')
            if not _fits(data, start):
                errors.append(f'{name} must have an integer start and fit its entire session within the time grid defined by num_slots and charging_duration_slots.')
    return errors


def _decode(data, solution):
    errors = []
    starts = []
    n = data.get('num_evs')
    if not _integer(n) or n < 0:
        return ['num_evs must give a nonnegative integer EV count.'], starts
    choices = data.get('admissible_start_slots')
    if not _sequence(choices) or len(choices) != n:
        return ['admissible_start_slots must contain one row per EV.'], starts
    decisions = solution.get('starts_charging') if isinstance(solution, dict) else None
    if not _sequence(decisions):
        return ['starts_charging must contain one binary decision row per EV.'], starts
    if len(decisions) != n:
        errors.append(f'starts_charging must contain {n} EV rows, received {len(decisions)}.')
    if n:
        errors.extend(_pattern_errors(data))
    for i in range(min(n, len(decisions))):
        row = decisions[i]
        options = choices[i]
        if not _sequence(options) or not _sequence(row) or len(row) != len(options):
            errors.append(f'EV {i} must provide one decision for every listed start.')
            continue
        selected = []
        binary = True
        for k, value in enumerate(row):
            if _close(value, 0):
                continue
            if not _close(value, 1):
                errors.append(f'EV {i}, decision {k} must be binary.')
                binary = False
                continue
            start = options[k]
            selected.append(start)
            if not _fits(data, start):
                errors.append(f'EV {i}, decision {k} selects start {start!r}, which must be an integer allowing the entire session to fit within the horizon.')
        if binary:
            if len(selected) != 1 or not _close(math.fsum(row), 1):
                errors.append(f'EV {i} must select exactly one start and its decision row must sum to one.')
            else:
                starts.append(selected[0])
        elif all(isinstance(value, (int, float)) and -2 <= value <= 2 for value in row):
            if not _close(math.fsum(row), 1):
                errors.append(f'EV {i} start decisions must sum to one.')
    return errors, starts


def check_solution(data, solution):
    errors, _ = _decode(data, solution)
    return errors


def solution_objective(data, solution):
    errors, starts = _decode(data, solution)
    if errors:
        raise ValueError(' '.join(errors))
    slots = data.get('num_slots')
    base = data.get('base_load_kw')
    if not _integer(slots) or slots < 0 or not _sequence(base) or len(base) != slots:
        raise ValueError('base_load_kw must contain one aggregate demand value per time slot.')
    changes = [0] * (slots + 1)
    for start in starts:
        changes[start] += 1
        changes[start + data['charging_duration_slots']] -= 1
    active = 0
    squares = []
    for t in range(slots):
        active += changes[t]
        demand = base[t] + active * data['charging_power_kw']
        squares.append(demand * demand)
    return math.fsum(squares)


def random_solutions(data, seed, count):
    if count <= 0:
        return []
    n = data.get('num_evs')
    rows = data.get('admissible_start_slots')
    if not _integer(n) or n < 0 or not _sequence(rows) or len(rows) != n:
        return []
    if n and _pattern_errors(data):
        return []
    options = []
    total = 1
    for row in rows:
        if not _sequence(row):
            return []
        columns = {}
        for k, start in enumerate(row):
            if _fits(data, start):
                columns.setdefault(start, k)
        if not columns:
            return []
        options.append(list(columns.values()))
        total *= len(columns)

    # Sample schedule indices without replacement, even when their product exceeds machine integer size.
    rng = random.Random(seed)
    remaining = total
    moved = {}
    result = []
    for _ in range(min(count, total)):
        position = rng.randrange(remaining)
        index = moved.get(position, position)
        remaining -= 1
        last = moved.pop(remaining, remaining)
        if position != remaining:
            moved[position] = last
        decisions = []
        for row, columns in zip(rows, options):
            index, digit = divmod(index, len(columns))
            values = [0] * len(row)
            values[columns[digit]] = 1
            decisions.append(values)
        result.append({'starts_charging': decisions})
    return result
