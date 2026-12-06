import math
import random
import pyscipopt


parameter_schema = [
    {'name': 'num_nodes', 'type': 'integer', 'default': 96, 'minimum': 12, 'maximum': 768, 'role': 'size', 'description': 'Number of deployed radios.'},
    {'name': 'link_density', 'type': 'number', 'default': 0.30, 'minimum': 0.24, 'maximum': 0.38, 'role': 'difficulty', 'description': 'Nominal direct-link fraction before size scaling and coverage upgrades.'}
]

DATA_FIELDS = {
    'num_nodes': 'Number of wireless nodes, indexed from 0 through num_nodes minus one.',
    'edges': 'Lexicographically ordered direct links [i, j] with i < j. Each link occurs once and costs one hop in either direction.',
    'hop_limit': 'Maximum end-to-end path length in hops, fixed at two.',
    'positions': 'positions[i] gives the east and north coordinates of radio i in meters.',
    'shadow_loss': 'shadow_loss[i][j-i-1] gives the reciprocal excess propagation loss in dB for i < j, in increasing j order. The final row is empty.'
}

SOLUTION_FIELDS = {
    'relay_selected': 'Binary list in node order, with entry k equal to one exactly when node k is selected as a relay.'
}


def generate_data(seed: int, profile: dict) -> dict:
    rng = random.Random(seed)
    n = int(profile['num_nodes'])
    density = float(profile['link_density'])
    witness = {f'x_{k}': 1 for k in range(n)}

    buildings = [[20, 20], [20, 60], [60, 20], [60, 60]]
    positions = []
    for i in range(n):
        east, north = rng.choice(buildings)
        positions.append([rng.randint(east - 9, east + 9), rng.randint(north - 9, north + 9)])

    shadow_loss = []
    ranked = []
    for i in range(n):
        row = []
        for j in range(i + 1, n):
            # The survey distinguishes lightly screened paths from heavily screened paths.
            reading = rng.randrange(30)
            excess = reading if reading < 9 else reading + 21
            row.append(excess)
            distance = math.dist(positions[i], positions[j])
            loss = 20 * math.log10(max(1.0, distance)) + excess
            ranked.append([loss, i, j])
        shadow_loss.append(row)
    ranked.sort()

    if n > 150:
        density = density * math.sqrt(148 / (n - 2))
    initial_links = math.floor(density * len(ranked))
    peer_target = math.floor(density * (n - 1))
    neighbors = [set() for i in range(n)]
    for rank, (_, i, j) in enumerate(ranked):
        if rank < initial_links or len(neighbors[i]) < peer_target or len(neighbors[j]) < peer_target:
            neighbors[i].add(j)
            neighbors[j].add(i)

    # A dedicated direct link serves any pair still outside two-hop range.
    for _, i, j in ranked:
        if j not in neighbors[i] and neighbors[i].isdisjoint(neighbors[j]):
            neighbors[i].add(j)
            neighbors[j].add(i)

    edges = [[i, j] for i in range(n) for j in sorted(neighbors[i]) if i < j]
    return {'num_nodes': n, 'edges': edges, 'hop_limit': 2, 'positions': positions,
            'shadow_loss': shadow_loss, 'feasibility_witness': witness}


def build_model(data: dict) -> pyscipopt.Model:
    if data['hop_limit'] != 2:
        raise ValueError('The relay model requires a hop limit of two.')
    n = data['num_nodes']
    neighbors = [set() for i in range(n)]
    for i, j in data['edges']:
        neighbors[i].add(j)
        neighbors[j].add(i)

    model = pyscipopt.Model('relay')
    x = [model.addVar(name=f'x_{k}', vtype='B', lb=0, ub=1) for k in range(n)]
    for i in range(n):
        for j in range(i + 1, n):
            if j in neighbors[i]:
                continue
            terms = [x[k] for k in sorted(neighbors[i] & neighbors[j])]
            if terms:
                model.addCons(pyscipopt.quicksum(terms) >= 1, name=f'cover_{i}_{j}')
            else:
                model.addCons(x[i] >= x[i] + 1, name=f'cover_{i}_{j}')
    model.setObjective(pyscipopt.quicksum(x), 'minimize')
    return model


def solution_from_model(data: dict, values: dict) -> dict:
    return {'relay_selected': [int(values[f'x_{k}'] >= 0.5) for k in range(data['num_nodes'])]}


def model_from_solution(data: dict, solution: dict) -> dict:
    selected = solution['relay_selected']
    return {f'x_{k}': selected[k] for k in range(data['num_nodes'])}
