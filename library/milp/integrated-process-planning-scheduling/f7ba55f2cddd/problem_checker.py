import itertools
import math
import random


OBJECTIVE_SENSE = 'minimize'


def _sequence(value):
    return isinstance(value, (list, tuple))


def _index(value, size):
    return type(value) is int and 0 <= value < size


def _at(rows, index):
    if _sequence(rows) and _index(index, len(rows)):
        return rows[index]
    return None


def _job_field(data, name, i):
    return _at(data.get(name), i)


def _number(value):
    return isinstance(value, (int, float)) and math.isfinite(value)


def _le(a, b):
    return a <= b or a - b <= 1e-6 + 1e-6 * max(abs(a), abs(b))


def _equal(a, b):
    return _le(a, b) and _le(b, a)


def _types(data, i):
    rows = _job_field(data, 'operations', i)
    if not _sequence(rows):
        return []
    return [row.get('type') if isinstance(row, dict) else None for row in rows]


def _times(data, i, j):
    machines = _at(_job_field(data, 'candidate_machines', i), j)
    times = _at(_job_field(data, 'processing_times', i), j)
    m = data.get('num_machines')
    if type(m) is not int or not _sequence(machines) or not _sequence(times):
        return None
    if not machines or len(machines) != len(times):
        return None
    if not all(_index(k, m) for k in machines) or len(set(machines)) != len(machines):
        return None
    if not all(_number(t) for t in times):
        return None
    return dict(zip(machines, times))


def _open_pairs(order, edges, kinds):
    descendants = {u: set() for u in order}
    outgoing = {u: [] for u in order}
    for u, v in edges:
        outgoing[u].append(v)
    for u in reversed(order):
        for v in outgoing[u]:
            descendants[u].add(v)
            descendants[u].update(descendants[v])
    processing = sorted(u for u in order if kinds[u] == 'processing')
    return {(u, v) for u, v in itertools.combinations(processing, 2)
            if v not in descendants[u] and u not in descendants[v]}


