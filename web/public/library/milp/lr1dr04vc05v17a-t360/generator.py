import random
import pyscipopt
from pyscipopt import quicksum


parameter_schema = [
    {'name': 'num_discharging_ports', 'type': 'integer', 'default': 4, 'minimum': 1, 'maximum': 32, 'role': 'size', 'description': 'Number of receiving terminals.'},
    {'name': 'num_periods', 'type': 'integer', 'default': 64, 'minimum': 45, 'maximum': 512, 'role': 'size', 'description': 'Number of operating days.'},
]

DATA_FIELDS = {
    'num_periods': 'Number of operating days T, excluding the initial inventory date.',
    'num_discharging_ports': 'Number of receiving terminals, excluding the export terminal.',
    'num_vessel_classes': 'Number of distinct vessel classes.',
    'periods': '[t-1] is operating day t, numbered from 1 through T.',
    'ports': '[j] is port and region ID j, with the exporter at zero.',
    'port_role': '[j] is production at the exporter or consumption at a receiver.',
    'vessel_classes': '[k] is the zero-based vessel class ID k.',
    'initial_arrivals': '[k][j][t-1] counts class-k vessels first available at port j on day t.',
    'vessel_capacity': '[k] is the full cargo of one class-k vessel in product units.',
    'berth_limit': '[j] is the maximum number of vessels handled at port j in one day.',
    'production_or_consumption': '[j][t-1] is the nonnegative quantity produced or required at port j on day t, in product units.',
    'initial_inventory': '[j] is stock at port j immediately before day 1, in product units.',
    'inventory_min': '[j][t-1] is minimum ending stock at port j on day t, in product units.',
    'inventory_max': '[j][t-1] is maximum ending stock at port j on day t, in product units.',
    'shortage_penalty': '[j][t-1] is currency per product unit of lost production or unmet demand at port j on day t.',
    'lane_distance': '[j] is the distance from the exporter to port j in nautical miles, zero at the exporter.',
    'service_speed': '[k] is class-k sailing speed in nautical miles per day at sea.',
    'travel_periods': '[k][i][j] is the whole-day voyage duration from i to j including handling, null for inapplicable pairs.',
    'nodes': '[n] is the node with ID n. Its kind is source, sink or regular. A regular node gives its port ID and one-based period.',
    'arcs': '[k][a] is class-k arc a, with tail and head node IDs and type source, waiting, travel or sink.',
    'arc_cost': '[k][a] is the cost in currency for one class-k vessel traversing arc a.',
}

SOLUTION_FIELDS = {
    'vessel_flow': '[k][a] counts class-k vessels taking arc a, with at most one on each travel or sink arc.',
    'ending_inventory': '[j][t-1] is ending stock at port j on day t, in product units.',
    'lost_production_or_stockout': '[j][t-1] is production lost at the exporter or demand unmet at a receiver on day t, in product units.',
}


def _flow_name(k, a, kind):
    family = 'x' if kind in ('travel', 'sink') else 'w'
    return f'{family}_{k}_{a}'


