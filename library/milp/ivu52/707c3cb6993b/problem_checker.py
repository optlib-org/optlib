import math
import random

OBJECTIVE_SENSE = 'minimize'


def _rows(data, field):
    value = data.get(field)
    return value if isinstance(value, (list, tuple)) else ()


def _record(value):
    return value if isinstance(value, dict) else {}


def _index(value, size):
    return type(value) is int and 0 <= value < size


def _number(value):
    return type(value) is int or (type(value) is float and math.isfinite(value))


def _bit(value):
    return type(value) in (int, float, bool) and value in (0, 1)


def _station(value):
    return type(value) in (str, int) and value != ''


def _interval(record, start, finish):
    return (_number(record.get(start)) and _number(record.get(finish))
            and record[start] <= record[finish]
            and _station(record.get('origin')) and _station(record.get('destination')))


def _within(value, rule, lower, upper):
    return (_number(rule.get(lower)) and _number(rule.get(upper))
            and rule[lower] <= value <= rule[upper])


def _at_most(value, rule, upper):
    return _number(rule.get(upper)) and value <= rule[upper]


def _task_data(data, tasks, errors):
    groups = {'timetabled': _rows(data, 'timetabled_trips'),
              'deadhead': _rows(data, 'deadhead_trips')}
    children = {kind: [[] for trip in trips] for kind, trips in groups.items()}
    schedule = _rows(data, 'scheduled_deadheads')
    targets = []
    usable = []
    for i, task in enumerate(tasks):
        kind = task.get('kind')
        parent = task.get('parent_id')
        valid = _interval(task, 'start', 'finish')
        target = None
        if isinstance(kind, str) and kind in groups:
            if _index(parent, len(groups[kind])):
                children[kind][parent].append(i)
                trip = _record(groups[kind][parent])
                valid = (valid and _interval(trip, 'departure', 'arrival')
                         and trip['departure'] <= task['start'] <= task['finish'] <= trip['arrival']
                         and (task['start'] != trip['departure'] or task['origin'] == trip['origin'])
                         and (task['finish'] != trip['arrival'] or task['destination'] == trip['destination']))
                if kind == 'timetabled':
                    target = 1
                elif parent < len(schedule) and _bit(schedule[parent]):
                    target = int(schedule[parent])
                else:
                    errors.append(f'Deadhead task {i} lacks a binary schedule indicator for its parent trip {parent}.')
            else:
                valid = False
        elif kind in ('independent', 'sign_on', 'sign_off', 'sign-on', 'sign-off'):
            valid = valid and parent is None
        else:
            valid = False
        if not valid:
            errors.append(f'Task {i} does not describe a located and timed driving unit of its parent trip or an independent driver activity.')
        targets.append(target)
        usable.append(valid)
    for kind, trips in groups.items():
        for parent, raw in enumerate(trips):
            ids = children[kind][parent]
            label = f'{kind.capitalize()} trip {parent}'
            if not ids:
                errors.append(f'{label} has no associated driving task.')
                continue
            trip = _record(raw)
            if not _interval(trip, 'departure', 'arrival') or not all(usable[i] for i in ids):
                errors.append(f'{label} has driving work whose extent cannot be verified against the trip.')
                continue
            ordered = sorted(ids, key=lambda i: (tasks[i]['start'], tasks[i]['finish'], i))
            first, last = tasks[ordered[0]], tasks[ordered[-1]]
            connected = all(tasks[a]['finish'] <= tasks[b]['start'] and
                            tasks[a]['destination'] == tasks[b]['origin']
                            for a, b in zip(ordered, ordered[1:]))
            if first['start'] != trip['departure'] or last['finish'] != trip['arrival'] or not connected:
                errors.append(f'{label} is not subdivided into ordered driving units from departure through arrival.')
    return targets, usable


def _network(data, tasks, usable, rules, errors):
    sink = len(tasks) + 1
    arcs = set()
    for i, pair in enumerate(_rows(data, 'links')):
        if not isinstance(pair, (list, tuple)) or len(pair) != 2:
            errors.append(f'Link {i} lacks an ordered pair of node IDs.')
            continue
        u, v = pair
        valid = _index(u, sink) and _index(v, sink + 1) and v > 0 and u != v
        if valid and u != 0 and v != sink:
            a, b = tasks[u - 1], tasks[v - 1]
            valid = usable[u - 1] and usable[v - 1] and a['destination'] == b['origin']
            if valid:
                gap = b['start'] - a['finish']
                valid = gap >= 0 and any(
                    _at_most(gap, rule, 'max_continue_gap') or
                    (_number(rule.get('part_count')) and rule['part_count'] >= 2
                     and _within(gap, rule, 'min_break', 'max_break'))
                    for rule in rules)
        if valid:
            arcs.add((u, v))
        else:
            errors.append(f'Link {i} ({u!r}, {v!r}) does not permit the indicated driver transition.')
    return arcs