def _graph(data, i):
    kinds = _types(data, i)
    n = len(kinds)
    rows = _job_field(data, 'operations', i)
    graph = _job_field(data, 'process_graphs', i)
    graph = graph if isinstance(graph, dict) else {}
    arcs = graph.get('arcs')
    groups = graph.get('or_groups')
    dag_error = f'Job graph {i} must be an acyclic directed graph spanning its operations from its unique start to its unique end.'
    link_error = f'Job graph {i} must group its outgoing OR links by connector and identify the merge of each group.'
    valid_nodes = (n > 0 and all(isinstance(row, dict) and _index(row.get('id'), n)
                   and row['id'] == j for j, row in enumerate(rows)))
    valid_nodes = valid_nodes and all(k in ('start', 'end', 'auxiliary', 'processing') for k in kinds)
    valid_arcs = _sequence(arcs) and all(_sequence(a) and len(a) == 3 and _index(a[0], n)
                 and _index(a[1], n) and a[2] in ('AND', 'OR') for a in arcs)
    if not (valid_nodes and valid_arcs and kinds.count('start') == kinds.count('end') == 1):
        errors = [dag_error]
        if not valid_arcs or not _sequence(groups) or groups or any(a[2] == 'OR' for a in arcs):
            errors.append(link_error)
        return None, errors
    start, end = kinds.index('start'), kinds.index('end')
    outgoing = [set() for _ in kinds]
    required = [set() for _ in kinds]
    alternatives = set()
    for u, v, kind in arcs:
        outgoing[u].add(v)
        if kind == 'AND':
            required[u].add(v)
        else:
            alternatives.add((u, v))
    indegree = [0] * n
    for children in outgoing:
        for v in children:
            indegree[v] += 1
    roots = [u for u in range(n) if indegree[u] == 0]
    sinks = [u for u in range(n) if not outgoing[u]]
    order = roots.copy()
    for u in order:
        for v in sorted(outgoing[u]):
            indegree[v] -= 1
            if indegree[v] == 0:
                order.append(v)
    if roots != [start] or sinks != [end] or len(order) != n:
        return None, [dag_error] + ([link_error] if alternatives or groups or not _sequence(groups) else [])
    if not _sequence(groups):
        return None, [link_error]
    # A merge is the first vertex that every continuation of every alternative visits.
    unavoidable = [set() for _ in kinds]
    for u in reversed(order):
        unavoidable[u].add(u)
        if outgoing[u]:
            unavoidable[u].update(set.intersection(*(unavoidable[v] for v in outgoing[u])))
    decisions = []
    grouped = set()
    for group in groups:
        if not isinstance(group, dict):
            return None, [link_error]
        split, join, first = group.get('split'), group.get('join'), group.get('first_arcs')
        if not (_index(split, n) and _index(join, n) and _sequence(first) and len(first) >= 2):
            return None, [link_error]
        branches = []
        for edge in first:
            if not (_sequence(edge) and len(edge) == 2 and _index(edge[0], n) and _index(edge[1], n)):
                return None, [link_error]
            u, v = edge
            if u != split or (u, v) not in alternatives or (u, v) in grouped or v in required[u]:
                return None, [link_error]
            grouped.add((u, v))
            branches.append((u, v))
        common = set.intersection(*(unavoidable[v] for u, v in branches))
        if next((u for u in order if u in common), None) != join:
            return None, [link_error]
        decisions.append(branches)
    if grouped != alternatives:
        return None, [link_error]
    plans = {}
    all_edges = [(u, v) for u in order for v in sorted(outgoing[u])]
    order_fields = _open_pairs(order, all_edges, kinds)
    for choices in itertools.product(*decisions):
        reached = {start}
        active_edges = []
        chosen = {}
        for u, v in choices:
            chosen.setdefault(u, set()).add(v)
        for u in order:
            if u in reached:
                for v in sorted(required[u].union(chosen.get(u, ()))):
                    reached.add(v)
                    active_edges.append((u, v))
        members = frozenset(reached)
        views = plans.setdefault(members, [])
        edges = tuple(active_edges)
        if any(view[0] == edges for view in views):
            continue
        open_pairs = _open_pairs([u for u in order if u in reached], edges, kinds)
        views.append((edges, open_pairs))
        order_fields.update(open_pairs)
    return (plans, sorted(order_fields)), []


def _members(row, size):
    if not _sequence(row) or not all(_index(j, size) for j in row):
        return None
    members = frozenset(row)
    return members if len(members) == len(row) else None


def check_objects(data):
    errors = []
    n, m = data.get('num_jobs'), data.get('num_machines')
    if type(n) is not int or n < 0:
        return ['Job membership cannot be checked without a valid job count.']
    fields = ('process_graphs', 'combinations', 'operations')
    size = max([n] + [len(data[f]) for f in fields if _sequence(data.get(f))])
    for i in range(size):
        kinds = _types(data, i)
        result, graph_errors = _graph(data, i)
        errors.extend(graph_errors)
        job = _job_field(data, 'jobs', i)
        belongs = (i < n and isinstance(job, dict) and type(job.get('id')) is int and job['id'] == i)
        if i >= n and not graph_errors:
            errors.append(f'Job graph {i} is outside the declared job set.')
        endpoints_ok = kinds.count('start') == kinds.count('end') == 1
        for j, kind in enumerate(kinds):
            times = _times(data, i, j)
            if kind in ('start', 'end'):
                endpoints_ok = (endpoints_ok and times is not None and len(times) == m
                                and all(_equal(t, 0) for t in times.values()))
            elif kind == 'processing':
                row = data['operations'][i][j]
                shared = job.get('machine_ids') if isinstance(job, dict) else None
                if not (belongs and _index(row.get('id'), len(kinds)) and row['id'] == j
                        and _sequence(shared) and times and all(k in shared and t > 0 for k, t in times.items())):
                    errors.append(f'Processing operation ({i}, {j}) must belong to its job and have an eligible machine set with a positive duration for every member.')
            elif kind != 'auxiliary':
                errors.append(f'Operation ({i}, {j}) has no identifiable operation type.')
        if not endpoints_ok:
            errors.append(f'Job graph {i} must give its start and end zero duration on every machine.')
        catalog = _job_field(data, 'combinations', i)
        if not _sequence(catalog):
            errors.append(f'Job {i} has no readable combination family.')
            continue
        for h, row in enumerate(catalog):
            if i >= n or result is None or _members(row, len(kinds)) not in result[0]:
                errors.append(f'Combination ({i}, {h}) must contain exactly the nodes reached by one consistent set of OR decisions and all required arcs.')
    return errors