def generate_data(seed: int, profile: dict) -> dict:
    rng = random.Random(seed)
    D = int(profile['num_discharging_ports'])
    T = int(profile['num_periods'])
    K = min(5, D + 1)
    ports = list(range(D + 1))
    periods = list(range(1, T + 1))
    classes = list(range(K))
    roles = ['production'] + ['consumption'] * D

    catalog = [[28, 392], [43, 688], [29, 377], [31, 465]]
    contracts = []
    for start in range(0, D, 4):
        contracts.extend(rng.sample(catalog, min(4, D - start)))
    production = sum(pair[0] for pair in contracts)
    rates = [production] + [pair[0] for pair in contracts]
    tanks = [max(300, 8 * production)] + [pair[1] for pair in contracts]
    berths = [(3 * D + 3) // 4] + [1] * D
    smallest_tank = min(tanks)
    eligible_capacities = [q for q in [150, 180, 220, 260, 300] if q < smallest_tank]
    capacity = rng.sample(eligible_capacities, K)
    bands = [[900, 1600], [1800, 3000], [3200, 4600]]
    rng.shuffle(bands)
    distance = [0] + [rng.randint(*bands[i % 3]) for i in range(D)]
    speed = [rng.randint(320, 420) for k in classes]
    duration = [[[None for j in ports] for i in ports] for k in classes]
    for k in classes:
        for j in ports[1:]:
            days = (distance[j] + speed[k] - 1) // speed[k] + 1
            duration[k][0][j] = days
            duration[k][j][0] = days

    def counts():
        return [[[0] * T for j in ports] for k in classes]

    arrivals = counts()
    waiting = counts()
    exits = counts()
    ships = [i % K for i in range(4 * D + 1)]
    rng.shuffle(ships)
    for i, k in enumerate(ships):
        j = 1 + i % D
        exit_day = 1 + 11 * (i // D)
        release = rng.randint(1, exit_day)
        arrivals[k][j][release - 1] += 1
        exits[k][j][exit_day - 1] += 1
        for t in range(release, exit_day):
            waiting[k][j][t - 1] += 1

    initial = [rng.randint(0, tanks[0])] + [rng.randint(0, tanks[j] - 300) for j in ports[1:]]
    quantity = [[rate] * T for rate in rates]
    lower = [[0] * T for j in ports]
    upper = [[tank] * T for tank in tanks]
    penalty = [[(6 + distance[j] / 1500) * (1 - 0.05 * (t - 1) / T) for t in periods] for j in ports]
    nodes = [{'kind': 'regular', 'port': j, 'period': t} for j in ports for t in periods]
    source = len(nodes)
    sink = source + 1
    nodes.extend([{'kind': 'source'}, {'kind': 'sink'}])
    arcs = [[] for k in classes]
    costs = [[] for k in classes]
    witness = {}

    def add_arc(k, tail, head, kind, cost, count):
        a = len(arcs[k])
        arcs[k].append({'tail': tail, 'head': head, 'type': kind})
        costs[k].append(cost)
        witness[_flow_name(k, a, kind)] = count

    for k in classes:
        for j in ports:
            destinations = ports[1:] if j == 0 else [0]
            for t in periods:
                offset = t - 1
                n = j * T + offset
                release = arrivals[k][j][offset]
                if release:
                    add_arc(k, source, n, 'source', 0, release)
                add_arc(k, n, sink, 'sink', 35, exits[k][j][offset])
                if t < T:
                    add_arc(k, n, n + 1, 'waiting', 0, waiting[k][j][offset])
                for h in destinations:
                    days = duration[k][j][h]
                    if t + days <= T:
                        miles = distance[max(j, h)]
                        cost = 35 + (miles / speed[k]) * 65 * (capacity[k] / 220)
                        add_arc(k, n, h * T + offset + days, 'travel', cost, 0)

    for j in ports:
        stock = initial[j]
        for t in periods:
            offset = t - 1
            handled = sum(capacity[k] * exits[k][j][offset] for k in classes)
            if roles[j] == 'production':
                raw = stock + quantity[j][offset] - handled
                loss = max(0, raw - upper[j][offset])
                stock = raw - loss
            else:
                raw = stock - quantity[j][offset] + handled
                loss = max(0, lower[j][offset] - raw)
                stock = raw + loss
            witness[f's_{j}_{t}'] = stock
            witness[f'u_{j}_{t}'] = loss

    return {
        'num_periods': T, 'num_discharging_ports': D, 'num_vessel_classes': K,
        'ports': ports, 'port_role': roles, 'periods': periods, 'vessel_classes': classes,
        'initial_arrivals': arrivals, 'vessel_capacity': capacity, 'berth_limit': berths,
        'production_or_consumption': quantity, 'initial_inventory': initial,
        'inventory_min': lower, 'inventory_max': upper, 'shortage_penalty': penalty,
        'lane_distance': distance, 'service_speed': speed, 'travel_periods': duration,
        'nodes': nodes, 'arcs': arcs, 'arc_cost': costs, 'feasibility_witness': witness,
    }


def build_model(data: dict) -> pyscipopt.Model:
    model = pyscipopt.Model('MIRP')
    nodes = data['nodes']
    ports = data['ports']
    periods = data['periods']
    operations = [[[] for t in periods] for j in ports]
    objective = []
    for k in data['vessel_classes']:
        arrivals = data['initial_arrivals'][k]
        fleet = sum(sum(row) for row in arrivals)
        incidence = [[] for node in nodes]
        for a, arc in enumerate(data['arcs'][k]):
            kind = arc['type']
            tail, head = arc['tail'], arc['head']
            name = _flow_name(k, a, kind)
            if kind in ('travel', 'sink'):
                flow = model.addVar(name=name, vtype='B', lb=0, ub=1)
                node = nodes[tail]
                operations[node['port']][node['period'] - 1].append((k, flow))
            else:
                lb, ub = 0, fleet
                if kind == 'source':
                    node = nodes[head]
                    lb = ub = arrivals[node['port']][node['period'] - 1]
                flow = model.addVar(name=name, vtype='I', lb=lb, ub=ub)
            incidence[tail].append(flow)
            incidence[head].append(-flow)
            cost = data['arc_cost'][k][a]
            if cost:
                objective.append(cost * flow)
        supply = {'source': fleet, 'sink': -fleet, 'regular': 0}
        for n, terms in enumerate(incidence):
            if terms:
                model.addCons(quicksum(terms) == supply[nodes[n]['kind']], name=f'balance_{k}_{n}')

    for j in ports:
        sign = 1 if data['port_role'][j] == 'production' else -1
        previous = previous_lo = previous_hi = data['initial_inventory'][j]
        for t in periods:
            offset = t - 1
            lo = data['inventory_min'][j][offset]
            hi = data['inventory_max'][j][offset]
            rate = data['production_or_consumption'][j][offset]
            loss_ub = rate + (previous_hi - lo if sign == 1 else hi - previous_lo)
            stock = model.addVar(name=f's_{j}_{t}', vtype='C', lb=lo, ub=hi)
            loss = model.addVar(name=f'u_{j}_{t}', vtype='C', lb=0, ub=loss_ub)
            departures = operations[j][offset]
            berth_terms = [flow for k, flow in departures]
            cargo_terms = [data['vessel_capacity'][k] * flow for k, flow in departures]
            cargo = quicksum(cargo_terms) if cargo_terms else 0
            model.addCons(stock == previous + sign * (rate - cargo - loss), name=f'inventory_{j}_{t}')
            if berth_terms:
                model.addCons(quicksum(berth_terms) <= data['berth_limit'][j], name=f'berth_{j}_{t}')
            objective.append(data['shortage_penalty'][j][offset] * loss)
            previous, previous_lo, previous_hi = stock, lo, hi
    model.setObjective(quicksum(objective), 'minimize')
    return model


def solution_from_model(data, values) -> dict:
    def port_values(family):
        return [[float(values[f'{family}_{j}_{t}']) for t in data['periods']] for j in data['ports']]

    flows = [[round(values[_flow_name(k, a, arc['type'])]) for a, arc in enumerate(row)]
             for k, row in enumerate(data['arcs'])]
    return {'vessel_flow': flows, 'ending_inventory': port_values('s'),
            'lost_production_or_stockout': port_values('u')}


def model_from_solution(data, solution) -> dict:
    values = {}
    for k, row in enumerate(data['arcs']):
        for a, arc in enumerate(row):
            values[_flow_name(k, a, arc['type'])] = solution['vessel_flow'][k][a]
    for j in data['ports']:
        for t in data['periods']:
            values[f's_{j}_{t}'] = solution['ending_inventory'][j][t - 1]
            values[f'u_{j}_{t}'] = solution['lost_production_or_stockout'][j][t - 1]
    return values
