import math
import random
import pyscipopt
from pyscipopt import quicksum


parameter_schema = [
    {'name': 'num_nodes', 'type': 'integer', 'default': 12, 'minimum': 2, 'maximum': 100, 'role': 'size', 'description': 'Number of nodes eligible to host hubs.'},
    {'name': 'hub_share', 'type': 'number', 'default': 0.2, 'minimum': 0, 'maximum': 1, 'role': 'difficulty', 'description': 'Sets the hub count to one plus the floor of (num_nodes minus one) times hub_share.'},
    {'name': 'transfer_factor', 'type': 'number', 'default': 0.5, 'minimum': 0, 'maximum': 1, 'role': 'data', 'description': 'Fraction of the base unit cost charged between hubs.'}
]

DATA_FIELDS = {
    'num_nodes': 'Count of nodes, numbered from zero in the same order for origins, destinations and candidate hubs.',
    'num_hubs': 'Exact count of hubs to open, between one and num_nodes inclusive.',
    'od_flows': 'od_flows[i][j] is the full demand from origin i to destination j in flow units.',
    'unit_costs': 'unit_costs[u][v] is the base cost from departure node u to arrival node v in cost units per flow unit.',
    'collection_factor': 'Dimensionless multiplier on the base cost from an origin to its assigned hub.',
    'transfer_factor': 'Dimensionless multiplier in [0, 1] on the base cost from the origin hub to the destination hub.',
    'distribution_factor': 'Dimensionless multiplier on the base cost from the assigned destination hub to the destination.',
    'node_coordinates': 'node_coordinates[i] gives node i as [x, y] in coordinate units.'
}

SOLUTION_FIELDS = {
    'hub_open': 'hub_open[k] is one if node k is an open hub and zero otherwise.',
    'assigned_hub': 'assigned_hub[i] is the zero-based index of the hub serving all incoming and outgoing demand of node i.'
}


def model_from_solution(data, solution) -> dict:
    nodes = range(data['num_nodes'])
    assigned = solution['assigned_hub']
    if any(solution['hub_open'][k] != int(assigned[k] == k) for k in nodes):
        raise ValueError('Hub indicators must agree with self-assignment.')
    return {f'x_{i}_{k}': int(assigned[i] == k) for i in nodes for k in nodes}


def solution_from_model(data, values) -> dict:
    nodes = range(data['num_nodes'])
    return {
        'hub_open': [int(values[f'x_{k}_{k}'] > 0.5) for k in nodes],
        'assigned_hub': [next(k for k in nodes if values[f'x_{i}_{k}'] > 0.5) for i in nodes]
    }


def generate_data(seed: int, profile: dict) -> dict:
    rng = random.Random(seed)
    n = int(profile['num_nodes'])
    nodes = range(n)
    p = 1 + math.floor((n - 1) * float(profile['hub_share']))
    hubs = rng.sample(nodes, p)
    opened = [int(i in hubs) for i in nodes]
    assigned = [i if opened[i] else rng.choice(hubs) for i in nodes]
    coords = [[rng.randint(0, 100000), rng.randint(0, 100000)] for i in nodes]
    data = {
        'num_nodes': n,
        'num_hubs': p,
        'node_coordinates': coords,
        'unit_costs': [[math.hypot(u[0] - v[0], u[1] - v[1]) for v in coords] for u in coords],
        'od_flows': [[rng.randint(0, 99) for j in nodes] for i in nodes],
        'collection_factor': 1,
        'transfer_factor': float(profile['transfer_factor']),
        'distribution_factor': 1
    }
    data['feasibility_witness'] = model_from_solution(data, {'hub_open': opened, 'assigned_hub': assigned})
    return data


def build_model(data: dict) -> pyscipopt.Model:
    nodes = range(data['num_nodes'])
    demand = data['od_flows']
    cost = data['unit_costs']
    originated = [sum(row) for row in demand]
    destined = [sum(demand[j][i] for j in nodes) for i in nodes]
    model = pyscipopt.Model('HubMedian')
    x = [[model.addVar(name=f'x_{i}_{k}', vtype='B', lb=0, ub=1) for k in nodes] for i in nodes]
    model.addCons(quicksum(x[k][k] for k in nodes) == data['num_hubs'], name='count')
    objective = []
    for i in nodes:
        model.addCons(quicksum(x[i]) == 1, name=f'assign_{i}')
        for k in nodes:
            if i != k:
                model.addCons(x[i][k] <= x[k][k], name=f'link_{i}_{k}')
        access = quicksum((data['collection_factor'] * originated[i] * cost[i][k]
                           + data['distribution_factor'] * destined[i] * cost[k][i]) * x[i][k]
                          for k in nodes)
        f = [{l: model.addVar(name=f'f_{i}_{k}_{l}', vtype='C', lb=0, ub=originated[i])
              for l in nodes if l != k} for k in nodes]
        for k in nodes:
            outgoing = list(f[k].values())
            if outgoing:
                incoming = [f[l][k] for l in nodes if l != k]
                delivered = quicksum(demand[i][j] * x[j][k] for j in nodes)
                supply = originated[i] * x[i][k]
                model.addCons(quicksum(outgoing) - quicksum(incoming) == supply - delivered,
                              name=f'balance_{i}_{k}')
                model.addCons(quicksum(outgoing) <= supply, name=f'dispatch_{i}_{k}')
        transfer = quicksum(cost[k][l] * flow for k in nodes for l, flow in f[k].items())
        objective.append(access + data['transfer_factor'] * transfer)
    model.setObjective(quicksum(objective), 'minimize')
    return model
