import math
import random
import pyscipopt


parameter_schema = [
    {'name': 'line_pairs', 'type': 'integer', 'default': 11, 'minimum': 2, 'maximum': 132, 'role': 'size', 'description': 'Number of bidirectional railway services.'},
    {'name': 'connection_margin', 'type': 'integer', 'default': 12, 'minimum': 0, 'maximum': 59, 'role': 'difficulty', 'description': 'Additional minutes allowed above the reference wait on each designated passenger connection.'}
]

DATA_FIELDS = {
    'period': 'Common repeat time of all directed services, in minutes.',
    'stations': 'By station ID, the station role and the platform walking minimum in minutes.',
    'tracks': 'By physical track ID, endpoint station IDs in west-to-east order, single or double track status, fixed running minutes and signaling headway in minutes.',
    'lines': 'By line ID, bidirectional service ID, direction (0 eastbound, 1 westbound), H platform group, train type, cost per vehicle-minute, station and track IDs in travel order, through passengers and arrival/departure event IDs by stop (-1 for absent events), and synchronization partner line and station IDs (-1 for unpaired lines).',
    'events': 'By event ID, directed line ID, zero-based stop position in travel order, station ID, arrival or departure kind, and synthetic reference phase in minutes within the period.',
    'activities': 'By activity ID, tail and head event IDs in elapsed-time order and activity kind. Changes give passenger volume and priority status. Safety activities give the ordered physical track IDs and the two directed line IDs in tail/head order.',
    'lower_bounds': 'By activity ID, inclusive minimum elapsed time in minutes.',
    'upper_bounds': 'By activity ID, inclusive maximum elapsed time in minutes.',
    'cost_coefficients': 'By activity ID, combined passenger and vehicle waiting cost per elapsed minute.',
    'change_activities': 'Original activity IDs of passenger transfers, in activity order.',
    'turnover_activities': 'Original activity IDs of compatible vehicle continuations, in activity order.',
    'safety_arcs': 'Original activity IDs of same-direction headways and opposing single-track clearances, in activity order.'
}

SOLUTION_FIELDS = {
    'event_times': 'By original event ID, the real arrival or departure phase in minutes in the half-open interval [0, period).',
    'activity_durations': 'By original activity ID, the real elapsed minutes equal to the minimum plus the residue of head phase minus tail phase minus minimum modulo the period.'
}


def _station(d, rng, role):
    stations = d['stations']
    stations.append({'role': role, 'walking_minutes': rng.randint(3, 6)})
    return len(stations) - 1


def _track(d, west, east, minutes, status='double'):
    tracks = d['tracks']
    tracks.append({'endpoints': [west, east], 'status': status, 'minutes': minutes, 'headway': 3})
    return len(tracks) - 1


def _volume(rng):
    if rng.randrange(2):
        return rng.choice([250, 500, 520, 650, 1001])
    return rng.randint(227, 1001)


def _event(d, line, pos, station, kind, minute):
    events = d['events']
    events.append({'line': line, 'stop': pos, 'station': station, 'kind': kind, 'reference_phase': minute % d['period']})
    return len(events) - 1


def _activity(d, tail, head, kind, lower, upper, cost=0, **details):
    a = len(d['activities'])
    d['activities'].append({'tail': tail, 'head': head, 'kind': kind, **details})
    d['lower_bounds'].append(lower)
    d['upper_bounds'].append(upper)
    d['cost_coefficients'].append(cost)
    if kind == 'change':
        d['change_activities'].append(a)
    elif kind == 'turnover':
        d['turnover_activities'].append(a)
    elif kind in ('headway', 'clearance'):
        d['safety_arcs'].append(a)


