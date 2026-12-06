import math
import random
import numpy as np

OBJECTIVE_SENSE = 'minimize'
ABS_TOL = 1e-6
REL_TOL = 1e-6


def _array(value):
    return isinstance(value, (list, tuple)) or (isinstance(value, np.ndarray) and value.ndim > 0)


def _number(value):
    if not isinstance(value, (int, float, np.integer, np.floating, np.bool_)):
        return False
    try:
        return math.isfinite(value)
    except OverflowError:
        return False


def _integer(value):
    return _number(value) and not isinstance(value, (bool, np.bool_)) and value == int(value)


def _close(value, target):
    return abs(value - target) <= ABS_TOL + REL_TOL * abs(target)


def _exceeds(value, limit):
    return value > limit + ABS_TOL + REL_TOL * abs(limit)


def check_objects(data):
    errors = []
    records = data.get('infants')
    expected = data.get('num_infants')
    zones = data.get('num_zones')
    if not _array(records):
        errors.append('The infants field must be an array of infant records.')
        records = []
    if not _integer(expected) or expected < 0:
        errors.append('The number of infants must be a nonnegative integer.')
        expected = len(records)
    if len(records) != expected:
        errors.append(f'The instance declares {expected} infants and contains {len(records)} infant records.')
    for i in range(max(int(expected), len(records))):
        record = records[i] if i < len(records) and isinstance(records[i], dict) else {}
        zone = record.get('zone_id')
        if not (_integer(zones) and _integer(zone) and 1 <= zone <= zones):
            errors.append(f'Infant {i + 1} must have one fixed zone in the declared zone range.')
        acuity = record.get('acuity')
        if not _integer(acuity) or acuity < 0:
            errors.append(f'Infant {i + 1} must have a nonnegative integer shift acuity.')
    return errors


def _matrix(solution, field, height, width, errors):
    matrix = solution.get(field) if isinstance(solution, dict) else None
    if not _array(matrix) or len(matrix) != height:
        errors.append(f'{field} must have {height} rows.')
        return None
    values = []
    for i, row in enumerate(matrix, start=1):
        if not _array(row) or len(row) != width:
            errors.append(f'{field} row {i} must have {width} entries.')
            values.append(None)
            continue
        if any(not _number(v) for v in row):
            errors.append(f'{field} row {i} contains an entry that is not a finite number.')
            values.append(None)
            continue
        numbers = [float(v) for v in row]
        for j, v in enumerate(numbers, start=1):
            if not (_close(v, 0) or _close(v, 1)):
                errors.append(f'{field} entry [{i}, {j}] must be binary.')
        values.append(numbers)
    return values


def check_solution(data, solution):
    errors = check_objects(data)
    if errors:
        return errors
    infants = data['infants']
    nurses = data['num_nurses']
    zones = data['num_zones']
    x = _matrix(solution, 'infant_nurse_assignment', len(infants), nurses, errors)
    z = _matrix(solution, 'nurse_zone_assignment', nurses, zones, errors)
    if z is not None:
        for j, row in enumerate(z):
            if row is not None and not _close(sum(row), 1):
                errors.append(f'Nurse {j + 1} must be assigned to exactly one zone.')
    if x is None:
        return errors
    counts = [0.0] * nurses
    loads = [0.0] * nurses
    for i, row in enumerate(x):
        if row is None:
            continue
        if not _close(sum(row), 1):
            errors.append(f'Infant {i + 1} must be assigned to exactly one nurse.')
        k = int(infants[i]['zone_id']) - 1
        for j, value in enumerate(row):
            counts[j] += value
            loads[j] += infants[i]['acuity'] * value
            if z is not None and z[j] is not None and _exceeds(value, z[j][k]):
                errors.append(f'Infant {i + 1} can be assigned to nurse {j + 1} only if that nurse works in zone {k + 1}.')
    for j in range(nurses):
        if _exceeds(counts[j], data['children_max']):
            errors.append(f'Nurse {j + 1} exceeds the maximum infant count.')
        if _exceeds(loads[j], data['acuity_max']):
            errors.append(f'Nurse {j + 1} exceeds the maximum acuity workload.')
    return errors


