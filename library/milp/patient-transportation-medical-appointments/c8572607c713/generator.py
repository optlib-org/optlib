import math
import random
import pyscipopt


DATA_FIELDS = {
    'places': 'Place IDs in travel-matrix order, each equal to its zero-based position.',
    'coordinate_type': 'Instance-wide coordinate convention, Eucl for Euclidean or Geo for geographical coordinates.',
    'place_coordinates': 'Coordinate pair in source (lat, long) order by place ID, in km for synthetic Eucl instances.',
    'place_categories': 'Location code by place ID, with 0 for medical centre, 1 for depot and 2 for patient location.',
    'vehicles': 'Vehicle IDs in fleet order, each equal to its zero-based position.',
    'vehicle_can_take': 'List of distinct eligible patient category IDs by vehicle.',
    'vehicle_start_depots': 'Starting depot place ID by vehicle, with -1 for an absent depot.',
    'vehicle_end_depots': 'Ending depot place ID by vehicle, with -1 for an absent depot.',
    'vehicle_capacities': 'Number of passenger places available by vehicle.',
    'vehicle_availability': 'Ordered list of [start, end] availability windows by vehicle, in minutes from midnight.',
    'requests': 'Patient request IDs in input order, each equal to its zero-based position.',
    'patient_categories': 'Patient category ID by request, in the vehicle eligibility category system.',
    'patient_loads': 'Passenger places occupied by the patient and companions by request.',
    'start_locations': 'Outbound pickup place ID by request, with -1 for an absent outbound trip.',
    'medical_centres': 'Appointment centre place ID by request, shared by both requested directions.',
    'end_locations': 'Return drop-off place ID by request, with -1 for an absent return trip.',
    'appointment_times': 'Appointment start by request, in minutes from midnight.',
    'appointment_durations': 'Appointment duration in minutes by request.',
    'service_durations': 'Duration in minutes of each individual pickup and each individual drop-off by request.',
    'max_wait_time': 'Instance-wide transport window length in minutes for each requested direction.',
    'same_vehicle_backward': 'Boolean requiring the same vehicle on both directions of a served round trip when true.',
    'travel_times': 'Movement duration in minutes indexed by origin place ID, then destination place ID.'
}

SOLUTION_FIELDS = {
    'served_requests': 'Binary list in request order, with 1 for receipt of every requested trip.',
    'vehicle_routes': 'Visit list in route order by vehicle, each visit [request ID, direction, action] using outbound/return and pickup/dropoff.',
    'visit_times': 'Service-start minutes from midnight by vehicle and position in its vehicle_routes list.'
}


def _name(family, *indices):
    return family + '_' + '_'.join(str(i) for i in indices)


def _total(terms):
    return pyscipopt.quicksum(terms) if terms else 0


def generate_data(seed: int, profile: dict) -> dict:
    rng = random.Random(seed)
    n = int(profile['requests'])
    m = int(profile['vehicles'])
    requests = list(range(n))
    vehicles = list(range(m))
    coords = [[8, 8], [22, 22], [9, 8], [23, 22]]
    d = {
        'places': list(range(n + 4)), 'coordinate_type': 'Eucl',
        'place_coordinates': coords, 'place_categories': [0, 0, 1, 1] + [2] * n,
        'vehicles': vehicles, 'requests': requests,
        'max_wait_time': int(profile['max_wait_time']),
        'same_vehicle_backward': bool(profile['same_vehicle_backward'])
    }
    for key in ('vehicle_can_take', 'vehicle_capacities', 'vehicle_availability',
                'vehicle_start_depots', 'vehicle_end_depots', 'patient_categories',
                'patient_loads', 'start_locations', 'medical_centres', 'end_locations',
                'appointment_times', 'appointment_durations', 'service_durations'):
        d[key] = []
    categories = rng.randint(2, 3)
    for v in vehicles:
        full = (1 << categories) - 1
        mask = full if v == 0 else rng.randint(1, full)
        d['vehicle_can_take'].append([c for c in range(categories) if mask & (1 << c)])
        d['vehicle_capacities'].append(rng.randint(2, 8))
        shift = [420, 1230] if v == 0 else rng.choice([[420, 900], [660, 1230]])
        d['vehicle_availability'].append([shift])
        depot = rng.choice([2, 3])
        for key in ('vehicle_start_depots', 'vehicle_end_depots'):
            d[key].append(-1 if rng.random() < 0.15 else depot)
    for p in requests:
        centre = rng.randrange(2)
        radius = 1 if p == 0 else 7
        home = len(coords)
        coords.append([c + rng.triangular(-radius, radius, 0) for c in coords[centre]])
        kind = 0.0 if p == 0 else rng.random()
        d['start_locations'].append(home if kind < 0.8 else -1)
        d['medical_centres'].append(centre)
        d['end_locations'].append(home if kind < 0.6 or kind >= 0.8 else -1)
        d['patient_categories'].append(rng.randrange(categories))
        d['patient_loads'].append(1 if p == 0 or rng.random() < 0.8 else 2)
        appointment = 720 if p == 0 else rng.choice([540, 720, 960]) + rng.randint(-60, 60)
        d['appointment_times'].append(appointment)
        d['appointment_durations'].append(rng.randint(30, 120))
        d['service_durations'].append(rng.randint(2, 10))
    d['travel_times'] = [[math.ceil(60 * math.dist(a, b) / 50) for b in coords] for a in coords]
    home = d['start_locations'][0]
    centre = d['medical_centres'][0]
    service = d['service_durations'][0]
    drive = d['travel_times'][home][centre]
    appointment = d['appointment_times'][0]
    back = appointment + d['appointment_durations'][0]
    routes = [[] for v in vehicles]
    times = [[] for v in vehicles]
    routes[0] = [[0, direction, action] for direction in ('outbound', 'return')
                 for action in ('pickup', 'dropoff')]
    times[0] = [appointment - 2 * service - drive, appointment - service,
                back, back + service + d['travel_times'][centre][home]]
    witness = {'served_requests': [1] + [0] * (n - 1), 'vehicle_routes': routes, 'visit_times': times}
    d['feasibility_witness'] = model_from_solution(d, witness)
    return d


