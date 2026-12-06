import bisect
import math
import random
import pyscipopt


parameter_schema = [{'name': 'regions', 'type': 'integer', 'default': 4, 'minimum': 2, 'maximum': 32, 'role': 'size', 'description': 'Number of service regions, each containing one hub and three customer sites.'}]

FLOW_TOLERANCE = 1e-6

DATA_FIELDS = {
    'num_nodes': 'Number of network sites, in nodes.',
    'num_arcs': 'Number of directed transmission arcs, in arcs.',
    'num_commodities': 'Number of simultaneous ordered origin-destination demands, in commodities.',
    'num_facility_types': 'Number of available facility types, in types.',
    'network': 'nodes lists zero-based node IDs in index order. arcs lists [tail, head] node IDs in directed arc order.',
    'sites': 'sites[i] gives the region index, hub node ID and planar coordinates x and y in synthetic distance units for node i. A hub has i equal to its hub ID.',
    'commodities': 'commodities[k] gives the ordered [origin, destination] node IDs for commodity k.',
    'commodity_demands': 'commodity_demands[k] gives the simultaneous bandwidth demand of commodity k in flow units.',
    'facility_capacities': 'facility_capacities[t] gives the bandwidth of one type t facility in flow units per facility.',
    'installation_costs': 'installation_costs[a][t] gives the price in cost units per type t facility installed on directed arc a.',
    'routing_costs': 'routing_costs[a][k] gives the price in cost units per flow unit of commodity k carried on directed arc a.'
}

SOLUTION_FIELDS = {
    'installed_facilities': 'installed_facilities[a][t] is the nonnegative integer count of type t facilities installed on directed arc a.',
    'commodity_flows': 'commodity_flows[a][k] is the nonnegative amount of commodity k routed on directed arc a, in flow units.'
}


