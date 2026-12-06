import math
import random


OBJECTIVE_SENSE = 'minimize'


def _sequence(value):
    return isinstance(value, (list, tuple))


def _records(data, field):
    value = data.get(field)
    return value if _sequence(value) else ()


def _record(value):
    return value if isinstance(value, dict) else {}


def _index(value, size):
    return type(value) is int and 0 <= value < size


def _number(value):
    return type(value) is int or (type(value) is float and math.isfinite(value))


def _dimensions(data):
    errors = []
    for field in ('stations', 'tasks', 'duties'):
        records = data.get(field)
        count = data.get('num_' + field)
        if not _sequence(records) or type(count) is not int or len(records) != count:
            errors.append(f'The {field} table must have exactly num_{field} entries.')
    return errors


def _network(data, errors):
    stations = _records(data, 'stations')
    tasks = [_record(task) for task in _records(data, 'tasks')]
    bases = {b for b in _records(data, 'crew_bases') if _index(b, len(stations))}
    task_ok = []
    for k, task in enumerate(tasks):
        places = all(_index(task.get(key), len(stations)) for key in ('origin', 'destination'))
        start, end = task.get('departure'), task.get('arrival')
        times = _number(start) and _number(end) and start < end
        task_ok.append(places and times)
        if not places or not times:
            errors.append(f'Task {k} must have two known stations and finite times with arrival strictly after departure.')

    sources, sinks, transfers = set(), set(), set()
    connections = _records(data, 'connections')
    transfer_by_id = {}
    for a, raw in enumerate(connections):
        arc = _record(raw)
        kind = arc.get('type')
        if kind in ('source', 'sink'):
            base, k = arc.get('base'), arc.get('task')
            endpoint = 'origin' if kind == 'source' else 'destination'
            if (_index(base, len(stations)) and base in bases and _index(k, len(tasks))
                    and _index(tasks[k].get(endpoint), len(stations)) and tasks[k][endpoint] == base):
                table = sources if kind == 'source' else sinks
                table.add((base, k))
            else:
                errors.append(f'Connection {a} must join an eligible base to the matching {endpoint} of its task.')
        elif kind == 'transfer':
            i, j = arc.get('previous_task'), arc.get('next_task')
            if not (_index(i, len(tasks)) and _index(j, len(tasks))):
                errors.append(f'Connection {a} must identify two existing tasks in travel order.')
                continue
            prev, nxt = tasks[i], tasks[j]
            arrival, departure = prev.get('arrival'), nxt.get('departure')
            same_place = (_index(prev.get('destination'), len(stations))
                          and _index(nxt.get('origin'), len(stations))
                          and prev['destination'] == nxt['origin'])
            gap = departure - arrival if _number(arrival) and _number(departure) else None
            same_unit = (prev.get('rolling_stock_unit') is not None
                         and prev['rolling_stock_unit'] == nxt.get('rolling_stock_unit'))
            if not same_place or gap is None or not (0 <= gap <= 120 and (gap >= 10 or same_unit)):
                errors.append(f'Connection {a} needs a common transfer station, a gap of 0 to 120 minutes, and at least 10 minutes for a stock change.')
            else:
                transfers.add((i, j))
                transfer_by_id[a] = (i, j)
        else:
            errors.append(f'Connection {a} must identify a source, transfer, or sink connection.')

    meals = {}
    duration = data.get('meal_break_minutes')
    annotations = data.get('break_arcs')
    if not isinstance(annotations, dict):
        errors.append('The designated break connections require a break_arcs table of timed intervals.')
        annotations = {}
    arc_ids = {str(a): a for a in range(len(connections))}
    for key, raw in annotations.items():
        a = arc_ids.get(key) if isinstance(key, str) else key
        if not _index(a, len(connections)) or a not in transfer_by_id:
            errors.append(f'Break connection {key} must identify a permitted task transfer.')
            continue
        i, j = transfer_by_id[a]
        interval = _record(raw)
        start, end = interval.get('start'), interval.get('end')
        if (_number(start) and _number(end) and _number(duration) and duration > 0
                and end - start == duration and tasks[i]['arrival'] + 5 <= start
                and end + 5 <= tasks[j]['departure']):
            meals.setdefault((i, j), []).append((start, end))
        else:
            errors.append(f'Connection {a} needs a meal interval of the prescribed duration with five travel minutes on each side inside the transfer.')
    return tasks, task_ok, bases, sources, sinks, transfers, meals