def _context(data):
    n, m = data.get('num_jobs'), data.get('num_machines')
    if type(n) is not int or type(m) is not int or min(n, m) < 0:
        return [], ['The numbers of jobs and machines must be available.']
    jobs = []
    for i in range(n):
        graph, errors = _graph(data, i)
        if errors:
            return [], errors
        kinds = _types(data, i)
        catalog = _job_field(data, 'combinations', i)
        if not _sequence(catalog):
            return [], [f'Job {i} has no combination index mapping.']
        plans = [_members(row, len(kinds)) for row in catalog]
        times = [_times(data, i, j) for j in range(len(kinds))]
        jobs.append({'kinds': kinds, 'plans': plans, 'views': graph[0], 'orders': graph[1], 'times': times})
    return jobs, []


def _domain(name, key, jobs):
    i = key[0]
    if not _index(i, len(jobs)):
        return False
    job = jobs[i]
    if name in ('selected_combination', 'completion_time', 'machine_assignment'):
        h = key[1]
        if not _index(h, len(job['plans'])):
            return False
        if name == 'selected_combination':
            return True
        j = key[2]
        if job['plans'][h] is None or j not in job['plans'][h]:
            return False
        if name == 'machine_assignment':
            return job['times'][j] is not None and key[3] in job['times'][j]
        return True
    j = key[1]
    if not _index(j, len(job['kinds'])) or job['kinds'][j] != 'processing':
        return False
    if name == 'within_job_order':
        q = key[2]
        return j < q and _index(q, len(job['kinds'])) and job['kinds'][q] == 'processing'
    r, q = key[2:]
    return i < r and _index(r, len(jobs)) and _index(q, len(jobs[r]['kinds'])) and jobs[r]['kinds'][q] == 'processing'


def _records(solution, name, width, jobs, errors):
    table = {}
    rows = solution.get(name)
    if not _sequence(rows):
        errors.setdefault(name, f'{name} must be a list of records.')
        return table
    for pos, row in enumerate(rows):
        if not _sequence(row) or len(row) != width or not all(type(x) is int for x in row[:-1]):
            errors.setdefault(name, f'{name} record {pos} has invalid indices or length.')
            continue
        key, value = tuple(row[:-1]), row[-1]
        if not _domain(name, key, jobs) or key in table:
            errors.setdefault(name, f'{name} record {key} has an ineligible, unknown, or repeated index.')
            continue
        if not _number(value):
            errors.setdefault(name, f'{name} record {key} needs a finite value.')
            continue
        if name != 'completion_time' and not (_equal(value, 0) or _equal(value, 1)):
            errors.setdefault(name, f'{name} record {key} must be binary.')
        table[key] = value
    return table


def _view_errors(i, view, intervals, orders):
    errors = {}
    edges, open_pairs = view
    for u, v in edges:
        if u in intervals and v in intervals and not _le(intervals[u][1], intervals[v][0]):
            errors.setdefault('precedence', f'Job {i} starts node {v} before prerequisite {u} finishes.')
    for j, q in open_pairs:
        if j not in intervals or q not in intervals:
            continue
        bit = orders.get((i, j, q))
        if bit is None:
            errors.setdefault('job order', f'Job {i} needs an order decision for operations {j} and {q}.')
        else:
            first, second = (j, q) if bit > 0.5 else (q, j)
            if not _le(intervals[first][1], intervals[second][0]):
                errors.setdefault('job order', f'Job {i} does not follow its order decision for {first} before {second}.')
    return errors


