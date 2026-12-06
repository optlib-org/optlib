import itertools
import math
import random
from collections import Counter, defaultdict


OBJECTIVE_SENSE = 'minimize'


def _ids(n):
    return range(1, n + 1)


def _sequence(value):
    return isinstance(value, (list, tuple))


def _integer(value):
    return isinstance(value, int) and not isinstance(value, bool)


def _id(value, size):
    return _integer(value) and 1 <= value <= size


def _le(left, right):
    return left <= right + 1e-6 + 1e-6 * max(abs(left), abs(right))


def _object_vector(data, field, size, kind, valid, condition, errors):
    values = data.get(field)
    if not _sequence(values):
        values = ()
    for index in _ids(max(size, len(values))):
        if index > size:
            errors.append(f'{kind} {index} is outside the declared population.')
        elif index > len(values) or not valid(values[index - 1]):
            errors.append(f'{kind} {index} {condition}.')
    return values


def _contract_table(data, field, fixed, errors):
    result = {}
    rows = data.get(field)
    if not _sequence(rows):
        rows = ()
    for index, row in enumerate(rows, 1):
        if not _sequence(row) or len(row) != 2 or not _integer(row[0]):
            errors.append(f'Contract record {index} in {field} lacks a hospital and its attribute.')
            continue
        k, value = row
        if k not in fixed:
            errors.append(f'Contract record for hospital {k} in {field} has no corresponding fixed-cost hospital.')
        elif k in result and result[k] != value:
            errors.append(f'Contract for hospital {k} has conflicting values in {field}.')
        else:
            result[k] = value
    return result


def check_objects(data):
    errors = []
    sizes = []
    for field in ('num_students', 'num_rotations', 'num_hospitals', 'num_weeks'):
        value = data.get(field)
        if not _integer(value) or value < 0:
            errors.append(f'{field} must specify a nonnegative integer to identify its objects.')
            value = 0
        sizes.append(value)
    students, rotations, hospitals, weeks = sizes
    _object_vector(data, 'eligibility_weeks', students, 'Student', lambda t: _id(t, weeks), 'lacks a known eligibility week in the horizon', errors)
    lengths = _object_vector(data, 'rotation_lengths', rotations, 'Clinical rotation', lambda d: _integer(d) and d > 0, 'lacks a positive integer duration in weeks', errors)

    def valid_offering(row):
        return _sequence(row) and all(_id(j, rotations) for j in row)

    offerings = _object_vector(data, 'hospital_rotations', hospitals, 'Hospital offering', valid_offering, 'must specify a subset of the declared rotations', errors)
    _object_vector(data, 'hospital_regions', hospitals, 'Hospital location', lambda r: (_integer(r) and r >= 1) or (isinstance(r, str) and bool(r.strip())), 'lacks a geographic region identifier', errors)

    capacities = data.get('start_capacities')
    if not _sequence(capacities):
        errors.append('Start slot capacities are missing or cannot be read.')
        capacities = ()
    seen = {}
    for index, row in enumerate(capacities, 1):
        if not _sequence(row) or len(row) != 4:
            errors.append(f'Start slot record {index} lacks its rotation, hospital, week, or capacity.')
            continue
        j, k, t, seats = row
        if not (_id(j, rotations) and _id(k, hospitals) and _id(t, weeks)):
            errors.append(f'Start slot {row[:3]} is outside the rotation, hospital, or week domain.')
            continue
        slot = (j, k, t)
        if not _integer(seats) or seats < 0:
            errors.append(f'Start slot {slot} must have a nonnegative integer seat capacity.')
            continue
        if slot in seen and seen[slot] != seats:
            errors.append(f'Start slot {slot} has conflicting capacities.')
        seen[slot] = seats
        if seats == 0:
            continue
        if k > len(offerings) or not _sequence(offerings[k - 1]) or j not in offerings[k - 1]:
            errors.append(f'Positive-capacity start slot {slot} lacks a corresponding hospital offering.')
        if j > len(lengths) or not _integer(lengths[j - 1]) or lengths[j - 1] <= 0 or t + lengths[j - 1] - 1 > weeks:
            errors.append(f'Positive-capacity start slot {slot} lacks a rotation that can finish within the horizon.')

    fixed_rows = data.get('fixed_cost_hospitals')
    if not _sequence(fixed_rows):
        errors.append('The fixed-cost hospital identifiers needed to identify contracts are missing.')
        fixed_rows = ()
    fixed = set()
    for k in fixed_rows:
        if _id(k, hospitals):
            fixed.add(k)
        else:
            errors.append(f'Contract hospital {k!r} is outside the hospital domain.')
    maxima = _contract_table(data, 'max_contract_years', fixed, errors)
    calendars = _contract_table(data, 'contract_year_by_week', fixed, errors)
    for k in sorted(fixed):
        years = maxima.get(k)
        bounded = _integer(years) and years >= 1
        if not bounded:
            errors.append(f'Contract for hospital {k} lacks a positive integer maximum duration.')
        calendar = calendars.get(k)
        if not _sequence(calendar) or len(calendar) != weeks:
            errors.append(f'Contract for hospital {k} must map each of the {weeks} horizon weeks to one year.')
        if _sequence(calendar):
            for t, u in enumerate(calendar[:weeks], 1):
                if not _integer(u) or u < 1 or not bounded or u > years:
                    errors.append(f'Contract for hospital {k} has no verifiable permitted contract year for week {t}.')
    return errors