def _line(d, rng, service, direction, route, links, dwell, west_phase, train_type, paired):
    line_id = len(d['lines'])
    sync_station = route[8 if direction else 3] if paired else -1
    minute = west_phase
    if direction:
        # Back out the origin phase from departure at K, the penultimate stop.
        minute += 15 - sum(d['tracks'][t]['minutes'] for t in links[1:]) - sum(dwell)
        route, links, dwell = route[::-1], links[::-1], dwell[::-1]
    size = len(route)
    arrivals = [-1] * size
    departures = [-1] * size
    loads = [0] * size
    value = 1000 + train_type
    for pos, station in enumerate(route):
        if pos:
            run = d['tracks'][links[pos - 1]]['minutes']
            minute += run
            arrivals[pos] = _event(d, line_id, pos, station, 'arrival', minute)
            _activity(d, departures[pos - 1], arrivals[pos], 'run', run, run)
        if pos < size - 1:
            minute += dwell[pos]
            departures[pos] = _event(d, line_id, pos, station, 'departure', minute)
            if pos:
                loads[pos] = _volume(rng)
                lo = hi = dwell[pos]
                if d['stations'][station]['role'] in ('P', 'H'):
                    lo, hi = 2, 2 + rng.randint(2, 4)
                _activity(d, arrivals[pos], departures[pos], 'stop', lo, hi, loads[pos] + value)
    d['lines'].append({'service': service, 'direction': direction, 'platform_group': service // 2,
                       'train_type': train_type, 'vehicle_minute_value': value, 'stations': route,
                       'tracks': links, 'through_load': loads, 'arrivals': arrivals, 'departures': departures,
                       'sync_partner': 2 * (service ^ 1) + direction if paired else -1, 'sync_station': sync_station})


def _group(d, rng, hub, group, count, shared_east):
    west = _station(d, rng, 'west_terminal')
    junction = _station(d, rng, 'K')
    trunk = [hub] + [_station(d, rng, 'local') for _ in range(4)] + [_station(d, rng, 'F')]
    minutes = [rng.randint(3, 8) for _ in range(10)]
    single = _track(d, west, junction, minutes[0], 'single')
    common = [_track(d, trunk[k], trunk[k + 1], minutes[3 + k]) for k in range(5)]
    templates = []
    for direction in range(2):
        templates.append([0] + [rng.randint(2, 4) if k in (2, 3) else rng.randint(1, 2) for k in range(1, 10)] + [0])
    west_phase = rng.randrange(d['period'])
    train_type = rng.randrange(2)
    east = _station(d, rng, 'east_terminal')
    for sister in range(count):
        if sister and not shared_east:
            east = _station(d, rng, 'east_terminal')
        town_p, town_q = _station(d, rng, 'P'), _station(d, rng, 'Q')
        route = [west, junction, town_p] + trunk + [town_q, east]
        links = [single, _track(d, junction, town_p, minutes[1]), _track(d, town_p, hub, minutes[2])] + common
        links.extend([_track(d, trunk[-1], town_q, minutes[8]), _track(d, town_q, east, minutes[9])])
        for direction in range(2):
            _line(d, rng, 2 * group + sister, direction, route, links, templates[direction],
                  west_phase + 30 * sister, train_type, count == 2)
    eastbound = [4 * group + 2 * s for s in range(count)]
    westbound = [i + 1 for i in eastbound]
    for ids in (eastbound, westbound):
        if len(ids) == 2:
            first, second = [d['lines'][i] for i in ids]
            entry = first['stations'].index(first['sync_station'])
            _activity(d, first['departures'][entry], second['departures'][entry], 'synchronization', 30, 30)
            for start, length in ((first['tracks'].index(single), 1), (entry, len(common))):
                stretch = first['tracks'][start:start + length]
                h = d['tracks'][stretch[0]]['headway']
                _activity(d, first['departures'][start], second['departures'][start], 'headway',
                          h, d['period'] - h, tracks=stretch, movements=ids[:])
    for i in eastbound:
        for j in westbound:
            east_exit = d['lines'][i]['arrivals'][1]
            west_entry = d['lines'][j]['departures'][-2]
            _activity(d, east_exit, west_entry, 'clearance', 0, d['period'] - 2 * minutes[0],
                      tracks=[single], movements=[i, j])


