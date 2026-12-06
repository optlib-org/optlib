import math
import random
from itertools import combinations

OBJECTIVE_SENSE = 'minimize'
TIME_TOL = 1e-7


def _finite(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def _array(value, size, label, errors):
    if not isinstance(value, (list, tuple)):
        errors.append(f'{label} must be an array with {size} entries.')
        return [None] * size
    if len(value) != size:
        errors.append(f'{label} has {len(value)} entries and requires {size}.')
    return list(value[:size]) + [None] * max(0, size - len(value))


def _records(data, field, count_field, errors):
    records = data.get(field)
    if not isinstance(records, (list, tuple)):
        errors.append(f'{field} must be an array of records.')
        records = []
    count = data.get(count_field)
    if type(count) is not int or count != len(records):
        errors.append(f'{count_field} must equal the number of records in {field} ({len(records)}).')
    result = []
    for index, record in enumerate(records):
        if not isinstance(record, dict):
            errors.append(f'{field}[{index}] must be a record.')
            record = {}
        result.append(record)
    return result


def _heading(ship):
    start = ship.get('start_km')
    target = ship.get('target_km')
    if _finite(start) and _finite(target) and start != target:
        return 1 if target > start else -1
    return None


def _group(ship):
    value = ship.get('traffic_group')
    return value if _finite(value) and value in (1, 2, 3, 4, 5, 6) else None


def _needs_order(segment, i, j, headings, groups):
    if i == j or segment.get('kind') == 'siding':
        return False
    if segment.get('kind') != 'transit' or headings[i] is None or headings[j] is None:
        return None
    if headings[i] == headings[j]:
        return True
    number = segment.get('passage_number')
    if number not in (6, 7, 8) or groups[i] is None or groups[j] is None:
        return None
    return groups[i] + groups[j] > number


def check_objects(data):
    if not isinstance(data, dict):
        return ['The instance must be a record.']
    errors = []
    segments = _records(data, 'segments', 'num_segments', errors)
    ships = _records(data, 'ships', 'num_ships', errors)
    if not segments:
        errors.append('The canal requires at least one segment to define its interval.')
    for e, segment in enumerate(segments):
        left = segment.get('left_km')
        right = segment.get('right_km')
        if not (_finite(left) and _finite(right) and left < right):
            errors.append(f'Segment {e} must have finite endpoints with left_km < right_km.')
        if e:
            previous = segments[e - 1].get('right_km')
            if not (_finite(left) and _finite(previous) and left == previous):
                errors.append(f'Segment {e} must start at the right endpoint of segment {e - 1}.')
        kind = segment.get('kind')
        if kind == 'siding':
            if 'passage_number' not in segment or segment['passage_number'] is not None:
                errors.append(f'Siding {e} requires a null passage_number.')
        elif kind == 'transit':
            if segment.get('passage_number') not in (6, 7, 8):
                errors.append(f'Transit segment {e} requires passage number 6, 7, or 8.')
        else:
            errors.append(f'Segment {e} must be a siding or a transit segment.')

    canal_left = segments[0].get('left_km') if segments else None
    canal_right = segments[-1].get('right_km') if segments else None
    headings = [_heading(ship) for ship in ships]
    groups = [_group(ship) for ship in ships]
    for i, ship in enumerate(ships):
        if headings[i] is None:
            errors.append(f'Ship {i} requires distinct finite start and target coordinates to define its heading.')
        for field in ('start_km', 'target_km'):
            x = ship.get(field)
            if not (_finite(x) and _finite(canal_left) and _finite(canal_right) and canal_left <= x <= canal_right):
                errors.append(f'Ship {i} requires {field} within the canal interval.')
        if groups[i] is None:
            errors.append(f'Ship {i} requires a traffic group from 1 through 6.')
        if ship.get('speed_kmh') not in (12, 15):
            errors.append(f'Ship {i} requires a fixed full sailing speed of 12 or 15 km/h.')
        if not _finite(ship.get('release_min')):
            errors.append(f'Ship {i} requires a finite release time in minutes.')

    matrices = _array(data.get('headways'), len(segments), 'headways', errors)
    for e, segment in enumerate(segments):
        rows = _array(matrices[e], len(ships), f'headways[{e}]', errors)
        for i, row in enumerate(rows):
            values = _array(row, len(ships), f'headways[{e}][{i}]', errors)
            for j, value in enumerate(values):
                label = f'Clearance on segment {e} for ship {i} followed by ship {j}'
                if not _finite(value) or value < 0:
                    errors.append(f'{label} must be finite and nonnegative.')
                    continue
                required = _needs_order(segment, i, j, headings, groups)
                if required is None:
                    errors.append(f'{label} cannot be classified from the segment and ship attributes.')
                elif required and value == 0:
                    errors.append(f'{label} must be positive for this conflicting pair.')
                elif not required and value != 0:
                    errors.append(f'{label} must be zero for this siding, diagonal, or permitted meeting.')
    return errors


def _routes(data):
    routes = []
    for ship in data['ships']:
        start, target = ship['start_km'], ship['target_km']
        low, high = sorted((start, target))
        pace = 60.0 / ship['speed_kmh']
        route = []
        for e, segment in enumerate(data['segments']):
            left = max(low, segment['left_km'])
            right = min(high, segment['right_km'])
            if left < right:
                entry, exit_km = (left, right) if start < target else (right, left)
                route.append((e, entry, exit_km, (right - left) * pace))
        if start > target:
            route.reverse()
        routes.append(route)
    return routes


def _conflicts(data, routes):
    ships = data['ships']
    headings = [_heading(ship) for ship in ships]
    groups = [_group(ship) for ship in ships]
    visitors = [[] for _ in data['segments']]
    for i, route in enumerate(routes):
        for k, (e, entry, exit_km, _) in enumerate(route):
            if data['segments'][e]['kind'] == 'transit':
                visitors[e].append((i, k, entry, min(entry, exit_km), max(entry, exit_km)))
    for e, visits in enumerate(visitors):
        for first, second in combinations(visits, 2):
            i, k, entry_i, low_i, high_i = first
            j, l, entry_j, low_j, high_j = second
            low, high = max(low_i, low_j), min(high_i, high_j)
            if low > high or not _needs_order(data['segments'][e], i, j, headings, groups):
                continue
            # The difference of the two sailing-time offsets is affine on the overlap.
            differences = []
            for x in (low, high):
                offset_i = abs(x - entry_i) * (60.0 / ships[i]['speed_kmh'])
                offset_j = abs(x - entry_j) * (60.0 / ships[j]['speed_kmh'])
                differences.append(offset_i - offset_j)
            forward = data['headways'][e][i][j] + max(differences)
            reverse = data['headways'][e][j][i] - min(differences)
            yield e, i, j, k, l, forward, reverse


def _numeric_row(value, size, label, errors):
    row = _array(value, size, label, errors)
    for k, number in enumerate(row):
        if not _finite(number):
            errors.append(f'{label}[{k}] must contain a finite number of minutes.')
            row[k] = None
    return row


def check_solution(data, solution):
    errors = check_objects(data)
    if errors:
        return errors
    if not isinstance(solution, dict):
        return ['The solution must be a record.']
    routes = _routes(data)
    n = len(routes)
    visit_rows = _array(solution.get('visit_times'), n, 'visit_times', errors)
    wait_rows = _array(solution.get('siding_waits'), n, 'siding_waits', errors)
    visits = []
    for i, route in enumerate(routes):
        times = _numeric_row(visit_rows[i], len(route), f'visit_times[{i}]', errors)
        visits.append(times)
        sidings = [e for e, _, _, _ in route if data['segments'][e]['kind'] == 'siding']
        waits = _numeric_row(wait_rows[i], len(sidings), f'siding_waits[{i}]', errors)
        wait_by_segment = dict(zip(sidings, waits))
        if times[0] is not None and times[0] < data['ships'][i]['release_min'] - TIME_TOL:
            errors.append(f'Ship {i} starts before its release time.')
        for k, (e, _, _, sailing) in enumerate(route):
            wait = wait_by_segment.get(e, 0.0)
            if wait is not None and wait < -TIME_TOL:
                errors.append(f'Ship {i} has a negative wait in siding {e}.')
            if k + 1 == len(route) or wait is None or times[k] is None or times[k + 1] is None:
                continue
            elapsed = times[k + 1] - times[k]
            if abs(elapsed - (sailing + wait)) > TIME_TOL:
                if e in wait_by_segment:
                    errors.append(f'Ship {i} elapsed time in siding {e} must equal sailing time plus its assigned wait.')
                else:
                    errors.append(f'Ship {i} elapsed time on transit segment {e} must equal its fixed sailing time.')

    conflicts = list(_conflicts(data, routes))
    orders = _array(solution.get('transit_precedences'), len(conflicts), 'transit_precedences', errors)
    for decision, (e, i, j, k, l, forward, reverse) in zip(orders, conflicts):
        if not isinstance(decision, (int, float)) or decision not in (0, 1):
            errors.append(f'Segment {e}, ships {i} and {j} require one binary precedence decision.')
            continue
        if visits[i][k] is None or visits[j][l] is None:
            continue
        gap = visits[j][l] - visits[i][k]
        if decision == 1 and gap < forward - TIME_TOL:
            errors.append(f'Segment {e}, ship {j} fails to clear ship {i} by the required headway throughout their overlap.')
        if decision == 0 and -gap < reverse - TIME_TOL:
            errors.append(f'Segment {e}, ship {i} fails to clear ship {j} by the required headway throughout their overlap.')
    return errors


def solution_objective(data, solution):
    contributions = []
    for i, route in enumerate(_routes(data)):
        ship = data['ships'][i]
        e, _, _, last_sailing = route[-1]
        last_wait = solution['siding_waits'][i][-1] if data['segments'][e]['kind'] == 'siding' else 0.0
        arrival = solution['visit_times'][i][-1] + last_sailing + last_wait
        uninterrupted = abs(ship['target_km'] - ship['start_km']) * (60.0 / ship['speed_kmh'])
        contributions.append(arrival - ship['release_min'] - uninterrupted)
    return math.fsum(contributions)


def random_solutions(data, seed, count):
    if count <= 0:
        return []
    errors = check_objects(data)
    if errors:
        raise ValueError('\n'.join(errors))
    rng = random.Random(seed)
    routes = _routes(data)
    conflicts = list(_conflicts(data, routes))
    incident = [[] for _ in routes]
    for q, (_, i, j, k, l, forward, reverse) in enumerate(conflicts):
        incident[i].append((q, j, k, l, forward, reverse, True))
        incident[j].append((q, i, l, k, reverse, forward, False))

    results = []
    for _ in range(count if routes else 1):
        priority = list(range(len(routes)))
        rng.shuffle(priority)
        visits = [None] * len(routes)
        waits = [None] * len(routes)
        orders = [None] * len(conflicts)
        for i in priority:
            offsets = []
            waits[i] = []
            elapsed = 0.0
            for e, _, _, sailing in routes[i]:
                offsets.append(elapsed)
                elapsed += sailing
                if data['segments'][e]['kind'] == 'siding':
                    wait = rng.uniform(0.0, 12.0) if rng.random() < 0.35 else 0.0
                    elapsed += wait
                    waits[i].append(wait)

            # Translating this entire itinerary preserves every assigned siding wait.
            # Each scheduled neighbor excludes one open interval of departure times per conflict.
            intervals = []
            for q, j, k, l, lead_gap, follow_gap, lower_index in incident[i]:
                if visits[j] is None:
                    continue
                reference = visits[j][l] - offsets[k]
                intervals.append((reference - lead_gap, reference + follow_gap, q, lower_index))
            intervals.sort()
            departure = data['ships'][i]['release_min'] + rng.uniform(0.0, 8.0)
            for latest_leading, earliest_following, _, _ in intervals:
                if latest_leading < departure < earliest_following:
                    departure = earliest_following
            visits[i] = [departure + offset for offset in offsets]
            for latest_leading, _, q, lower_index in intervals:
                leads = departure <= latest_leading
                orders[q] = int(leads == lower_index)
        candidate = {'visit_times': visits, 'siding_waits': waits, 'transit_precedences': orders}
        if not check_solution(data, candidate) and candidate not in results:
            results.append(candidate)
    return results