def _selected(solution, field, bounds, errors):
    records = solution.get(field) if isinstance(solution, dict) else None
    selected = set()
    if not _sequence(records):
        errors.append(f'{field} must contain a list of selected records.')
        return selected
    for position, row in enumerate(records, 1):
        if not _sequence(row) or len(row) != len(bounds):
            errors.append(f'{field} record {position} must have {len(bounds)} identifiers.')
            continue
        key = []
        for value, bound in zip(row, bounds):
            if isinstance(value, float) and value.is_integer():
                value = int(value)
            if not _integer(value) or value < 1 or (bound is not None and value > bound):
                break
            key.append(value)
        if len(key) != len(bounds):
            errors.append(f'{field} record {position} has an identifier outside its domain.')
            continue
        key = tuple(key)
        if key in selected:
            errors.append(f'{field} repeats selected binary decision {key}.')
        selected.add(key)
    return selected


def _single_quota(data):
    return math.ceil(data['num_students'] * data['min_single_region_percent'] / 100)


def check_solution(data, solution):
    errors = []
    students = data['num_students']
    rotations = data['num_rotations']
    hospitals = data['num_hospitals']
    weeks = data['num_weeks']
    starts = _selected(solution, 'rotation_starts', (students, rotations, hospitals, weeks), errors)
    active = _selected(solution, 'active_contract_years', (hospitals, None), errors)
    fixed = set(data['fixed_cost_hospitals'])
    maxima = dict(data['max_contract_years'])
    calendars = dict(data['contract_year_by_week'])
    for k, u in sorted(active):
        if k not in fixed or u > maxima.get(k, 0):
            errors.append(f'Contract purchase {(k, u)} is outside the purchasable fixed-cost hospital-years.')
    capacity = {(j, k, t): c for j, k, t, c in data['start_capacities']}
    load = Counter()
    needed = set()
    schedules = defaultdict(list)
    for i, j, k, t in sorted(starts):
        schedules[i].append((t, j, k))
        load[j, k, t] += 1
        if j not in data['hospital_rotations'][k - 1]:
            errors.append(f'Student {i} starts rotation {j} at hospital {k}, which does not offer it.')
        if t < data['eligibility_weeks'][i - 1]:
            errors.append(f'Student {i} starts rotation {j} in week {t} before eligibility.')
        if t + data['rotation_lengths'][j - 1] - 1 > weeks:
            errors.append(f'Student {i} finishes rotation {j} after week {weeks}.')
        if k in fixed:
            needed.add((k, calendars[k][t - 1]))
    for slot, used in sorted(load.items()):
        seats = capacity.get(slot, 0)
        if not _le(used, seats):
            errors.append(f'Start slot {slot} has {used} selected starts and capacity {seats}.')
    for key in sorted(needed - active):
        errors.append(f'Starts at fixed-cost hospital {key[0]} require activation of year {key[1]}.')

    single = 0
    for i in _ids(students):
        schedule = sorted(schedules[i])
        counts = Counter(j for t, j, k in schedule)
        complete = True
        for j in _ids(rotations):
            if counts[j] != 1:
                errors.append(f'Student {i} has {counts[j]} starts of rotation {j} and requires exactly one.')
                complete = False
        last_end = None
        occupied_through = 0
        blocks = []
        at_fixed = defaultdict(set)
        for t, j, k in schedule:
            if t <= occupied_through:
                errors.append(f'Student {i} starts rotation {j} in occupied week {t}.')
            if last_end is not None and not _le(t - last_end - 1, data['max_idle_weeks']):
                errors.append(f'Student {i} exceeds the idle-week limit before rotation {j} in week {t}.')
            last_end = t + data['rotation_lengths'][j - 1] - 1
            occupied_through = max(occupied_through, last_end)
            region = data['hospital_regions'][k - 1]
            if not blocks or blocks[-1] != region:
                blocks.append(region)
            if k in fixed:
                at_fixed[k].add(j)
        if not _le(max(0, len(blocks) - 1), data['max_region_relocations']):
            errors.append(f'Student {i} exceeds the maximum number of region relocations.')
        if len(set(blocks)) < len(blocks):
            errors.append(f'Student {i} returns to a region after leaving it.')
        if complete and len(blocks) == 1:
            single += 1
        for k, taken in at_fixed.items():
            missing = sorted(set(data['hospital_rotations'][k - 1]) - taken)
            if missing:
                errors.append(f'Student {i} uses fixed-cost hospital {k} but omits its rotations {missing} there.')
    required = _single_quota(data)
    if not _le(required, single):
        errors.append(f'Only {single} students complete every rotation in one region. The cohort requires {required}.')
    return errors