def _part_data(data, tasks, usable, arcs, rules, errors):
    sink = len(tasks) + 1
    parts = []
    for i, ids in enumerate(_rows(data, 'parts_of_work')):
        if (not isinstance(ids, (list, tuple)) or not ids
                or not all(_index(r, len(tasks)) and usable[r] for r in ids)):
            errors.append(f'Part {i} lacks a nonempty traversal of valid tasks.')
            parts.append(None)
            continue
        nodes = [0] + [r + 1 for r in ids] + [sink]
        if len(set(ids)) != len(ids) or any(edge not in arcs for edge in zip(nodes, nodes[1:])):
            errors.append(f'Part {i} does not follow a source-to-sink path of feasible links.')
            parts.append(None)
            continue
        span = tasks[ids[-1]]['finish'] - tasks[ids[0]]['start']
        gaps = [tasks[b]['start'] - tasks[a]['finish'] for a, b in zip(ids, ids[1:])]
        types = {j for j, rule in enumerate(rules)
                 if _at_most(len(ids), rule, 'max_part_tasks')
                 and _at_most(span, rule, 'max_part_span')
                 and all(_at_most(gap, rule, 'max_continue_gap') for gap in gaps)}
        if not types:
            errors.append(f'Part {i} satisfies no applicable set of part length, span and continuation limits.')
            parts.append(None)
            continue
        parts.append((ids, types))
    return parts


def _inspect(data):
    errors = []
    tasks = [_record(t) for t in _rows(data, 'tasks')]
    rules = [_record(t) for t in _rows(data, 'duty_types')]
    targets, usable = _task_data(data, tasks, errors)
    arcs = _network(data, tasks, usable, rules, errors)
    parts = _part_data(data, tasks, usable, arcs, rules, errors)
    admissible = {tuple(seq) for seq in _rows(data, 'compatible_parts')
                  if isinstance(seq, (list, tuple)) and all(_index(p, len(parts)) for p in seq)}
    columns = []
    for i, raw in enumerate(_rows(data, 'duties')):
        duty = _record(raw)
        seq = duty.get('part_ids')
        type_id = duty.get('type_id')
        resolved = (isinstance(seq, (list, tuple)) and len(seq) > 0
                    and all(_index(p, len(parts)) and parts[p] is not None for p in seq))
        compatible = False
        typed = False
        ids = []
        if resolved:
            pieces = [parts[p][0] for p in seq]
            ids = [r for piece in pieces for r in piece]
            boundaries = [(a[-1], b[0]) for a, b in zip(pieces, pieces[1:])]
            gaps = [tasks[b]['start'] - tasks[a]['finish'] for a, b in boundaries]
            compatible = (tuple(seq) in admissible and len(set(ids)) == len(ids)
                          and all((a + 1, b + 1) in arcs for a, b in boundaries)
                          and all(any(_number(rule.get('part_count')) and rule['part_count'] == len(seq)
                                      and _within(gap, rule, 'min_break', 'max_break')
                                      for rule in rules) for gap in gaps))
            if _index(type_id, len(rules)):
                rule = rules[type_id]
                driving = sum(tasks[r]['finish'] - tasks[r]['start'] for r in ids
                              if tasks[r]['kind'] in ('timetabled', 'deadhead'))
                elapsed = tasks[ids[-1]]['finish'] - tasks[ids[0]]['start']
                typed = (_number(rule.get('part_count')) and rule['part_count'] == len(seq)
                         and _within(len(ids), rule, 'min_tasks', 'max_tasks')
                         and (rule.get('name') != 'tripper' or len(ids) == 1)
                         and all(type_id in parts[p][1] for p in seq)
                         and all(_within(gap, rule, 'min_break', 'max_break') for gap in gaps)
                         and _at_most(driving, rule, 'max_driving')
                         and _at_most(elapsed, rule, 'max_elapsed'))
        if not compatible:
            errors.append(f'Duty {i} does not concatenate a nonempty compatible sequence of legal parts.')
        if not typed:
            errors.append(f'Duty {i} lacks a valid assigned duty type for its parts, task count, breaks, driving time and elapsed time.')
        columns.append((frozenset(ids), compatible and typed))
    return targets, columns, errors


def check_objects(data):
    return _inspect(data)[2]


def _decisions(solution, size):
    values = _record(solution).get('selected_duties')
    if not isinstance(values, (list, tuple)) or len(values) != size:
        raise ValueError(f'selected_duties must contain exactly {size} decisions in duty ID order.')
    return values


