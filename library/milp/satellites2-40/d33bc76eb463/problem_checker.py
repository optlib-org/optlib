import math
import random

OBJECTIVE_SENSE = 'maximize'
_TIME_TOL = 1e-7
_CHORD_TOL = 1e-10


def _sequence(value):
    return isinstance(value, (list, tuple))


def _at(values, index):
    if _sequence(values) and 0 <= index < len(values):
        return values[index]
    return None


def _field(data, name, index):
    return _at(data.get(name), index)


def _number(value):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False
    try:
        return math.isfinite(value)
    except OverflowError:
        return False


def _name(value):
    return isinstance(value, str) and bool(value.strip())


def _count(value):
    return isinstance(value, int) and not isinstance(value, bool) and value >= 0


def _point(location):
    if not _sequence(location) or len(location) != 2 or not all(_number(v) for v in location):
        return None
    latitude, longitude = location
    if not -90 <= latitude <= 90:
        return None
    lat = math.radians(latitude)
    lon = math.radians(longitude % 360)
    return (math.cos(lat) * math.cos(lon), math.cos(lat) * math.sin(lon), math.sin(lat))


def _instrument(record, satellites):
    return (_sequence(record) and len(record) == 2 and _count(record[0])
            and record[0] < satellites and _name(record[1]))


def _setup(data, j):
    angle = data['maximum_swing_angles'][j]
    swing = data['swing_rates'][j]
    rotation = data['rotation_rates'][j]
    return 2.0 * angle / swing + math.pi / rotation + data['stabilization_times'][j]


def _compatible(data, i, j):
    requested = _field(data, 'mission_imaging_types', i)
    offered = _field(data, 'resource_imaging_types', j)
    return _name(requested) and _sequence(offered) and requested in offered


def _window(value):
    return (_sequence(value) and len(value) == 2 and all(_number(x) for x in value)
            and value[0] < value[1])


def _spacecraft_direction(elements, revolutions, minute):
    inclination, node_epoch, argument_epoch = elements
    days = minute / 1440.0
    node = node_epoch - math.tau * days
    argument = argument_epoch + math.tau * revolutions * days
    x = math.cos(argument)
    y = math.cos(inclination) * math.sin(argument)
    return (math.cos(node) * x - math.sin(node) * y,
            math.sin(node) * x + math.cos(node) * y,
            math.sin(inclination) * math.sin(argument))


def _arc_point(a, b, fraction):
    if fraction <= 0:
        return a
    if fraction >= 1:
        return b
    dot = sum(x * y for x, y in zip(a, b))
    angle = math.acos(max(-1.0, min(1.0, dot)))
    if math.pi - angle < 1e-12:
        raise ValueError('The ground-track arc is ambiguous.')
    if angle < 1e-8:
        left, right = 1.0 - fraction, fraction
    else:
        left = math.sin((1.0 - fraction) * angle) / math.sin(angle)
        right = math.sin(fraction * angle) / math.sin(angle)
    point = tuple(left * x + right * y for x, y in zip(a, b))
    norm = math.hypot(*point)
    return tuple(x / norm for x in point)


def _footprint(data, j, satellites):
    record = _field(data, 'satellite_instruments', j)
    if not _instrument(record, satellites):
        return None
    host = record[0]
    elements = _field(data, 'orbit_elements', host)
    rate = _field(data, 'orbits_per_day', host)
    altitude = _field(data, 'orbit_altitudes', host)
    swing = _field(data, 'maximum_swing_angles', j)
    if not (_sequence(elements) and len(elements) == 3 and all(_number(x) for x in elements)
            and _number(rate) and rate > 0 and _number(altitude) and altitude > 0
            and _number(swing) and swing >= 0):
        return None
    ratio = 1.0 + altitude / 6371.0
    look = min(swing, math.asin(1.0 / ratio))
    radius = math.asin(min(1.0, ratio * math.sin(look))) - look
    return host, elements, rate, 2.0 * math.sin(radius / 2.0)


def _visible_throughout(target, footprint, opening, closing, knots):
    host, elements, rate, chord_limit = footprint
    for minute in range(math.floor(opening / 60), math.ceil(closing / 60)):
        for index in (minute, minute + 1):
            if (host, index) not in knots:
                knots[host, index] = _spacecraft_direction(elements, rate, index)
        a, b = knots[host, minute], knots[host, minute + 1]
        left = max(0.0, (opening - 60 * minute) / 60.0)
        right = min(1.0, (closing - 60 * minute) / 60.0)
        # A spherical cap smaller than a hemisphere contains the minor arc
        # between any two of its points. Test both ends of each clipped arc.
        for fraction in (left, right):
            if math.dist(target, _arc_point(a, b, fraction)) > chord_limit + _CHORD_TOL:
                return False
    return True


