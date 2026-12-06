import itertools
import math
import random
import pyscipopt


parameter_schema = [
    {'name': 'num_jobs', 'type': 'integer', 'default': 2, 'minimum': 2, 'maximum': 20, 'role': 'size'},
    {'name': 'num_machines', 'type': 'integer', 'default': 3, 'minimum': 1, 'maximum': 25, 'role': 'size'},
    {'name': 'ope_num', 'type': 'integer', 'default': 10, 'minimum': 4, 'maximum': 20, 'role': 'other'},
    {'name': 'randomize_opes', 'type': 'boolean', 'default': False, 'minimum': False, 'maximum': True, 'role': 'data'}
]

DATA_FIELDS = {
    'num_jobs': 'Number of jobs in the shop.',
    'num_machines': 'Number of shared machines, numbered from zero.',
    'jobs': 'Job records in instance order with id, shared machine_ids, and mean and jitter lists in local node order, both in time units and zero at structural nodes.',
    'ope_num': 'Initial internal processing-node count by job, before adding endpoints and branches.',
    'main_path_layer_sizes': 'Initial internal node counts by job and successive DAG layer. IDs start at 1 and run consecutively through the layers.',
    'main_path_edges': 'Initial arcs by job, each [predecessor, successor] in local node IDs, including start and end connections.',
    'or_insertion_edges': 'Original [split, join] arc replaced by each OR insertion, by job and insertion.',
    'or_paths': 'New processing-node IDs in chain order before AND expansion, by job, insertion and alternative.',
    'and_paths': 'By job, insertion and alternative, a list of expanded edge records with edge [u,v] and paths of required processing-node IDs in chain order.',
    'auxiliary_join_nodes': 'Sorted local IDs of zero-duration auxiliary merges by job.',
    'total_ope_range': 'Inclusive lower and upper bounds on final nodes per job, including structural nodes.',
    'time_range': 'Inclusive lower and upper bounds on the integer mean duration of a processing node, in time units.',
    'time_bias': 'Inclusive lower and upper bounds on the integer jitter magnitude of a processing node, in time units.',
    'operations': 'Records by job and local node ID, giving id and type (processing, start, end or auxiliary).',
    'process_graphs': 'Graphs by job with arcs [predecessor,successor,kind] and or_groups recording split, first_arcs by alternative and matching join. AND denotes a required outgoing arc of a reached node.',
    'combinations': 'All distinct admissible node sets by job and plan, each a sorted list of local IDs including reached structural nodes.',
    'candidate_machines': 'Sorted eligible machine IDs by job and local node. Structural nodes admit every machine.',
    'processing_times': 'Durations in time units by job, local node and position in its candidate_machines list, zero for structural nodes.'
}

SOLUTION_FIELDS = {
    'selected_combination': 'Records [i,h,bit] indicating the selected process plan h for job i.',
    'machine_assignment': 'Records [i,h,j,k,bit] indicating assignment of plan member j to eligible machine k, including structural members and inactive copies.',
    'completion_time': 'Records [i,h,j,time] giving member completion in shop time units, zero for inactive plan copies.',
    'within_job_order': 'Records [i,j,q,bit] with j<q. One puts j first and zero puts q first when their order is open in the selected plan. Other bits are free.',
    'machine_order': 'Records [i,j,r,q,bit] with i<r. One puts (i,j) first and zero puts (r,q) first when both use the same machine. Other bits are free.',
    'makespan': 'Scalar shop time covering all selected completions, equal to the latest completion at optimum.'
}

_FIELDS = {'Y': 'selected_combination', 'X': 'machine_assignment', 'C': 'completion_time', 'Z': 'within_job_order', 'W': 'machine_order'}


def _name(prefix, *indices):
    return '_'.join([prefix] + [str(x) for x in indices])


def _weighted(rng, weights):
    ticket = rng.randrange(sum(weights))
    for i, weight in enumerate(weights):
        if ticket < weight:
            return i
        ticket -= weight


def _skeleton(rng, n):
    count = math.isqrt(n)
    sizes = [max(0, math.ceil(rng.gauss(n / count, 1))) for _ in range(count)]
    difference = n - sum(sizes)
    for _ in range(max(0, difference)):
        sizes[rng.randrange(count)] += 1
    for _ in range(max(0, -difference)):
        sizes[rng.choice([t for t in range(count) if sizes[t] > 1])] -= 1
    layers = []
    first = 1
    for size in sizes:
        layers.append(list(range(first, first + size)))
        first += size
    edges = []
    for layer, following in zip(layers, layers[1:]):
        if following:
            for u in layer:
                degree = min(rng.randint(1, 2), len(following))
                edges.extend([u, v] for v in rng.sample(following, degree))
    heads = {v for u, v in edges}
    tails = {u for u, v in edges}
    for j in range(1, n + 1):
        if j not in heads:
            edges.append([0, j])
        if j not in tails:
            edges.append([j, n + 1])
    return sizes, sorted(edges)