def solution_objective(data, solution):
    fees = {(j, k): fee for j, k, fee in data['per_student_fees']}
    annual = dict(data['annual_contract_fees'])
    starts = set(map(tuple, solution['rotation_starts']))
    purchases = set(map(tuple, solution['active_contract_years']))
    return math.fsum(itertools.chain((fees[j, k] for i, j, k, t in starts), (annual[k] for k, u in purchases)))


def _intake_patterns(data, capacity, rng):
    # At one hospital, a common rotation order with zero idle time gives
    # disjoint start slots for different intake weeks, even if stays overlap.
    rotations = tuple(_ids(data['num_rotations']))
    lengths = data['rotation_lengths']
    latest = data['num_weeks'] - sum(lengths) + 1
    patterns = []
    for k, offered in enumerate(data['hospital_rotations'], 1):
        options = []
        if latest >= 1 and set(rotations).issubset(offered):
            if len(rotations) <= 5:
                orders = itertools.permutations(rotations)
            else:
                orders = (tuple(rng.sample(rotations, len(rotations))) for _ in range(64))
            for order in orders:
                offsets = []
                elapsed = 0
                for j in order:
                    offsets.append((j, elapsed))
                    elapsed += lengths[j - 1]
                intakes = []
                for t in _ids(latest):
                    seats = min((capacity.get((j, k, t + offset), 0) for j, offset in offsets), default=0)
                    if seats:
                        intakes.append((t, seats))
                if intakes:
                    options.append((k, offsets, intakes))
        if options:
            patterns.append(options)
    return patterns


def _pack_intakes(data, patterns, students, rng, attempt):
    available = []
    weeks = data['num_weeks']
    late_weight = rng.random() if attempt else 0.0
    for options in patterns:
        def score(option):
            capacity = sum(c * (1 + late_weight * t / weeks) for t, c in option[2])
            return capacity * (rng.uniform(0.65, 1.35) if attempt else 1.0), rng.random()
        k, offsets, intakes = max(options, key=score)
        available.extend([[t, c, k, offsets] for t, c in intakes])
    starts = []
    for i in students:
        earliest = data['eligibility_weeks'][i - 1]
        choices = [item for item in available if item[1] and item[0] >= earliest]
        if not choices:
            return None
        item = rng.choice(choices)
        t, seats, k, offsets = item
        item[1] -= 1
        starts.extend((i, j, k, t + offset) for j, offset in offsets)
    return starts


