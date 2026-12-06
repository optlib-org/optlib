import itertools
import math
import random

OBJECTIVE_SENSE = 'minimize'


def check_solution(data, solution):
    n = data['num_nodes']
    p = data['num_hubs']
    if not isinstance(solution, dict):
        return ['A solution must provide hub_open and assigned_hub arrays.']

    errors = []
    flags = [None] * n
    assignments = [None] * n
    for field, parsed in [('hub_open', flags), ('assigned_hub', assignments)]:
        values = solution.get(field)
        if not isinstance(values, (list, tuple)):
            errors.append(f'{field} must be an array with one entry per node.')
            continue
        if len(values) != n:
            errors.append(f'{field} has {len(values)} entries and must have exactly {n}.')
        for i in range(min(n, len(values))):
            value = values[i]
            if field == 'hub_open':
                if isinstance(value, (int, float)) and value in (0, 1):
                    parsed[i] = int(value)
                else:
                    errors.append(f'hub_open[{i}] must be binary.')
            else:
                integral = type(value) is int or (type(value) is float and value.is_integer())
                if integral and 0 <= value < n:
                    parsed[i] = int(value)
                else:
                    errors.append(f'assigned_hub[{i}] must identify one node in the range 0 through {n - 1}.')

    opened = flags.count(1)
    if opened > p or opened + flags.count(None) < p:
        errors.append(f'The hub indicators must select exactly {p} sites.')
    for i, hub in enumerate(assignments):
        if hub is None:
            continue
        if flags[hub] == 0:
            errors.append(f'Node {i} is assigned to closed site {hub}.')
        if flags[i] == 1 and hub != i:
            errors.append(f'Open hub {i} must be assigned to itself.')
    return errors


def solution_objective(data, solution):
    errors = check_solution(data, solution)
    if errors:
        raise ValueError(' '.join(errors))
    assigned = [int(hub) for hub in solution['assigned_hub']]
    costs = data['unit_costs']
    flows = data['od_flows']
    collection = data['collection_factor']
    transfer = data['transfer_factor']
    distribution = data['distribution_factor']
    inbound = [distribution * costs[hub][j] for j, hub in enumerate(assigned)]

    def pair_costs():
        for i, origin_hub in enumerate(assigned):
            pickup = collection * costs[i][origin_hub]
            hub_costs = costs[origin_hub]
            for j, destination_hub in enumerate(assigned):
                route_cost = pickup + transfer * hub_costs[destination_hub] + inbound[j]
                yield flows[i][j] * route_cost

    return math.fsum(pair_costs())


def random_solutions(data, seed, count):
    if count <= 0:
        return []
    n = data['num_nodes']
    p = data['num_hubs']
    nodes = range(n)
    if p == n:
        return [{'hub_open': [1] * n, 'assigned_hub': list(nodes)}]
    rng = random.Random(seed)
    results = []
    seen = set()

    def record(assigned):
        key = tuple(assigned)
        if key in seen:
            return False
        seen.add(key)
        flags = [int(i == hub) for i, hub in enumerate(assigned)]
        results.append({'hub_open': flags, 'assigned_hub': assigned})
        return True

    repeats = 0
    while len(results) < count and repeats < 16:
        hubs = rng.sample(nodes, p)
        opened = set(hubs)
        assigned = [i if i in opened else rng.choice(hubs) for i in nodes]
        repeats = 0 if record(assigned) else repeats + 1
    if len(results) == count:
        return results

    # Finish a nearly exhausted solution space without waiting for rare random draws.
    order = list(nodes)
    rng.shuffle(order)
    for hubs in itertools.combinations(order, p):
        opened = set(hubs)
        spokes = [i for i in order if i not in opened]
        for choices in itertools.product(hubs, repeat=len(spokes)):
            assigned = list(nodes)
            for i, hub in zip(spokes, choices):
                assigned[i] = hub
            record(assigned)
            if len(results) == count:
                return results
    return results