def check_objects(data):
    errors = []
    counts = []
    for field in ('num_missions', 'num_resources', 'num_satellites'):
        value = data.get(field)
        if not _count(value):
            errors.append(f'{field} must specify a nonnegative integer count.')
            value = 0
        counts.append(value)
    n, r, satellites = counts
    missions = data.get('missions')
    resources = data.get('satellite_instruments')
    windows = data.get('visible_time_windows')
    for field, values, size in (('missions', missions, n), ('satellite_instruments', resources, r),
                                ('visible_time_windows', windows, n)):
        if not _sequence(values) or len(values) != size:
            errors.append(f'{field} must have {size} entries.')
    targets = []
    for i in range(n):
        mission = _at(missions, i)
        target = _point(_field(data, 'target_locations', i))
        targets.append(target)
        duration = _field(data, 'observation_durations', i)
        if mission is None or target is None or not _number(duration) or duration <= 0:
            errors.append(f'Mission {i} requires a point target and a positive uninterrupted observation duration.')
        weight = _field(data, 'mission_weights', i)
        if not _number(weight) or weight <= 0:
            errors.append(f'Mission {i} requires a positive finite importance weight.')
    footprints = []
    for j in range(r):
        if not _instrument(_at(resources, j), satellites):
            errors.append(f'Resource {j} requires a named instrument or operating mode on an existing satellite.')
        footprints.append(_footprint(data, j, satellites))
    horizon = data.get('scheduling_horizon')
    knots = {}
    for i, row in enumerate(windows if _sequence(windows) else ()):
        if not _sequence(row) or len(row) != r:
            errors.append(f'Visible windows for mission {i} require {r} resource lists.')
        for j, group in enumerate(row if _sequence(row) else ()):
            if not _sequence(group):
                errors.append(f'Visible windows for mission {i}, resource {j} require a list of intervals.')
                continue
            for k, interval in enumerate(group):
                label = f'Window ({i}, {j}, {k})'
                if not _window(interval):
                    errors.append(f'{label} requires finite opening and closing times in increasing order.')
                    continue
                opening, closing = interval
                if not _number(horizon) or opening < 0 or closing > horizon:
                    errors.append(f'{label} must lie within the scheduling period.')
                    continue
                if (i >= n or j >= r or _at(missions, i) is None or targets[i] is None
                        or footprints[j] is None):
                    errors.append(f'{label} lacks the target, resource, or orbital data needed to establish continuous visibility.')
                    continue
                try:
                    visible = _visible_throughout(targets[i], footprints[j], opening, closing, knots)
                except (ValueError, OverflowError):
                    visible = False
                if not visible:
                    errors.append(f'{label} fails the continuous target visibility test for resource {j}.')
    return errors


def _shape(values, size):
    return _sequence(values) and len(values) == size


def check_solution(data, solution):
    if not isinstance(solution, dict):
        return ['The solution must contain window selections and a start-time map.']
    n, r = data['num_missions'], data['num_resources']
    windows = data['visible_time_windows']
    bits = solution.get('window_selected')
    starts = solution.get('observation_start_times')
    errors = []
    if not _shape(bits, n):
        errors.append(f'window_selected requires exactly {n} mission rows.')
    if not isinstance(starts, dict):
        errors.append('observation_start_times must be a map keyed by decimal mission index strings.')
        starts = {}
    assigned = set()
    usage = [[] for j in range(r)]
    schedules = [[] for j in range(r)]
    for i in range(n):
        row = _at(bits, i)
        if not _shape(row, r):
            errors.append(f'Mission {i} requires exactly {r} resource selection lists.')
        choices = []
        for j in range(r):
            group = _at(row, j)
            expected = len(windows[i][j])
            if not _shape(group, expected):
                errors.append(f'Selection ({i}, {j}) requires exactly {expected} window entries.')
            for k in range(expected):
                bit = _at(group, k)
                if bit is None and (not _sequence(group) or k >= len(group)):
                    continue
                if not isinstance(bit, (int, float)) or bit not in (0, 1):
                    errors.append(f'Selection ({i}, {j}, {k}) must be binary.')
                elif bit == 1:
                    choices.append((j, k))
        if not choices:
            continue
        assigned.add(str(i))
        if len(choices) > 1:
            errors.append(f'Mission {i} has more than one resource-window assignment.')
        duration = data['observation_durations'][i]
        start = starts.get(str(i))
        timed = _number(start)
        if not timed:
            errors.append(f'Selected mission {i} requires a finite observation start time.')
        else:
            finish = start + duration
            if start < data['earliest_observation_times'][i] - _TIME_TOL or finish > data['latest_observation_times'][i] + _TIME_TOL:
                errors.append(f'Mission {i} does not fit its release time and completion deadline.')
            if start < -_TIME_TOL or finish > data['scheduling_horizon'] + _TIME_TOL:
                errors.append(f'Mission {i} extends outside the scheduling period.')
        for j, k in choices:
            usage[j].append(duration)
            if not _compatible(data, i, j):
                errors.append(f'Resource {j} does not provide the imaging type requested by mission {i}.')
            if timed:
                interval = windows[i][j][k]
                if not _window(interval) or start < interval[0] - _TIME_TOL or finish > interval[1] + _TIME_TOL:
                    errors.append(f'Mission {i} does not fit selected window ({i}, {j}, {k}).')
                schedules[j].append((start, finish, i))
    for key in starts:
        if key not in assigned:
            errors.append(f'Start-time key {key!r} does not identify a selected mission by its decimal index string.')
    for j in range(r):
        if math.fsum(usage[j]) > data['maximum_usage_times'][j] + _TIME_TOL:
            errors.append(f'Resource {j} exceeds its total observation time budget.')
        ordered = sorted(schedules[j])
        if len(ordered) >= 2:
            setup = _setup(data, j)
            for previous, following in zip(ordered, ordered[1:]):
                if following[0] < previous[1] + setup - _TIME_TOL:
                    errors.append(f'Resource {j} has insufficient setup time between missions {previous[2]} and {following[2]}.')
    return errors