def _find_route(data, i, remaining, slots, offered, fixed, move_limit, rng):
    lengths = data['rotation_lengths']
    regions = data['hospital_regions']
    path = []
    budget = 600

    def extend(todo, earliest, region_blocks, reserved):
        nonlocal budget
        if not todo:
            return True
        if budget <= 0:
            return False
        budget -= 1
        latest = data['num_weeks'] + 1 - sum(lengths[j - 1] for j in todo)
        if path:
            latest = min(latest, earliest + data['max_idle_weeks'])
        choices = []
        for t in range(earliest, latest + 1):
            for slot in slots.get(t, ()):
                j, k, week = slot
                if j not in todo or remaining[slot] <= 0 or reserved.get(j, k) != k:
                    continue
                region = regions[k - 1]
                changing = bool(region_blocks and region != region_blocks[-1])
                if changing and (region in region_blocks or len(region_blocks) > move_limit):
                    continue
                if k in fixed and any(reserved.get(other, k) != k or (other not in todo and reserved.get(other) != k) for other in offered[k]):
                    continue
                choices.append(slot)
        rng.shuffle(choices)
        for j, k, t in choices:
            if budget <= 0:
                break
            region = regions[k - 1]
            blocks = region_blocks if region_blocks and region == region_blocks[-1] else region_blocks + (region,)
            obligations = reserved
            if k in fixed and j not in reserved:
                obligations = dict(reserved)
                obligations.update((other, k) for other in offered[k])
            path.append((i, j, k, t))
            if extend(todo - {j}, t + lengths[j - 1], blocks, obligations):
                return True
            path.pop()
        return False

    if extend(set(_ids(data['num_rotations'])), data['eligibility_weeks'][i - 1], (), {}):
        return path
    return None


def _pack_routes(data, capacity, slots, students, rng):
    remaining = dict(capacity)
    fixed = set(data['fixed_cost_hospitals'])
    offered = {k: set(row) for k, row in enumerate(data['hospital_rotations'], 1)}
    multi_left = len(students) - _single_quota(data)
    starts = []
    for i in students:
        limits = [0]
        if multi_left > 0 and data['max_region_relocations'] > 0:
            limits.append(data['max_region_relocations'])
            if rng.random() < 0.25:
                limits.reverse()
        for limit in limits:
            route = _find_route(data, i, remaining, slots, offered, fixed, limit, rng)
            if route is not None:
                break
        if route is None:
            return None
        if len({data['hospital_regions'][k - 1] for _, j, k, t in route}) > 1:
            multi_left -= 1
        starts.extend(route)
        for _, j, k, t in route:
            remaining[j, k, t] -= 1
    return starts


def random_solutions(data, seed, count):
    if count <= 0:
        return []
    rng = random.Random(seed)
    capacity = {(j, k, t): c for j, k, t, c in data['start_capacities'] if c > 0 and j in data['hospital_rotations'][k - 1] and 1 <= t <= data['num_weeks'] + 1 - data['rotation_lengths'][j - 1]}
    slots = defaultdict(list)
    for slot in sorted(capacity):
        slots[slot[2]].append(slot)
    patterns = _intake_patterns(data, capacity, rng)
    fixed = set(data['fixed_cost_hospitals'])
    calendars = dict(data['contract_year_by_week'])
    purchasable = {(k, u) for k, years in data['max_contract_years'] if k in fixed for u in _ids(years)}
    seen = set()
    solutions = []
    for attempt in range(max(16, 5 * count)):
        students = list(_ids(data['num_students']))
        rng.shuffle(students)
        students.sort(key=lambda i: data['eligibility_weeks'][i - 1], reverse=True)
        starts = None
        if patterns and attempt % 3 != 2:
            starts = _pack_intakes(data, patterns, students, rng, attempt)
        if starts is None:
            starts = _pack_routes(data, capacity, slots, students, rng)
        if starts is None:
            continue
        active = {(k, calendars[k][t - 1]) for i, j, k, t in starts if k in fixed}
        if attempt:
            active.update(pair for pair in sorted(purchasable - active) if rng.random() < 0.35)
        key = (tuple(sorted(starts)), tuple(sorted(active)))
        if key in seen:
            continue
        candidate = {'rotation_starts': [list(row) for row in key[0]], 'active_contract_years': [list(row) for row in key[1]]}
        if not check_solution(data, candidate):
            seen.add(key)
            solutions.append(candidate)
            if len(solutions) == count:
                break
    return solutions