def check_solution(data, solution):
    targets, columns, _ = _inspect(data)
    try:
        values = _decisions(solution, len(columns))
    except ValueError as error:
        return [str(error)]
    errors = []
    coverage = [0] * len(targets)
    for i, value in enumerate(values):
        if not _bit(value):
            errors.append(f'Duty {i} has a nonbinary selection.')
        elif value == 1:
            ids, legal = columns[i]
            if not legal:
                errors.append(f'Selected duty {i} is not a legal candidate duty.')
            for r in ids:
                coverage[r] += 1
    for r, target in enumerate(targets):
        if target is not None and coverage[r] != target:
            errors.append(f'Task {r} requires coverage {target} and occurs in {coverage[r]} selected duties.')
    return errors


def solution_objective(data, solution):
    size = len(_rows(data, 'duties'))
    values = _decisions(solution, size)
    costs = _rows(data, 'duty_costs')
    if len(costs) != size or not all(_number(c) and c >= 0 for c in costs):
        raise ValueError('Each candidate duty needs a finite nonnegative cost.')
    if not all(_bit(v) for v in values):
        raise ValueError('The objective requires binary duty decisions.')
    return math.fsum(costs[i] for i, value in enumerate(values) if value == 1)


def _exact_covers(required, rows, incidence, rng):
    order = sorted(required)
    rng.shuffle(order)
    order.sort(key=lambda r: len(rows[r]))
    for choices in rows.values():
        rng.shuffle(choices)
    covered = set()
    chosen = []
    # A frame remembers the first uncovered task and its untried duty choices.
    stack = []
    pos = 0
    while True:
        while pos < len(order) and order[pos] in covered:
            pos += 1
        if pos == len(order):
            yield tuple(chosen)
        else:
            stack.append((pos, iter(rows[order[pos]])))
        while stack:
            pos, choices = stack[-1]
            duty = next((d for d in choices if incidence[d].isdisjoint(covered)), None)
            if duty is not None:
                chosen.append(duty)
                covered.update(incidence[duty])
                pos += 1
                break
            stack.pop()
            if chosen:
                covered.difference_update(incidence[chosen.pop()])
        else:
            return
        # On resuming after a complete cover, undo the leaf before trying its siblings.
        if all(r in covered for r in order[pos:]):
            yield tuple(chosen)
            covered.difference_update(incidence[chosen.pop()])
            while stack:
                pos, choices = stack[-1]
                duty = next((d for d in choices if incidence[d].isdisjoint(covered)), None)
                if duty is not None:
                    chosen.append(duty)
                    covered.update(incidence[duty])
                    pos += 1
                    break
                stack.pop()
                if chosen:
                    covered.difference_update(incidence[chosen.pop()])
            else:
                return
            while pos < len(order) and order[pos] in covered:
                pos += 1
            if pos == len(order):
                # An empty child frame makes the ordinary backtrack undo this choice.
                stack.append((pos, iter(())))


def random_solutions(data, seed, count):
    if count <= 0:
        return []
    rng = random.Random(seed)
    targets, columns, _ = _inspect(data)
    required = {r for r, target in enumerate(targets) if target == 1}
    forbidden = {r for r, target in enumerate(targets) if target == 0}
    incidence = {}
    optional = []
    for i, (ids, legal) in enumerate(columns):
        if legal and ids.isdisjoint(forbidden):
            active = ids.intersection(required)
            if active:
                incidence[i] = active
            else:
                optional.append(i)
    seen = set()
    answers = []

    def save(chosen):
        key = frozenset(chosen)
        if key not in seen:
            seen.add(key)
            values = [0] * len(columns)
            for i in key:
                values[i] = 1
            answers.append({'selected_duties': values})

    candidates = list(incidence)
    for attempt in range(2 * count + 4):
        rng.shuffle(candidates)
        covered = set()
        chosen = []
        for i in candidates:
            if incidence[i].isdisjoint(covered):
                covered.update(incidence[i])
                chosen.append(i)
        if covered == required:
            save(chosen + [i for i in optional if rng.getrandbits(1)])
            if len(answers) == count:
                return answers
    rows = {r: [] for r in required}
    for i, ids in incidence.items():
        for r in ids:
            rows[r].append(i)
    for cover in _exact_covers(required, rows, incidence, rng):
        offset = rng.getrandbits(len(optional))
        for k in range(1 << len(optional)):
            mask = offset ^ k
            save(list(cover) + [i for j, i in enumerate(optional) if (mask >> j) & 1])
            if len(answers) == count:
                return answers
    return answers