def solution_objective(data, solution):
    x = solution['infant_nurse_assignment']
    loads = [0.0] * data['num_nurses']
    for i, infant in enumerate(data['infants']):
        for j in range(len(loads)):
            loads[j] += infant['acuity'] * float(x[i][j])
    return math.fsum(load * load for load in loads)


def _pack(by_zone, acuity, child_limit, load_limit, rng, decreasing):
    groups = []
    for members in by_zone:
        order = list(members)
        rng.shuffle(order)
        if decreasing:
            order.sort(key=lambda i: -acuity[i])
        local = []
        loads = []
        for i in order:
            for j, group in enumerate(local):
                if len(group) < child_limit and loads[j] + acuity[i] <= load_limit:
                    group.append(i)
                    loads[j] += acuity[i]
                    break
            else:
                local.append([i])
                loads.append(acuity[i])
        groups.extend(local)
    return groups


def _vary(groups, zone, acuity, child_limit, load_limit, rng):
    if len(groups) < 2:
        return
    for _ in range(2 * len(zone)):
        a = rng.randrange(len(groups))
        left = groups[a]
        if not left:
            continue
        targets = [b for b, right in enumerate(groups) if b != a and (not right or zone[right[0]] == zone[left[0]])]
        if not targets:
            continue
        right = groups[rng.choice(targets)]
        p = rng.randrange(len(left))
        i = left[p]
        right_load = sum(acuity[h] for h in right)
        can_move = len(right) < child_limit and right_load + acuity[i] <= load_limit
        if can_move and (not right or rng.randrange(2) == 0):
            right.append(left.pop(p))
        elif right:
            q = rng.randrange(len(right))
            h = right[q]
            delta = acuity[i] - acuity[h]
            left_load = sum(acuity[t] for t in left)
            if right_load + delta <= load_limit and left_load - delta <= load_limit:
                left[p], right[q] = h, i


def random_solutions(data, seed, count):
    if count <= 0 or check_objects(data):
        return []
    rng = random.Random(seed)
    nurses = data['num_nurses']
    zones = data['num_zones']
    child_limit = data['children_max']
    load_limit = data['acuity_max']
    infants = data['infants']
    zone = [int(r['zone_id']) - 1 for r in infants]
    acuity = [int(r['acuity']) for r in infants]
    if nurses < 0 or zones < 0 or (nurses and zones == 0):
        return []
    if infants and (nurses == 0 or child_limit < 1 or max(acuity) > load_limit):
        return []
    by_zone = [[] for _ in range(zones)]
    for i, k in enumerate(zone):
        by_zone[k].append(i)
    base = _pack(by_zone, acuity, child_limit, load_limit, rng, True)
    if len(base) > nurses:
        for _ in range(64):
            base = _pack(by_zone, acuity, child_limit, load_limit, rng, False)
            if len(base) <= nurses:
                break
        else:
            return []
    base.extend([] for _ in range(nurses - len(base)))
    results = []
    seen = set()
    misses = 0
    while len(results) < count and misses < 64:
        groups = [group.copy() for group in base]
        _vary(groups, zone, acuity, child_limit, load_limit, rng)
        rng.shuffle(groups)
        owners = [0] * len(infants)
        nurse_zones = []
        for j, group in enumerate(groups):
            nurse_zones.append(zone[group[0]] if group else rng.randrange(zones))
            for i in group:
                owners[i] = j
        key = (tuple(owners), tuple(nurse_zones))
        if key in seen:
            misses += 1
            continue
        seen.add(key)
        candidate = {
            'infant_nurse_assignment': [[int(j == owner) for j in range(nurses)] for owner in owners],
            'nurse_zone_assignment': [[int(k == assigned) for k in range(zones)] for assigned in nurse_zones]
        }
        if check_solution(data, candidate):
            misses += 1
            continue
        results.append(candidate)
        misses = 0
    return results
