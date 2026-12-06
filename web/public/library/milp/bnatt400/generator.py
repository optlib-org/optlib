import random
import pyscipopt


parameter_schema = [
    {'name': 'node_count', 'type': 'integer', 'default': 400, 'minimum': 8, 'maximum': 3200, 'role': 'size', 'description': 'Number of nodes in the Boolean network.'}
]

DATA_FIELDS = {
    'nodes': 'nodes[i] is the identifier i of the ith node, numbered consecutively from zero.',
    'regulators': 'regulators[i][j] is the node identifier supplying input bit j to node i, most significant bit first.',
    'truth_tables': 'truth_tables[i][a] is the output bit of node i for input pattern a. A node with k regulators has 2**k entries in binary counting order.'
}

SOLUTION_FIELDS = {
    'node_state': 'node_state[i] is the activation bit of node i in the singleton attractor, with 0 for low and 1 for high.'
}


def _regulatory_functions():
    tables = []
    for encoding in range(256):
        table = [(encoding >> a) & 1 for a in range(8)]
        if sum(table) != 4:
            continue
        if all(any(table[a] != table[a ^ bit] for a in range(8)) for bit in (4, 2, 1)):
            tables.append(table)
    return tables


def generate_data(seed: int, profile: dict) -> dict:
    rng = random.Random(seed)
    n = int(profile['node_count'])
    nodes = list(range(n))
    state = [rng.getrandbits(1) for i in nodes]
    witness = {f'x_{i}': state[i] for i in nodes}

    module_count = (n + 39) // 40
    width, extra = divmod(n, module_count)
    modules = []
    start = 0
    for m in range(module_count):
        stop = start + width + int(m < extra)
        modules.append(nodes[start:stop])
        start = stop

    external = [-1] * n
    if module_count > 1:
        signals = [rng.choice(module) for module in modules]
        for m, module in enumerate(modules):
            receivers = rng.sample(module, len(module) // 8)
            direction = rng.choice([-1, 1])
            for i in receivers:
                external[i] = signals[(m + direction) % module_count]
                direction = -direction

    regulators = []
    for module in modules:
        for i in module:
            local = [r for r in module if r != i]
            if external[i] == -1:
                inputs = rng.sample(local, 3)
            else:
                inputs = rng.sample(local, 2)
                inputs.append(external[i])
                rng.shuffle(inputs)
            regulators.append(inputs)

    functions = _regulatory_functions()
    truth_tables = []
    for i in nodes:
        pattern = 0
        for r in regulators[i]:
            pattern = 2 * pattern + state[r]
        table = rng.choice(functions)
        flip = table[pattern] ^ state[i]
        truth_tables.append([output ^ flip for output in table])

    for i in nodes:
        index = sum(witness[f'x_{r}'] << j for j, r in enumerate(reversed(regulators[i])))
        if truth_tables[i][index] != witness[f'x_{i}']:
            raise ValueError('The witness fails the synchronous update.')
    return {'nodes': nodes, 'regulators': regulators, 'truth_tables': truth_tables, 'feasibility_witness': witness}


def build_model(data: dict) -> pyscipopt.Model:
    model = pyscipopt.Model('singleton')
    x = [model.addVar(name=f'x_{i}', vtype='B', lb=0, ub=1) for i in data['nodes']]
    for i in data['nodes']:
        inputs = data['regulators'][i]
        for a, output in enumerate(data['truth_tables'][i]):
            terms = [x[i] if output else 1 - x[i]]
            for j, r in enumerate(inputs):
                bit = (a >> (len(inputs) - 1 - j)) & 1
                terms.append(1 - x[r] if bit else x[r])
            model.addCons(pyscipopt.quicksum(terms) >= 1, name=f'update_{i}_{a}')
    model.setObjective(0, 'minimize')
    return model


def solution_from_model(data: dict, values: dict) -> dict:
    return {'node_state': [int(round(values[f'x_{i}'])) for i in data['nodes']]}


def model_from_solution(data: dict, solution: dict) -> dict:
    return {f'x_{i}': solution['node_state'][i] for i in data['nodes']}