def _duty_errors(data, network, j, raw):
    tasks, task_ok, bases, sources, sinks, transfers, meals = network
    duty = _record(raw)
    path, base = duty.get('tasks'), duty.get('base')
    errors = []
    known = _sequence(path) and all(_index(k, len(tasks)) for k in path)
    if not known:
        errors.append(f'Duty {j} needs known task IDs to verify its limit of 12 distinct rows.')
    elif len(set(path)) > 12:
        errors.append(f'Duty {j} covers more than 12 distinct task rows.')

    path = path if _sequence(path) else ()
    first = tasks[path[0]] if path and _index(path[0], len(tasks)) else {}
    last = tasks[path[-1]] if path and _index(path[-1], len(tasks)) else {}
    eligible = type(base) is int and base in bases
    if not (eligible and type(first.get('origin')) is int and first['origin'] == base
            and type(last.get('destination')) is int and last['destination'] == base):
        errors.append(f'Duty {j} must start and finish at its declared eligible crew base.')
    if not (known and path and eligible and all(task_ok[k] for k in path)
            and (base, path[0]) in sources and (base, path[-1]) in sinks
            and all(pair in transfers for pair in zip(path, path[1:]))):
        errors.append(f'Duty {j} must follow a permitted source-to-sink path through its ordered tasks.')

    start, end = first.get('departure'), last.get('arrival')
    timed = _number(start) and _number(end)
    limit = data.get('max_duty_minutes')
    if not (timed and _number(limit) and end - start <= limit):
        errors.append(f'Duty {j} must have a verifiable elapsed time within max_duty_minutes.')
    side = data.get('max_without_break_minutes')
    qualifying = False
    if timed and _number(side):
        for i, k in zip(path, path[1:]):
            if _index(i, len(tasks)) and _index(k, len(tasks)):
                if any(0 <= bs - start <= side and 0 <= end - be <= side
                       for bs, be in meals.get((i, k), ())):
                    qualifying = True
                    break
    if not qualifying:
        errors.append(f'Duty {j} needs one designated meal break satisfying both limits on time without a break.')
    return errors


def check_objects(data):
    errors = _dimensions(data)
    network = _network(data, errors)
    for j, duty in enumerate(_records(data, 'duties')):
        errors.extend(_duty_errors(data, network, j, duty))
    return errors


def _flags(solution, size):
    flags = _record(solution).get('selected_duties')
    if not _sequence(flags):
        return (), ['selected_duties must be a binary vector in candidate duty order.']
    errors = []
    if len(flags) != size:
        errors.append(f'selected_duties has {len(flags)} entries and requires {size}.')
    for j, value in enumerate(flags):
        if type(value) not in (bool, int, float) or value not in (0, 1):
            errors.append(f'Duty indicator {j} must be binary.')
    return flags, errors


def check_solution(data, solution):
    duties = _records(data, 'duties')
    flags, errors = _flags(solution, len(duties))
    errors.extend(_dimensions(data))
    network = _network(data, [])
    covered = set()
    for j, (flag, duty) in enumerate(zip(flags, duties)):
        if type(flag) in (bool, int, float) and flag == 1:
            violations = _duty_errors(data, network, j, duty)
            errors.extend(violations)
            if not violations:
                covered.update(duty['tasks'])
    for k in range(len(network[0])):
        if k not in covered:
            errors.append(f'Task {k} is uncovered by the selected feasible duties.')
    return errors


def solution_objective(data, solution):
    size = len(_records(data, 'duties'))
    flags, errors = _flags(solution, size)
    if errors:
        raise ValueError(errors[0])
    costs = _records(data, 'column_costs')
    if len(costs) != size:
        raise ValueError('Each candidate duty requires one supplied cost.')
    return float(sum(cost for flag, cost in zip(flags, costs) if flag == 1))


def _can_drop(rows, counts, j):
    return all(counts[k] > 1 for k in rows[j])


def _change(flags, rows, counts, j, delta):
    flags[j] += delta
    for k in rows[j]:
        counts[k] += delta


def _enumerate_covers(full, rows, totals, order):
    # Each feasible removal set has one increasing sequence of positions in order.
    flags, counts = full.copy(), totals.copy()
    yield flags
    next_position = [0]
    while next_position:
        pos = next_position[-1]
        if pos == len(order):
            next_position.pop()
            if next_position:
                restored = order[next_position[-1] - 1]
                _change(flags, rows, counts, restored, 1)
            continue
        next_position[-1] += 1
        j = order[pos]
        if _can_drop(rows, counts, j):
            _change(flags, rows, counts, j, -1)
            next_position.append(pos + 1)
            yield flags


def random_solutions(data, seed, count):
    if count <= 0 or _dimensions(data):
        return []
    rng = random.Random(seed)
    network = _network(data, [])
    duties = _records(data, 'duties')
    rows = [()] * len(duties)
    full = bytearray(len(duties))
    totals = [0] * len(network[0])
    for j, duty in enumerate(duties):
        if not _duty_errors(data, network, j, duty):
            rows[j] = tuple(dict.fromkeys(duty['tasks']))
            _change(full, rows, totals, j, 1)
    if any(n == 0 for n in totals):
        return []
    order = [j for j, value in enumerate(full) if value and _can_drop(rows, totals, j)]
    seen, result = set(), []
    while len(result) < count:
        flags, counts = full.copy(), totals.copy()
        rng.shuffle(order)
        probability = rng.random() if result else 1.0
        for j in order:
            if rng.random() < probability and _can_drop(rows, counts, j):
                _change(flags, rows, counts, j, -1)
        key = bytes(flags)
        if key in seen:
            break
        seen.add(key)
        result.append({'selected_duties': list(flags)})
    if len(result) < count:
        rng.shuffle(order)
        for flags in _enumerate_covers(full, rows, totals, order):
            key = bytes(flags)
            if key not in seen:
                seen.add(key)
                result.append({'selected_duties': list(flags)})
                if len(result) == count:
                    break
    return result