def _duration(period, tail_phase, head_phase, lower, upper):
    residue = (head_phase - tail_phase - lower) % period
    # A floating-point subtraction at an inclusive minimum can wrap to nearly T.
    if residue > upper - lower and period - residue < 1e-9:
        residue = 0
    return lower + residue


def _connections(d, rng, hub, n, margin):
    lines = d['lines']
    stops = [line['stations'].index(hub) for line in lines]
    eligible = [[i, j] for i, src in enumerate(lines) for j, dst in enumerate(lines) if src['service'] != dst['service']]
    walking = d['stations'][hub]['walking_minutes']
    period = d['period']
    for rank, (i, j) in enumerate(rng.sample(eligible, min(5 * n, len(eligible))), 1):
        tail, head = lines[i]['arrivals'][stops[i]], lines[j]['departures'][stops[j]]
        maximum = walking + period - 1
        priority = rank % 3 == 0
        if priority:
            ref = _duration(period, d['events'][tail]['reference_phase'], d['events'][head]['reference_phase'], walking, maximum)
            maximum = min(maximum, ref + margin)
        volume = _volume(rng)
        _activity(d, tail, head, 'change', walking, maximum, volume, passengers=volume, priority=priority)
    for src in lines:
        eligible_lines = [dst for dst in lines if dst['stations'][0] == src['stations'][-1] and dst['train_type'] == src['train_type']]
        for dst in eligible_lines:
            _activity(d, src['arrivals'][-1], dst['departures'][0], 'turnover', 5, 5 + period - 1,
                      src['vehicle_minute_value'] / len(eligible_lines))


def _find(parent, node):
    while node != parent[node]:
        parent[node] = parent[parent[node]]
        node = parent[node]
    return node


def _basis(d):
    period, arcs = d['period'], d['activities']
    lower, upper = d['lower_bounds'], d['upper_bounds']
    n = len(d['events'])
    fixed = [[] for _ in range(n)]
    free = []
    for a, arc in enumerate(arcs):
        i, j = arc['tail'], arc['head']
        if lower[a] == upper[a]:
            fixed[i].append((j, lower[a]))
            fixed[j].append((i, -lower[a]))
        else:
            free.append(a)
    comp, offset = [-1] * n, [0] * n
    for root in range(n):
        if comp[root] >= 0:
            continue
        comp[root] = root
        stack = [root]
        while stack:
            i = stack.pop()
            for j, step in fixed[i]:
                phase = (offset[i] + step) % period
                if comp[j] < 0:
                    comp[j], offset[j] = root, phase
                    stack.append(j)
                elif offset[j] != phase:
                    raise ValueError('Inconsistent fixed activity durations')
    shift = [offset[arc['head']] - offset[arc['tail']] for arc in arcs]
    union = list(range(n))
    tree = [[] for _ in range(n)]
    chords = []
    for a in sorted(free, key=lambda a: (upper[a] - lower[a], a)):
        i, j = comp[arcs[a]['tail']], comp[arcs[a]['head']]
        ri, rj = _find(union, i), _find(union, j)
        if ri == rj:
            chords.append(a)
        else:
            union[rj] = ri
            tree[i].append((j, a, 1))
            tree[j].append((i, a, -1))
    depth, parent = [-1] * n, [-1] * n
    incoming, sign = [-1] * n, [0] * n
    walk = []
    for root in range(n):
        if comp[root] != root or depth[root] >= 0:
            continue
        depth[root] = 0
        stack = [root]
        while stack:
            i = stack.pop()
            for j, a, s in tree[i]:
                if depth[j] < 0:
                    depth[j], parent[j] = depth[i] + 1, i
                    incoming[j], sign[j] = a, s
                    walk.append((i, j, a, s))
                    stack.append(j)
    cycles = []
    for a in chords:
        i, j = comp[arcs[a]['tail']], comp[arcs[a]['head']]
        forward, suffix = [(a, 1)], []
        while i != j:
            if depth[j] >= depth[i]:
                forward.append((incoming[j], -sign[j]))
                j = parent[j]
            else:
                suffix.append((incoming[i], sign[i]))
                i = parent[i]
        cycles.append(forward + suffix[::-1])
    return comp, offset, shift, free, walk, cycles


