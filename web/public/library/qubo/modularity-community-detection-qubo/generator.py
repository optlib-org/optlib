import random
from pyscipopt import Model, quicksum
from pyscipopt.recipes.nonlinear import set_nonlinear_objective


parameter_schema = [
    {'name': 'num_nodes', 'type': 'integer', 'default': 34, 'minimum': 20, 'maximum': 480, 'role': 'size', 'description': 'Number of nodes in the synthetic network.'},
    {'name': 'max_communities', 'type': 'integer', 'default': 4, 'minimum': 2, 'maximum': 8, 'role': 'difficulty', 'description': 'Number of available community labels.'},
    {'name': 'mixing_ratio', 'type': 'number', 'default': 0.3, 'minimum': 0.1, 'maximum': 0.8, 'role': 'difficulty', 'description': 'Between-group friendship probability divided by within-group friendship probability.'}
]

DATA_FIELDS = {
    'num_nodes': 'Number n of graph nodes, indexed from 1 through n.',
    'adjacency_matrix': 'Symmetric node-by-node array whose entry [i-1][h-1] is the edge weight between nodes i and h in network weight units, with zero for self-pairs and absent edges.',
    'max_communities': 'Number k of available community labels, indexed from 1 through k, including unused labels.',
    'penalty_strength': 'Common positive penalty magnitude in unnormalized modularity-score units per unit of squared membership-count violation.'
}

SOLUTION_FIELDS = {
    'membership': 'Binary node-by-label array whose entry [i-1][j-1] is 1 when node i belongs to label j and 0 otherwise.'
}


def _bit_name(i, j):
    return f'x_{i + 1}_{j + 1}'


def _modularity_matrix(adjacency):
    degrees = [sum(row) for row in adjacency]
    total = sum(degrees)
    return [[weight - degrees[i] * degrees[h] / total for h, weight in enumerate(row)]
            for i, row in enumerate(adjacency)]


def generate_data(seed: int, profile: dict) -> dict:
    rng = random.Random(seed)
    n = int(profile['num_nodes'])
    k = int(profile['max_communities'])
    ratio = float(profile['mixing_ratio'])
    witness = {_bit_name(i, j): int(j == 0) for i in range(n) for j in range(k)}

    # Synthetic ties follow balanced planted groups at the Zachary mean degree.
    block_count = min(8, n // 10)
    base, extra = divmod(n, block_count)
    sizes = [base + int(b < extra) for b in range(block_count)]
    group = [b for b, size in enumerate(sizes) for _ in range(size)]
    within = sum(size * (size - 1) // 2 for size in sizes)
    across = n * (n - 1) // 2 - within
    p_in = (78 * n / 34) / (within + ratio * across)
    p_out = ratio * p_in

    adjacency = [[0] * n for _ in range(n)]
    for i in range(n):
        for h in range(i + 1, n):
            probability = p_in if group[i] == group[h] else p_out
            if rng.random() < probability:
                adjacency[i][h] = adjacency[h][i] = 1
    if not any(any(row) for row in adjacency):
        pairs = [[i, h] for i in range(n) for h in range(i + 1, n) if group[i] == group[h]]
        i, h = rng.choice(pairs)
        adjacency[i][h] = adjacency[h][i] = 1

    # This graph-specific tuning rule exceeds the modularity cost of any one-bit repair.
    matrix = _modularity_matrix(adjacency)
    gamma = 1 + max(abs(row[i]) + 2 * sum(abs(v) for h, v in enumerate(row) if h != i)
                    for i, row in enumerate(matrix))
    return {'num_nodes': n, 'adjacency_matrix': adjacency, 'max_communities': k,
            'penalty_strength': gamma, 'feasibility_witness': witness}


def build_model(data: dict) -> Model:
    n = data['num_nodes']
    k = data['max_communities']
    gamma = data['penalty_strength']
    matrix = _modularity_matrix(data['adjacency_matrix'])
    model = Model('modularity')
    columns = [[model.addVar(name=_bit_name(i, j), vtype='B', lb=0, ub=1)
                for i in range(n)] for j in range(k)]

    # For binary bits, the negative squared violation contributes +gamma to each diagonal.
    diagonal = quicksum((matrix[i][i] + gamma) * column[i] * column[i]
                        for column in columns for i in range(n))
    same_label = quicksum(2 * row[h] * column[i] * column[h]
                          for column in columns for i, row in enumerate(matrix)
                          for h in range(i + 1, n) if row[h] != 0)
    label_overlap = quicksum(columns[j][i] * columns[t][i]
                             for i in range(n) for j in range(k) for t in range(j + 1, k))
    objective = diagonal + same_label - 2 * gamma * label_overlap - n * gamma
    set_nonlinear_objective(model, objective, 'maximize')
    return model


def solution_from_model(data, values) -> dict:
    return {'membership': [[int(round(values[_bit_name(i, j)]))
                            for j in range(data['max_communities'])]
                           for i in range(data['num_nodes'])]}


def model_from_solution(data, solution) -> dict:
    membership = solution['membership']
    return {_bit_name(i, j): membership[i][j]
            for i in range(data['num_nodes']) for j in range(data['max_communities'])}