def _check(jobs, solution):
    if not isinstance(solution, dict):
        return ['The solution must be a record containing the schedule fields.']
    errors = {}
    y = _records(solution, 'selected_combination', 3, jobs, errors)
    x = _records(solution, 'machine_assignment', 5, jobs, errors)
    c = _records(solution, 'completion_time', 4, jobs, errors)
    z = _records(solution, 'within_job_order', 4, jobs, errors)
    w = _records(solution, 'machine_order', 5, jobs, errors)
    span = solution.get('makespan')
    if not _number(span) or not _le(0, span):
        errors['span'] = 'The makespan must be finite and nonnegative.'
    loads = {}
    for i, job in enumerate(jobs):
        plans = job['plans']
        bits = [y.get((i, h)) for h in range(len(plans))]
        if (None in bits or not _equal(sum(bits), 1) or sum(b > 0.5 for b in bits) != 1):
            errors.setdefault('selection', f'Job {i} must select exactly one combination.')
        for h, members in enumerate(plans):
            selected = bits[h] is not None and bits[h] > 0.5
            if selected and members not in job['views']:
                errors.setdefault('route', f'Selected combination ({i}, {h}) does not implement exactly one alternative at each reached OR decision together with all required nodes.')
            if members is None:
                if selected:
                    errors.setdefault('members', f'Selected combination ({i}, {h}) has invalid member identifiers.')
                continue
            intervals = {}
            processing = []
            for j in sorted(members):
                key = (i, h, j)
                end = c.get(key)
                if end is None or not _le(0, end):
                    errors.setdefault('completion', f'Copy {key} requires a nonnegative completion time.')
                if end is not None and _number(span) and not _le(end, span):
                    errors.setdefault('span', f'The makespan must cover completion of copy {key}.')
                if not selected and end is not None and not _equal(end, 0):
                    errors.setdefault('inactive time', f'Inactive copy {key} must finish at zero.')
                times = job['times'][j]
                if not times:
                    errors.setdefault('eligibility', f'Copy {key} lacks usable machine and duration data.')
                    continue
                assignment = [x.get(key + (k,)) for k in times]
                machines = [k for k, b in zip(times, assignment) if b is not None and b > 0.5]
                if (None in assignment or len(machines) != int(selected)
                        or not _equal(sum(assignment), int(selected))):
                    errors.setdefault(('assignment', selected), f'Copy {key} requires {int(selected)} eligible machine assignments.')
                if not selected or len(machines) != 1 or end is None:
                    continue
                k = machines[0]
                duration = times[k]
                is_processing = job['kinds'][j] == 'processing'
                if (is_processing and duration <= 0) or (not is_processing and not _equal(duration, 0)):
                    errors.setdefault('duration', f'Copy {key} has an invalid duration on machine {k}.')
                    continue
                start = end - duration
                if not _le(duration, end):
                    errors.setdefault('start', f'Copy {key} starts before time zero on machine {k}.')
                intervals[j] = (start, end)
                if is_processing:
                    processing.append(j)
                    loads.setdefault(k, []).append((i, j, start, end))
            if selected and members in job['views']:
                candidates = (_view_errors(i, view, intervals, z) for view in job['views'][members])
                for label, message in min(candidates, key=len).items():
                    errors.setdefault(label, message)
            for j, q in itertools.combinations(processing, 2):
                a, b = intervals[j], intervals[q]
                if not (_le(a[1], b[0]) or _le(b[1], a[0])):
                    errors.setdefault('job capacity', f'Job {i} runs operations {j} and {q} simultaneously.')
    for k, operations in loads.items():
        for a, b in itertools.combinations(operations, 2):
            i, j, sa, ea = a
            r, q, sb, eb = b
            if not (_le(ea, sb) or _le(eb, sa)):
                errors.setdefault('machine capacity', f'Machine {k} has overlapping operations ({i}, {j}) and ({r}, {q}).')
            if i == r:
                continue
            bit = w.get((i, j, r, q))
            if bit is None or not (_le(ea, sb) if bit > 0.5 else _le(eb, sa)):
                errors.setdefault('machine order', f'Machine {k} needs a consistent order decision for ({i}, {j}) and ({r}, {q}).')
    return list(errors.values())


