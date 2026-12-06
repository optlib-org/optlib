import random
from collections import deque
from itertools import islice
import pyscipopt


parameter_schema = [
    {'name': 'vehicle_blocks', 'type': 'integer', 'default': 80, 'minimum': 8, 'maximum': 640, 'role': 'size', 'description': 'Number of buses, each operating sixteen passenger trips and two scheduled garage movements.'},
    {'name': 'duties_per_task', 'type': 'integer', 'default': 48, 'minimum': 4, 'maximum': 64, 'role': 'difficulty', 'description': 'Maximum number of distinct ordinary duties sampled at each anchor before pooling across anchors.'}
]

DATA_FIELDS = {
    'timetabled_trips': 'Passenger trips by trip ID, with vehicle block ID block, station IDs origin and destination, and departure and arrival in minutes from midnight.',
    'deadhead_trips': 'Garage movements by deadhead ID, with vehicle block ID block, station IDs origin and destination, and departure and arrival in minutes from midnight.',
    'scheduled_deadheads': 'Binary indicators by deadhead ID, equal to one for movements used by the fixed vehicle schedule.',
    'tasks': 'Driving tasks by task ID, with kind timetabled or deadhead, parent_id in the corresponding trip list, origin and destination station IDs, and start and finish in minutes from midnight.',
    'links': 'Directed network arcs as [from_node, to_node], with source 0, node r+1 for task r, and sink len(tasks)+1. A task-to-task gap is the next start minus the preceding finish in minutes.',
    'parts_of_work': 'Legal parts by part ID, each a nonempty list of task IDs in traversal order between sign-on and sign-off.',
    'compatible_parts': 'Distinct admissible sequences represented in the duty pool, each a list of part IDs in chronological order.',
    'duty_types': 'Rules by type ID, with name, exact part_count, min_tasks and max_tasks per duty, max_part_tasks per part, minute limits for part span, continuation gap, break, driving and elapsed time, fixed_cost and split_premium in money units, and part_rate and break_rate in money units per minute.',
    'duties': 'Candidate duties by duty ID, with part_ids in work order and type_id indexing duty_types.',
    'duty_costs': 'Full cost in money units by duty ID, including paid part spans, between-part break time and the applicable premium.'
}

SOLUTION_FIELDS = {
    'selected_duties': 'Binary list by duty ID, equal to one exactly for duties included in the driver schedule.'
}


def _types():
    types = []
    for name in ['tripper', 'straight', 'split']:
        single = name == 'tripper'
        split = name == 'split'
        types.append({
            'name': name, 'part_count': 2 if split else 1,
            'min_tasks': 1 if single else 2, 'max_tasks': 1 if single else 12,
            'max_part_tasks': 1 if single else 10, 'max_part_span': 300,
            'max_continue_gap': 20, 'min_break': 30 if split else 0,
            'max_break': 120 if split else 0, 'max_driving': 480, 'max_elapsed': 600,
            'fixed_cost': 8 if single else 1.581, 'part_rate': 0 if single else 0.0028,
            'break_rate': 0.001 if split else 0, 'split_premium': 1.25 if split else 0
        })
    return types


def _trip(block, origin, destination, departure, arrival):
    return {'block': block, 'origin': origin, 'destination': destination,
            'departure': departure, 'arrival': arrival}


def _timetable(blocks, rng):
    passenger, deadhead, used = [], [], []
    districts = (blocks + 11) // 12
    for block in range(blocks):
        hub = 5 * (block % districts)
        garage_side = rng.randrange(2)
        garage = hub + 3 + garage_side
        other = hub + 4 - garage_side
        phase = rng.randrange(2)
        first_id = len(passenger)
        for cycle in range(8):
            outer = hub + 1 + (phase + cycle) % 2
            bank = 360 + 60 * cycle
            for origin, destination, offset in [(hub, outer, 0), (outer, hub, 30)]:
                departure = bank + offset + rng.randint(0, 4)
                arrival = departure + rng.randint(16, 23)
                passenger.append(_trip(block, origin, destination, departure, arrival))
        first = passenger[first_id]['departure']
        last = passenger[-1]['arrival']
        deadhead.append(_trip(block, garage, hub, first - rng.randint(10, 15), first))
        deadhead.append(_trip(block, hub, garage, last, last + rng.randint(10, 15)))
        deadhead.append(_trip(block, other, hub, first - rng.randint(10, 15), first))
        used.extend([1, 1, 0])
    return passenger, deadhead, used


def _tasks(passenger, deadhead):
    tasks = []
    for kind, trips in [('timetabled', passenger), ('deadhead', deadhead)]:
        for parent_id, trip in enumerate(trips):
            tasks.append({'kind': kind, 'parent_id': parent_id, 'origin': trip['origin'],
                          'destination': trip['destination'], 'start': trip['departure'],
                          'finish': trip['arrival']})
    return tasks


def _network(tasks, rules):
    departures = {}
    for r, task in enumerate(tasks):
        departures.setdefault(str(task['origin']), []).append(r)
    sink = len(tasks) + 1
    links = [[0, sink]]
    forward = [[] for task in tasks]
    backward = [[] for task in tasks]
    for r, task in enumerate(tasks):
        links.extend([[0, r + 1], [r + 1, sink]])
        for s in departures.get(str(task['destination']), []):
            gap = tasks[s]['start'] - task['finish']
            if 0 <= gap <= rules['max_continue_gap'] or rules['min_break'] <= gap <= rules['max_break']:
                links.append([r + 1, s + 1])
                forward[r].append([s, gap])
                backward[s].append([r, gap])
    return links, forward, backward