def _durations(d, times):
    return [_duration(d['period'], times[arc['tail']], times[arc['head']], lo, hi)
            for arc, lo, hi in zip(d['activities'], d['lower_bounds'], d['upper_bounds'])]


def _winding_sum(cycle, duration, shift):
    return sum(s * (duration[a] - shift[a]) for a, s in cycle)


def generate_data(seed: int, profile: dict) -> dict:
    rng = random.Random(seed)
    n, margin = int(profile['line_pairs']), int(profile['connection_margin'])
    d = {'period': 60, 'stations': [], 'tracks': [], 'lines': [], 'events': [], 'activities': [],
         'lower_bounds': [], 'upper_bounds': [], 'cost_coefficients': [], 'change_activities': [],
         'turnover_activities': [], 'safety_arcs': []}
    hub = _station(d, rng, 'H')
    shared_groups = (3 * (n // 2) + 4) // 5
    for group in range((n + 1) // 2):
        _group(d, rng, hub, group, min(2, n - 2 * group), group < shared_groups)
    _connections(d, rng, hub, n, margin)
    duration = _durations(d, [event['reference_phase'] for event in d['events']])
    assert all(lo <= t <= hi for lo, t, hi in zip(d['lower_bounds'], duration, d['upper_bounds']))
    _, _, shift, _, _, cycles = _basis(d)
    witness = {}
    for cycle in cycles:
        total = _winding_sum(cycle, duration, shift)
        winding, remainder = divmod(total, d['period'])
        assert remainder == 0
        witness['p_' + str(cycle[0][0])] = winding
    d['feasibility_witness'] = witness
    return d


def build_model(data: dict) -> pyscipopt.Model:
    model = pyscipopt.Model('railway')
    _, _, shift, free, _, cycles = _basis(data)
    lower, upper = data['lower_bounds'], data['upper_bounds']
    period, cost = data['period'], data['cost_coefficients']
    x = {a: model.addVar(name='x_' + str(a), vtype='C', lb=lower[a], ub=upper[a]) for a in free}
    for cycle in cycles:
        k = str(cycle[0][0])
        delta = sum(s * shift[a] for a, s in cycle)
        low = sum(lower[a] if s == 1 else -upper[a] for a, s in cycle) - delta
        high = sum(upper[a] if s == 1 else -lower[a] for a, s in cycle) - delta
        p = model.addVar(name='p_' + k, vtype='I', lb=math.ceil(low / period), ub=math.floor(high / period))
        model.addCons(pyscipopt.quicksum(s * x[a] for a, s in cycle) == period * p + delta, name='periodicity_' + k)
    fixed_cost = sum(c * lo for c, lo, hi in zip(cost, lower, upper) if lo == hi)
    model.setObjective(pyscipopt.quicksum(cost[a] * x[a] for a in free) + fixed_cost, 'minimize')
    return model


def solution_from_model(data, values) -> dict:
    comp, offset, shift, free, walk, _ = _basis(data)
    period = data['period']
    duration = list(data['lower_bounds'])
    for a in free:
        duration[a] = float(values['x_' + str(a)])
    phase = [0] * len(comp)
    for i, j, a, s in walk:
        phase[j] = (phase[i] + s * (duration[a] - shift[a])) % period
    times = [((phase[root] + delta) % period) % period for root, delta in zip(comp, offset)]
    return {'event_times': times, 'activity_durations': duration}


def model_from_solution(data, solution) -> dict:
    _, _, shift, free, _, cycles = _basis(data)
    duration = _durations(data, solution['event_times'])
    values = {'x_' + str(a): duration[a] for a in free}
    for cycle in cycles:
        total = _winding_sum(cycle, duration, shift)
        values['p_' + str(cycle[0][0])] = round(total / data['period'])
    return values