def _expansions(rng, count, budget):
    # One interior edge has 180 units of probability mass across all outcomes.
    options = [[]]
    mass = [126]
    for roads, weight in [(2, 3), (3, 1)]:
        for lengths in itertools.product(range(1, 4), repeat=roads):
            options.append(list(lengths))
            mass.append(weight)
    costs = [sum(lengths) for lengths in options]
    by_cost = [0] * 10
    for cost, weight in zip(costs, mass):
        by_cost[cost] += weight
    # ways[t][b] counts weighted outcomes of t remaining edges consuming at most b nodes.
    ways = [[1] * (budget + 1)]
    for _ in range(count):
        previous = ways[-1]
        ways.append([sum(w * previous[b - c] for c, w in enumerate(by_cost) if c <= b) for b in range(budget + 1)])
    result = []
    for left in range(count - 1, -1, -1):
        weights = [w * ways[left][budget - c] if c <= budget else 0 for c, w in zip(costs, mass)]
        index = _weighted(rng, weights)
        result.append(options[index])
        budget -= costs[index]
    return result


def _plans(graph, count):
    groups = graph['or_groups']
    mandatory = [[] for _ in range(count)]
    for u, v, kind in graph['arcs']:
        if kind == 'AND':
            mandatory[u].append(v)
    plans = []
    for choices in itertools.product(*(g['first_arcs'] for g in groups)):
        outgoing = [row.copy() for row in mandatory]
        for u, v in choices:
            outgoing[u].append(v)
        seen = {0}
        stack = [0]
        while stack:
            for v in outgoing[stack.pop()]:
                if v not in seen:
                    seen.add(v)
                    stack.append(v)
        members = sorted(seen)
        if members not in plans:
            plans.append(members)
    return sorted(plans)


def _job(rng, n, m, limits, mean_range, bias_range):
    sizes, main = _skeleton(rng, n)
    available = main.copy()
    sites = []
    for _ in range(3):
        edge = rng.choice(available)
        sites.append(edge)
        available = [e for e in available if e[0] != edge[0]]
    arcs = [[u, v, 'AND'] for u, v in main if [u, v] not in sites]
    types = ['start'] + ['processing'] * n + ['end']
    groups, alternatives, auxiliary = [], [], []
    for split, original_join in sites:
        join = original_join
        if sum(v == original_join for u, v in main) > 1:
            join = len(types)
            types.append('auxiliary')
            auxiliary.append(join)
            arcs.append([join, original_join, 'AND'])
        branches, first_arcs = [], []
        for _ in range(rng.randint(2, 3)):
            length = rng.randint(1, 3)
            chain = list(range(len(types), len(types) + length))
            types.extend(['processing'] * length)
            branches.append(chain)
            first_arcs.append([split, chain[0]])
            arcs.append([split, chain[0], 'OR'])
            arcs.extend([u, v, 'AND'] for u, v in zip(chain, chain[1:] + [join]))
        groups.append({'split': split, 'join': join, 'first_arcs': first_arcs})
        alternatives.append(branches)
    interiors = sum(len(chain) - 1 for branches in alternatives for chain in branches)
    expansions = iter(_expansions(rng, interiors, limits[1] - len(types)))
    required = []
    for branches in alternatives:
        branch_records = []
        for chain in branches:
            records = []
            for u, v in zip(chain, chain[1:]):
                paths = []
                for length in next(expansions):
                    path = list(range(len(types), len(types) + length))
                    types.extend(['processing'] * length)
                    arcs.extend([a, b, 'AND'] for a, b in zip([u] + path, path + [v]))
                    paths.append(path)
                if paths:
                    records.append({'edge': [u, v], 'paths': paths})
            branch_records.append(records)
        required.append(branch_records)
    machines = list(range(m))
    weights = [math.comb(m, k) for k in range(1, m + 1)]
    means, jitters, candidates, durations = [], [], [], []
    for kind in types:
        if kind == 'processing':
            eligible = sorted(rng.sample(machines, 1 + _weighted(rng, weights)))
            mean = rng.randint(*mean_range)
            jitter = rng.randint(*bias_range)
            times = [rng.randint(mean - jitter, mean + jitter) for _ in eligible]
        else:
            eligible = machines.copy()
            mean = jitter = 0
            times = [0] * m
        means.append(mean)
        jitters.append(jitter)
        candidates.append(eligible)
        durations.append(times)
    graph = {'arcs': sorted(arcs), 'or_groups': groups}
    return {'jobs': {'machine_ids': machines, 'mean': means, 'jitter': jitters}, 'ope_num': n,
            'main_path_layer_sizes': sizes, 'main_path_edges': main, 'or_insertion_edges': sites,
            'or_paths': alternatives, 'and_paths': required, 'auxiliary_join_nodes': auxiliary,
            'operations': [{'id': j, 'type': kind} for j, kind in enumerate(types)],
            'process_graphs': graph, 'combinations': _plans(graph, len(types)),
            'candidate_machines': candidates, 'processing_times': durations}