def _anchored(tasks, anchor, neighbors, reverse, rules, rng):
    preferred = rng.randint(7, 10)

    def span(first, last):
        if reverse:
            first, last = last, first
        return tasks[last]['finish'] - tasks[first]['start']

    def parts(path, cut):
        pieces = [path[:cut], path[cut:]] if cut else [path]
        if reverse:
            return [piece[::-1] for piece in reversed(pieces)]
        return pieces

    def visit(path, cut, driving):
        count = len(path)
        early = preferred <= count <= 10
        if early:
            yield parts(path, cut)
        branches = []
        if count < rules['max_tasks']:
            for s, gap in neighbors[path[-1]]:
                total = driving + tasks[s]['finish'] - tasks[s]['start']
                if total > rules['max_driving'] or span(anchor, s) > rules['max_elapsed']:
                    continue
                next_cut = cut
                if gap > rules['max_continue_gap']:
                    if cut:
                        continue
                    next_cut = count
                elif count - cut + 1 > rules['max_part_tasks'] or span(path[cut], s) > rules['max_part_span']:
                    continue
                # Exponential priorities give shorter waits a higher chance of going first.
                priority = rng.expovariate(1.0 / (1 + gap))
                branches.append((priority, s, next_cut, total))
        streams = deque(visit(path + [s], next_cut, total)
                        for _, s, next_cut, total in sorted(branches))
        while streams:
            stream = streams.popleft()
            candidate = next(stream, None)
            if candidate is not None:
                yield candidate
                streams.append(stream)
        if count >= rules['min_tasks'] and not early:
            yield parts(path, cut)

    duration = tasks[anchor]['finish'] - tasks[anchor]['start']
    yield from visit([anchor], 0, duration)


def _key(ids):
    return ','.join(map(str, ids))


def generate_data(seed: int, profile: dict) -> dict:
    rng = random.Random(seed)
    blocks = int(profile['vehicle_blocks'])
    quota = int(profile['duties_per_task'])
    passenger, deadhead, used = _timetable(blocks, rng)
    tasks = _tasks(passenger, deadhead)
    types = _types()
    rules = types[2]
    links, forward, backward = _network(tasks, rules)
    parts, sequences, duties, costs = [], [], [], []
    part_index, witness = {}, {}
    seen = set()

    def retain(pieces, type_id, selected):
        ids = []
        for piece in pieces:
            key = _key(piece)
            if key not in part_index:
                part_index[key] = len(parts)
                parts.append(piece)
            ids.append(part_index[key])
        key = _key(ids)
        if key in seen:
            return
        seen.add(key)
        tariff = types[type_id]
        paid = sum(tasks[p[-1]]['finish'] - tasks[p[0]]['start'] for p in pieces)
        elapsed = tasks[pieces[-1][-1]]['finish'] - tasks[pieces[0][0]]['start']
        cost = (tariff['fixed_cost'] + tariff['part_rate'] * paid
                + tariff['break_rate'] * (elapsed - paid) + tariff['split_premium'])
        witness['x_' + str(len(duties))] = selected
        duties.append({'part_ids': ids, 'type_id': type_id})
        sequences.append(ids)
        costs.append(round(cost, 4))

    for r, task in enumerate(tasks):
        required = 1 if task['kind'] == 'timetabled' else used[task['parent_id']]
        retain([[r]], 0, required)
    for r, task in enumerate(tasks):
        # Minute 600 starts the fifth hourly cycle of every block.
        reverse = task['start'] >= 600
        neighbors = backward if reverse else forward
        pool = _anchored(tasks, r, neighbors, reverse, rules, rng)
        for pieces in islice(pool, quota):
            retain(pieces, len(pieces), 0)
    return {'timetabled_trips': passenger, 'deadhead_trips': deadhead,
            'scheduled_deadheads': used, 'tasks': tasks, 'links': links,
            'parts_of_work': parts, 'compatible_parts': sequences, 'duty_types': types,
            'duties': duties, 'duty_costs': costs, 'feasibility_witness': witness}


def build_model(data: dict) -> pyscipopt.Model:
    model = pyscipopt.Model('duties')
    tasks = data['tasks']
    rows = [[] for task in tasks]
    x = []
    for j, duty in enumerate(data['duties']):
        x.append(model.addVar(name='x_' + str(j), vtype='B', lb=0, ub=1))
        for p in duty['part_ids']:
            for r in data['parts_of_work'][p]:
                rows[r].append(j)
    for r, task in enumerate(tasks):
        terms = [x[j] for j in rows[r]]
        if terms:
            if task['kind'] == 'timetabled':
                model.addCons(pyscipopt.quicksum(terms) == 1, name='cover_' + str(r))
            else:
                used = data['scheduled_deadheads'][task['parent_id']]
                model.addCons(pyscipopt.quicksum(terms) == used, name='synchronize_' + str(r))
    model.setObjective(pyscipopt.quicksum(c * v for c, v in zip(data['duty_costs'], x)), 'minimize')
    return model


def solution_from_model(data, values) -> dict:
    return {'selected_duties': [int(round(values['x_' + str(j)])) for j in range(len(data['duties']))]}


def model_from_solution(data, solution) -> dict:
    return {'x_' + str(j): solution['selected_duties'][j] for j in range(len(data['duties']))}