def _visits(d):
    horizon = max(end for windows in d['vehicle_availability'] for start, end in windows)
    visits = []
    for p in d['requests']:
        centre = d['medical_centres'][p]
        appointment = d['appointment_times'][p]
        back = appointment + d['appointment_durations'][p]
        wait = d['max_wait_time']
        trips = [('outbound', d['start_locations'][p], centre, appointment - wait, appointment),
                 ('return', centre, d['end_locations'][p], back, back + wait)]
        for direction, origin, destination, release, deadline in trips:
            if origin == -1 or destination == -1:
                continue
            for action, place, sign in [('pickup', origin, 1), ('dropoff', destination, -1)]:
                visits.append({'p': p, 'direction': direction, 'action': action, 'place': place,
                               'lo': max(0, release), 'hi': min(horizon, deadline),
                               'service': d['service_durations'][p], 'delta': sign * d['patient_loads'][p]})
    return visits, horizon


def _eligible(d, visits, v):
    return [i for i, node in enumerate(visits)
            if d['patient_categories'][node['p']] in d['vehicle_can_take'][v]
            and abs(node['delta']) <= d['vehicle_capacities'][v]]


def _arcs(d, visits, horizon, v, eligible):
    source = len(visits)
    sink = source + 1
    places = [node['place'] for node in visits] + [d['vehicle_start_depots'][v], d['vehicle_end_depots'][v]]
    ready = [node['lo'] + node['service'] for node in visits] + [0, 0]
    due = [node['hi'] for node in visits] + [horizon, horizon]
    destinations = eligible + [sink]
    for i in [source] + eligible:
        for j in destinations:
            if i == j or (i == source and j == sink):
                continue
            origin, destination = places[i], places[j]
            drive = 0 if min(origin, destination) < 0 else d['travel_times'][origin][destination]
            for w, (start, end) in enumerate(d['vehicle_availability'][v]):
                if max(start, ready[i]) + drive <= min(end, due[j]):
                    yield i, j, w, drive