def _view(members, arcs, operations):
    present = set(members)
    # Each OR first arc enters a private branch node, so membership identifies its active arc.
    edges = [[u, v] for u, v, kind in arcs if u in present and v in present]
    following = [[] for _ in operations]
    degree = [0] * len(operations)
    for u, v in edges:
        following[u].append(v)
        degree[v] += 1
    order = [j for j in members if degree[j] == 0]
    for u in order:
        for v in following[u]:
            degree[v] -= 1
            if degree[v] == 0:
                order.append(v)
    descendants = [0] * len(operations)
    for u in reversed(order):
        for v in following[u]:
            descendants[u] |= (1 << v) | descendants[v]
    processing = [j for j in members if operations[j]['type'] == 'processing']
    pairs = [(j, q) for j, q in itertools.combinations(processing, 2)
             if not ((descendants[j] >> q) & 1 or (descendants[q] >> j) & 1)]
    return order, edges, pairs


def _views(data, i):
    ops = data['operations'][i]
    arcs = data['process_graphs'][i]['arcs']
    views = [_view(plan, arcs, ops) for plan in data['combinations'][i]]
    pairs = set(_view(range(len(ops)), arcs, ops)[2])
    for order, edges, open_pairs in views:
        pairs.update(open_pairs)
    return views, sorted(pairs)


def _cross_pairs(data):
    processing = [[op['id'] for op in job if op['type'] == 'processing'] for job in data['operations']]
    for i, r in itertools.combinations(range(data['num_jobs']), 2):
        for j in processing[i]:
            for q in processing[r]:
                yield i, j, r, q


def _witness(data, rng):
    values = {}
    assigned = []
    clock = 0
    for i, plans in enumerate(data['combinations']):
        views, pairs = _views(data, i)
        selected = rng.randrange(len(plans))
        order, edges, open_pairs = views[selected]
        eligible = data['candidate_machines'][i]
        machine = [-1] * len(eligible)
        finish = [0] * len(eligible)
        position = [-1] * len(eligible)
        for pos, j in enumerate(order):
            kpos = rng.randrange(len(eligible[j]))
            machine[j] = eligible[j][kpos]
            clock += data['processing_times'][i][j][kpos]
            finish[j] = clock
            position[j] = pos
        assigned.append(machine)
        for h, members in enumerate(plans):
            active = h == selected
            values[_name('Y', i, h)] = int(active)
            for j in members:
                values[_name('C', i, h, j)] = finish[j] if active else 0
                for k in eligible[j]:
                    values[_name('X', i, h, j, k)] = int(active and machine[j] == k)
        effective = set(open_pairs)
        for j, q in pairs:
            values[_name('Z', i, j, q)] = int((j, q) in effective and position[j] < position[q])
    for i, j, r, q in _cross_pairs(data):
        k = assigned[i][j]
        values[_name('W', i, j, r, q)] = int(k >= 0 and k == assigned[r][q])
    values['T'] = clock
    return values


def generate_data(seed: int, profile: dict) -> dict:
    rng = random.Random(seed)
    count = int(profile['num_jobs'])
    machines = int(profile['num_machines'])
    base = int(profile['ope_num'])
    randomized = profile['randomize_opes']
    data = {'num_jobs': count, 'num_machines': machines, 'total_ope_range': [10, 100],
            'time_range': [100, 500], 'time_bias': [3, 5]}
    jobs = [_job(rng, rng.randint(4, 20) if randomized else base, machines,
                 data['total_ope_range'], data['time_range'], data['time_bias']) for _ in range(count)]
    rng.shuffle(jobs)
    for i, job in enumerate(jobs):
        job['jobs']['id'] = i
        for key, value in job.items():
            data.setdefault(key, []).append(value)
    data['feasibility_witness'] = _witness(data, rng)
    return data


def _aggregate(model, family, indices, copies, upper):
    value = model.addVar(name=_name(family, *indices), vtype='C', lb=0, ub=upper)
    model.addCons(value == pyscipopt.quicksum(copies), name=_name('link' + family, *indices))
    return value