def _network(rng, regions):
    columns = math.ceil(math.sqrt(regions))
    sites = []
    parent = []
    for r in range(regions):
        hub = 4 * r
        x = 10 * (r % columns)
        y = 10 * (r // columns)
        sites.append({'region': r, 'hub': hub, 'x': x, 'y': y})
        # Each nonroot hub joins the tree at the minimum grid spacing.
        parent.append(hub - 4 * columns if r >= columns else max(0, hub - 4))
        for _ in range(3):
            sites.append({'region': r, 'hub': hub, 'x': x + rng.uniform(-3, 3), 'y': y + rng.uniform(-3, 3)})
            parent.append(hub)

    nodes = list(range(len(sites)))
    links = [[parent[v], v] for v in nodes[1:]]
    candidates = []
    for v, site in enumerate(sites):
        for u in range(v):
            other = sites[u]
            if other['region'] != site['region'] and u != parent[v]:
                distance_sq = (site['x'] - other['x']) ** 2 + (site['y'] - other['y']) ** 2
                candidates.append([distance_sq, u, v])
    candidates.sort()
    links.extend([u, v] for _, u, v in candidates[:5 * regions - len(links)])
    arcs = sorted(links + [[v, u] for u, v in links])
    return {'nodes': nodes, 'arcs': arcs}, sites, parent


def _calls(rng, sites, count):
    pairs = []
    weights = []
    for u, origin in enumerate(sites):
        for v, destination in enumerate(sites):
            if u != v:
                origin_weight = 2 if u == origin['hub'] else 1
                destination_weight = 2 if v == destination['hub'] else 1
                regional_weight = 2 if origin['region'] != destination['region'] else 1
                pairs.append([u, v])
                weights.append(origin_weight * destination_weight * regional_weight)
    selected = []
    for _ in range(count):
        index = rng.choices(range(len(pairs)), weights=weights, k=1)[0]
        selected.append(pairs.pop(index))
        weights.pop(index)
    return selected


def _witness(data, parent):
    arcs = data['network']['arcs']
    demands = data['commodity_demands']
    loads = [0] * len(arcs)
    witness = {f'f_{a}_{k}': 0 for a in range(len(arcs)) for k in range(len(demands))}
    for k, (u, v) in enumerate(data['commodities']):
        # Parent IDs decrease, so the larger endpoint can advance toward the common ancestor.
        while u != v:
            if u > v:
                edge = [u, parent[u]]
                u = parent[u]
            else:
                edge = [parent[v], v]
                v = parent[v]
            a = bisect.bisect_left(arcs, edge)
            witness[f'f_{a}_{k}'] = demands[k]
            loads[a] += demands[k]
    capacities = data['facility_capacities']
    for a, load in enumerate(loads):
        for t, capacity in enumerate(capacities):
            witness[f'y_{a}_{t}'] = (load + capacity - 1) // capacity if t == len(capacities) - 1 else 0
    return witness


def generate_data(seed: int, profile: dict) -> dict:
    rng = random.Random(seed)
    regions = int(profile['regions'])
    network, sites, parent = _network(rng, regions)
    count = (47 * regions + 2) // 5
    commodities = _calls(rng, sites, count)
    sessions = rng.choices(range(1, 13), weights=[41, 40, 14, 4, 3, 2, 2, 1, 1, 1, 1, 1], k=count)
    data = {
        'num_nodes': len(sites), 'num_arcs': len(network['arcs']),
        'num_commodities': count, 'num_facility_types': 3,
        'network': network, 'sites': sites, 'commodities': commodities,
        'commodity_demands': [5 * s for s in sessions],
        'facility_capacities': [15, 63, 255],
        'installation_costs': [[100, 200, 300] for _ in network['arcs']],
        'routing_costs': [[1] * count for _ in network['arcs']]
    }
    data['feasibility_witness'] = _witness(data, parent)
    return data


def _incident_arcs(network):
    outgoing = [[] for _ in network['nodes']]
    incoming = [[] for _ in network['nodes']]
    for a, (u, v) in enumerate(network['arcs']):
        outgoing[u].append(a)
        incoming[v].append(a)
    return outgoing, incoming


def build_model(data: dict) -> pyscipopt.Model:
    model = pyscipopt.Model('networkdesign')
    network = data['network']
    capacities = data['facility_capacities']
    arc_ids = range(data['num_arcs'])
    types = range(data['num_facility_types'])
    calls = range(data['num_commodities'])
    flow_bound = 1000 * sum(capacities)
    y = [[model.addVar(name=f'y_{a}_{t}', vtype='I', lb=0, ub=1000) for t in types] for a in arc_ids]
    f = [[model.addVar(name=f'f_{a}_{k}', vtype='C', lb=0, ub=flow_bound) for k in calls] for a in arc_ids]

    outgoing, incoming = _incident_arcs(network)
    for a in arc_ids:
        model.addCons(pyscipopt.quicksum(f[a]) <= pyscipopt.quicksum(capacities[t] * y[a][t] for t in types), name=f'capacity_{a}')
    for i in network['nodes']:
        for k, (origin, destination) in enumerate(data['commodities']):
            net = [f[a][k] for a in outgoing[i]] + [-f[a][k] for a in incoming[i]]
            supply = data['commodity_demands'][k] * ((i == origin) - (i == destination))
            if net:
                model.addCons(pyscipopt.quicksum(net) == supply, name=f'balance_{i}_{k}')

    install = pyscipopt.quicksum(data['installation_costs'][a][t] * y[a][t] for a in arc_ids for t in types)
    route = pyscipopt.quicksum(data['routing_costs'][a][k] * f[a][k] for a in arc_ids for k in calls)
    model.setObjective(install + route, 'minimize')
    return model


def solution_from_model(data: dict, values: dict) -> dict:
    installed = []
    flows = []
    capacities = data['facility_capacities']
    for a in range(data['num_arcs']):
        counts = [int(round(values[f'y_{a}_{t}'])) for t in range(data['num_facility_types'])]
        row = []
        for k in range(data['num_commodities']):
            flow = float(values[f'f_{a}_{k}'])
            if not math.isfinite(flow) or flow < -FLOW_TOLERANCE:
                raise ValueError(f'Invalid flow on arc {a} for commodity {k}: {flow}')
            row.append(max(0.0, flow))
        capacity = sum(count * size for count, size in zip(counts, capacities))
        if math.fsum(row) - capacity > FLOW_TOLERANCE:
            raise ValueError(f'Normalized flows exceed installed capacity on arc {a}')
        installed.append(counts)
        flows.append(row)

    network = data['network']
    outgoing, incoming = _incident_arcs(network)
    for i in network['nodes']:
        for k, (origin, destination) in enumerate(data['commodities']):
            supply = data['commodity_demands'][k] * ((i == origin) - (i == destination))
            terms = [flows[a][k] for a in outgoing[i]] + [-flows[a][k] for a in incoming[i]]
            if abs(math.fsum(terms + [-supply])) > FLOW_TOLERANCE:
                raise ValueError(f'Normalized flows violate balance at node {i} for commodity {k}')
    return {'installed_facilities': installed, 'commodity_flows': flows}


def model_from_solution(data: dict, solution: dict) -> dict:
    values = {}
    for a in range(data['num_arcs']):
        for t in range(data['num_facility_types']):
            values[f'y_{a}_{t}'] = solution['installed_facilities'][a][t]
        for k in range(data['num_commodities']):
            values[f'f_{a}_{k}'] = solution['commodity_flows'][a][k]
    return values