def solution_objective(data, solution):
    selected = solution['window_selected']
    return math.fsum(data['mission_weights'][i] for i in range(data['num_missions'])
                     if any(selected[i][j][k] == 1 for j in range(data['num_resources'])
                            for k in range(len(data['visible_time_windows'][i][j]))))


def _opportunities(data):
    candidates = []
    for i in range(data['num_missions']):
        duration = data['observation_durations'][i]
        release = max(0.0, data['earliest_observation_times'][i])
        deadline = min(data['scheduling_horizon'], data['latest_observation_times'][i])
        choices = []
        for j in range(data['num_resources']):
            if not _compatible(data, i, j) or duration > data['maximum_usage_times'][j]:
                continue
            for k, interval in enumerate(data['visible_time_windows'][i][j]):
                if _window(interval):
                    lower = max(release, interval[0])
                    upper = min(deadline, interval[1]) - duration
                    if lower <= upper:
                        choices.append((j, k, lower, upper))
        if choices:
            candidates.append((i, choices))
    return candidates


def _construct(data, candidates, setups, rng, limit):
    order = list(candidates)
    rng.shuffle(order)
    calendars = [[] for j in setups]
    remaining = list(data['maximum_usage_times'])
    assignments = []
    for i, choices in order:
        duration = data['observation_durations'][i]
        options = list(choices)
        rng.shuffle(options)
        for j, k, lower, upper in options:
            if duration > remaining[j]:
                continue
            calendar = calendars[j]
            gaps = []
            for pos in range(len(calendar) + 1):
                left = max(lower, calendar[pos - 1][1] + setups[j]) if pos else lower
                right = min(upper, calendar[pos][0] - setups[j] - duration) if pos < len(calendar) else upper
                if left <= right:
                    gaps.append((pos, left, right))
            if gaps:
                pos, left, right = rng.choice(gaps)
                start = rng.uniform(left, right)
                calendar.insert(pos, (start, start + duration))
                remaining[j] -= duration
                assignments.append((i, j, k, start))
                break
        if len(assignments) >= limit:
            break
    return assignments


def random_solutions(data, seed, count):
    if count <= 0:
        return []
    rng = random.Random(seed)
    candidates = _opportunities(data)
    setups = [_setup(data, j) for j in range(data['num_resources'])]
    results = []
    seen = set()

    def record(assignments):
        signature = tuple(sorted(assignments))
        if signature in seen:
            return
        selected = [[[0] * len(group) for group in row] for row in data['visible_time_windows']]
        starts = {}
        for i, j, k, start in assignments:
            selected[i][j][k] = 1
            starts[str(i)] = start
        solution = {'window_selected': selected, 'observation_start_times': starts}
        if not check_solution(data, solution):
            seen.add(signature)
            results.append(solution)

    if candidates:
        record(_construct(data, candidates, setups, rng, len(candidates)))
    if len(results) < count:
        record([])
    if not candidates or len(results) >= count:
        return results
    for attempt in range(10 * count):
        limit = rng.randint(1, len(candidates))
        record(_construct(data, candidates, setups, rng, limit))
        if len(results) >= count:
            return results
    # Cover distinct singleton choices even when contention makes random trials repetitive.
    for i, choices in candidates:
        for j, k, lower, upper in choices:
            for start in (lower, upper):
                record([(i, j, k, start)])
                if len(results) >= count:
                    return results
    return results