def build_model(data: dict) -> pyscipopt.Model:
    d = data
    model = pyscipopt.Model('patienttransport')
    visits, horizon = _visits(d)
    n = len(visits)
    source, sink = n, n + 1
    cap = max(d['vehicle_capacities'])
    k_load = cap + max(d['patient_loads'])
    big_m = horizon + max(d['service_durations']) + max(max(row) for row in d['travel_times']) + 1
    y = [model.addVar(name=_name('y', p), vtype='B') for p in d['requests']]
    t = [model.addVar(name=_name('t', i), vtype='C', lb=node['lo'], ub=node['hi'])
         for i, node in enumerate(visits)]
    q = [model.addVar(name=_name('q', i), vtype='C', lb=0, ub=cap) for i in range(n)]
    u = [model.addVar(name=_name('u', i), vtype='C', lb=0, ub=n) for i in range(n)]
    coverage = [[] for i in range(n)]
    capacity = [[] for i in range(n)]
    for i in range(0, n, 2):
        p = visits[i]['p']
        model.addCons(u[i + 1] >= u[i] + 1 - (n + 1) * (1 - y[p]), name=_name('precedence', i // 2))
    for v in d['vehicles']:
        eligible = _eligible(d, visits, v)
        windows = d['vehicle_availability'][v]
        incoming = [[] for i in range(n + 2)]
        outgoing = [[] for i in range(n + 2)]
        for i, j, w, drive in _arcs(d, visits, horizon, v, eligible):
            indices = (v, i, j, w)
            x = model.addVar(name=_name('x', *indices), vtype='B')
            incoming[j].append(x)
            outgoing[i].append(x)
            off = 1 - x
            if i != source and j != sink:
                model.addCons(u[j] >= u[i] + 1 - (n + 1) * off, name=_name('order', *indices))
            start, end = windows[w]
            h = 0 if i == source else t[i] + visits[i]['service']
            g = horizon if j == sink else t[j]
            model.addCons(h + drive <= g + big_m * off, name=_name('travel_elapsed', *indices))
            model.addCons(h + drive <= end + big_m * off, name=_name('travel_end', *indices))
            model.addCons(start + drive <= g + big_m * off, name=_name('travel_start', *indices))
            before = 0 if i == source else q[i]
            after = 0 if j == sink else q[j]
            delta = 0 if j == sink else visits[j]['delta']
            change = after - before - delta
            model.addCons(change >= -k_load * off, name=_name('load_lo', *indices))
            model.addCons(change <= k_load * off, name=_name('load_hi', *indices))
        if outgoing[source]:
            model.addCons(_total(outgoing[source]) <= 1, name=_name('dispatch', v))
        inflow = [_total(terms) for terms in incoming]
        for i in eligible:
            if incoming[i] or outgoing[i]:
                model.addCons(inflow[i] == _total(outgoing[i]), name=_name('balance', v, i))
            if incoming[i]:
                coverage[i].append(inflow[i])
                capacity[i].append(d['vehicle_capacities'][v] * inflow[i])
            services = []
            for w, (start, end) in enumerate(windows):
                b = model.addVar(name=_name('b', v, i, w), vtype='B')
                services.append(b)
                model.addCons(t[i] >= start - big_m * (1 - b), name=_name('service_start', v, i, w))
                model.addCons(t[i] + visits[i]['service'] <= end + big_m * (1 - b), name=_name('service_end', v, i, w))
            if services:
                model.addCons(_total(services) == inflow[i], name=_name('assign', v, i))
        for i in range(0, n, 2):
            if incoming[i] or incoming[i + 1]:
                model.addCons(inflow[i] == inflow[i + 1], name=_name('pair', v, i // 2))
            p = visits[i]['p']
            if (d['same_vehicle_backward'] and visits[i]['direction'] == 'outbound'
                    and d['end_locations'][p] != -1 and (incoming[i] or incoming[i + 2])):
                model.addCons(inflow[i] == inflow[i + 2], name=_name('continuity', v, p))
    for i, node in enumerate(visits):
        model.addCons(y[node['p']] == _total(coverage[i]), name=_name('cover', i))
        model.addCons(q[i] <= _total(capacity[i]), name=_name('capacity', i))
    model.setObjective(_total(y), 'maximize')
    return model


def solution_from_model(data, values) -> dict:
    visits, horizon = _visits(data)
    source, sink = len(visits), len(visits) + 1
    served = [int(values[_name('y', p)] > 0.5) for p in data['requests']]
    routes, times = [], []
    for v in data['vehicles']:
        eligible = _eligible(data, visits, v)
        successor = {i: j for i, j, w, drive in _arcs(data, visits, horizon, v, eligible)
                     if values[_name('x', v, i, j, w)] > 0.5}
        route, clock = [], []
        i = successor.get(source, sink)
        while i != sink:
            node = visits[i]
            route.append([node['p'], node['direction'], node['action']])
            clock.append(float(values[_name('t', i)]))
            i = successor[i]
        routes.append(route)
        times.append(clock)
    return {'served_requests': served, 'vehicle_routes': routes, 'visit_times': times}


def model_from_solution(data, solution) -> dict:
    visits, horizon = _visits(data)
    source, sink = len(visits), len(visits) + 1
    lookup = {(node['p'], node['direction'], node['action']): i for i, node in enumerate(visits)}
    values = {_name('y', p): int(solution['served_requests'][p]) for p in data['requests']}
    tol = 1e-6
    for v in data['vehicles']:
        windows = data['vehicle_availability'][v]
        eligible = _eligible(data, visits, v)
        route = [lookup[tuple(visit)] for visit in solution['vehicle_routes'][v]]
        times = solution['visit_times'][v]
        for i in eligible:
            for w in range(len(windows)):
                values[_name('b', v, i, w)] = 0
        for i, minute in zip(route, times):
            values[_name('t', i)] = float(minute)
            w = next(w for w, (start, end) in enumerate(windows)
                     if start <= minute + tol and minute + visits[i]['service'] <= end + tol)
            values[_name('b', v, i, w)] = 1
        legs = {}
        if route:
            ready = [0] + [minute + visits[i]['service'] for i, minute in zip(route, times)]
            due = list(times) + [horizon]
            for i, j, h, g in zip([source] + route, route + [sink], ready, due):
                legs[i, j] = (h, g)
        for i, j, w, drive in _arcs(data, visits, horizon, v, eligible):
            selected = 0
            if (i, j) in legs:
                h, g = legs[i, j]
                start, end = windows[w]
                if max(h, start) + drive <= min(g, end) + tol:
                    selected = 1
                    del legs[i, j]
            values[_name('x', v, i, j, w)] = selected
        if legs:
            raise ValueError('A route movement cannot fit its supplied visit times and vehicle availability.')
    return values