def _job_model(model, data, i, horizon, span):
    ops = data['operations'][i]
    eligible = data['candidate_machines'][i]
    times = data['processing_times'][i]
    views, pairs = _views(data, i)
    z = {(j, q): model.addVar(name=_name('Z', i, j, q), vtype='B') for j, q in pairs}
    y = [model.addVar(name=_name('Y', i, h), vtype='B') for h in range(len(views))]
    model.addCons(pyscipopt.quicksum(y) == 1, name=_name('choose', i))
    finishes = [[] for _ in ops]
    starts = [[] for _ in ops]
    assignments = [{k: [] for k in row} for row in eligible]
    for h, (order, edges, open_pairs) in enumerate(views):
        finish, start = {}, {}
        for j in order:
            indices = [i, h, j]
            c = model.addVar(name=_name('C', *indices), vtype='C', lb=0, ub=horizon)
            x = [model.addVar(name=_name('X', *indices, k), vtype='B') for k in eligible[j]]
            model.addCons(pyscipopt.quicksum(x) == y[h], name=_name('assign', *indices))
            model.addCons(c <= horizon * y[h], name=_name('activate', *indices))
            model.addCons(span >= c, name=_name('span', *indices))
            finish[j] = c
            if ops[j]['type'] == 'processing':
                start[j] = c - pyscipopt.quicksum([p * v for p, v in zip(times[j], x)])
                model.addCons(start[j] >= 0, name=_name('release', *indices))
                finishes[j].append(c)
                starts[j].append(start[j])
                for k, v in zip(eligible[j], x):
                    assignments[j][k].append(v)
            else:
                start[j] = c
        for j, q in edges:
            model.addCons(start[q] >= finish[j], name=_name('precedence', i, h, j, q))
        for j, q in open_pairs:
            bit = z[j, q]
            model.addCons(start[q] >= finish[j] - horizon * (1 - bit), name=_name('joborder', i, h, j, q, 0))
            model.addCons(start[j] >= finish[q] - horizon * bit, name=_name('joborder', i, h, j, q, 1))
    physical = {}
    for j, op in enumerate(ops):
        if op['type'] == 'processing':
            f = _aggregate(model, 'F', [i, j], finishes[j], horizon)
            b = _aggregate(model, 'B', [i, j], starts[j], horizon)
            a = {k: _aggregate(model, 'A', [i, j, k], assignments[j][k], 1) for k in eligible[j]}
            physical[j] = (f, b, a)
    return physical


def build_model(data: dict) -> pyscipopt.Model:
    times = data['processing_times']
    horizon = sum(max(sum(max(times[i][j]) for j in members) for members in plans)
                  for i, plans in enumerate(data['combinations']))
    model = pyscipopt.Model('IPPS')
    span = model.addVar(name='T', vtype='C', lb=0, ub=horizon)
    physical = [_job_model(model, data, i, horizon, span) for i in range(data['num_jobs'])]
    for i, j, r, q in _cross_pairs(data):
        indices = [i, j, r, q]
        w = model.addVar(name=_name('W', *indices), vtype='B')
        f1, b1, a1 = physical[i][j]
        f2, b2, a2 = physical[r][q]
        for k in a1:
            if k in a2:
                unused = 2 - a1[k] - a2[k]
                model.addCons(b2 >= f1 - horizon * (unused + 1 - w), name=_name('machineorder', *indices, k, 0))
                model.addCons(b1 >= f2 - horizon * (unused + w), name=_name('machineorder', *indices, k, 1))
    model.setObjective(span, 'minimize')
    return model


def solution_from_model(data, values) -> dict:
    solution = {field: [] for field in _FIELDS.values()}
    for name, value in values.items():
        family, *parts = name.split('_')
        if family in _FIELDS:
            indices = [int(s) for s in parts]
            number = float(value) if family == 'C' else int(round(value))
            solution[_FIELDS[family]].append(indices + [number])
    for records in solution.values():
        records.sort()
    solution['makespan'] = float(values['T'])
    return solution


def model_from_solution(data, solution) -> dict:
    values = {'T': solution['makespan']}
    for family, field in _FIELDS.items():
        for record in solution[field]:
            indices, value = record[:-1], record[-1]
            if family == 'Z' and indices[1] > indices[2]:
                indices = [indices[0], indices[2], indices[1]]
                value = 1 - value
            elif family == 'W' and indices[0] > indices[2]:
                indices = indices[2:] + indices[:2]
                value = 1 - value
            values[_name(family, *indices)] = value
    return values