def check_solution(data, solution):
    jobs, errors = _context(data)
    return errors or _check(jobs, solution)


def solution_objective(data, solution):
    selected = {(i, h) for i, h, bit in solution['selected_combination'] if bit > 0.5}
    latest = max((t for i, h, j, t in solution['completion_time'] if (i, h) in selected), default=0.0)
    return float(max(0.0, latest))


def _draw(jobs, rng, offset):
    result = {field: [] for field in ('selected_combination', 'machine_assignment', 'completion_time', 'within_job_order', 'machine_order')}
    selected = []
    ready = []
    following, remaining, earliest = {}, {}, {}
    for i, job in enumerate(jobs):
        options = [h for h, members in enumerate(job['plans']) if members in job['views']]
        if not options:
            return None
        h = rng.choice(options)
        members = job['plans'][h]
        edges, open_pairs = rng.choice(job['views'][members])
        selected.append((h, open_pairs))
        for j in sorted(members):
            following[i, j] = []
            remaining[i, j] = 0
            earliest[i, j] = offset
        for u, v in edges:
            following[i, u].append((i, v))
            remaining[i, v] += 1
        ready.extend((i, j) for j in sorted(members) if remaining[i, j] == 0)
    job_free, machine_free = {}, {}
    finish, machine, position = {}, {}, {}
    while ready:
        index = rng.randrange(len(ready))
        ready[index], ready[-1] = ready[-1], ready[index]
        key = ready.pop()
        i, j = key
        times = jobs[i]['times'][j]
        if not times:
            return None
        k = rng.choice(sorted(times))
        start = earliest[key]
        if jobs[i]['kinds'][j] == 'processing':
            start = max(start, job_free.get(i, 0), machine_free.get(k, 0))
            job_free[i] = machine_free[k] = start + times[k]
        finish[key] = start + times[k]
        machine[key] = k
        position[key] = len(position)
        for child in following[key]:
            earliest[child] = max(earliest[child], finish[key])
            remaining[child] -= 1
            if remaining[child] == 0:
                ready.append(child)
    processing = []
    for i, job in enumerate(jobs):
        chosen, open_pairs = selected[i]
        processing.append([j for j, kind in enumerate(job['kinds']) if kind == 'processing'])
        for h, members in enumerate(job['plans']):
            active = h == chosen
            result['selected_combination'].append([i, h, int(active)])
            if members is None:
                continue
            for j in sorted(members):
                result['completion_time'].append([i, h, j, finish[i, j] if active else 0])
                for k in job['times'][j] or ():
                    result['machine_assignment'].append([i, h, j, k, int(active and machine[i, j] == k)])
        for j, q in job['orders']:
            first = (j, q) in open_pairs and position[i, j] < position[i, q]
            result['within_job_order'].append([i, j, q, int(first)])
    for i, r in itertools.combinations(range(len(jobs)), 2):
        for j, q in itertools.product(processing[i], processing[r]):
            a, b = (i, j), (r, q)
            first = a in machine and b in machine and machine[a] == machine[b] and position[a] < position[b]
            result['machine_order'].append([i, j, r, q, int(first)])
    result['makespan'] = float(max(finish.values(), default=0))
    return result


def random_solutions(data, seed, count):
    jobs, errors = _context(data)
    if count <= 0 or errors:
        return []
    rng = random.Random(seed)
    results = []
    for index in range(count):
        offset = 0.0 if index == 0 else rng.random()
        solution = _draw(jobs, rng, offset)
        if solution is None:
            break
        if not _check(jobs, solution) and solution not in results:
            results.append(solution)
    return results
