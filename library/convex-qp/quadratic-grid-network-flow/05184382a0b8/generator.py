import math
from pyscipopt import Model, quicksum
from pyscipopt.recipes.nonlinear import set_nonlinear_objective


parameter_schema = [
    {'name': 'cycle_pairs', 'type': 'integer', 'default': 100, 'minimum': 1, 'maximum': 200, 'role': 'size', 'description': 'Number of pairs of cycles in each orientation.'}
]

DATA_FIELDS = {
    'cycle_count': 'Dimensionless number L of horizontal cycles and also of vertical cycles.',
    'log_condition': 'Dimensionless base-ten logarithmic span C of the cycle cost coefficients.',
    'bound_parameter': 'Perimeter lower bound R in flow units before the four corner overrides.',
    'nodes': 'One-based [row, column] grid coordinates ordered bottom to top, then left to right within each row.',
    'arcs': 'Directed [tail, head] pairs of grid coordinates in original SIF order. Position a-1 holds arc a.',
    'node_balances': 'Required net outflow in flow units at each node in nodes order.',
    'arc_lower_bounds': 'Final lower flow limits in flow units in arcs order. Null denotes negative infinity.',
    'arc_upper_bounds': 'Final upper flow limits in flow units in arcs order. Null denotes positive infinity.',
    'quadratic_costs': 'Direct squared-flow coefficients in cost units per squared flow unit in arcs order.'
}

SOLUTION_FIELDS = {
    'arc_flows': 'Signed flows in flow units on all original arcs in arcs order. Positive flow follows the stored orientation.'
}


def _retained(data):
    for p, (lo, hi) in enumerate(zip(data['arc_lower_bounds'], data['arc_upper_bounds'])):
        if lo != 0.0 or hi != 0.0:
            yield p


def generate_data(seed: int, profile: dict) -> dict:
    cycles = 2 * int(profile['cycle_pairs'])
    side = 2 * cycles + 2
    condition = 2.0
    perimeter_lower = 0.1
    beta = condition * 2.302585093 / (cycles - 1)
    cost = [0.01] + [0.01 * math.exp((k - 1) * beta) for k in range(1, cycles + 1)]

    nodes = [[i, j] for i in range(1, side + 1) for j in range(1, side + 1)]
    balances = [0.0] * len(nodes)
    balances[0], balances[-1] = 10.0, -10.0
    arcs = []
    for p, node in enumerate(nodes):
        i, j = node
        if j < side:
            arcs.append([node, nodes[p + 1]])
        if i < side:
            arcs.append([node, nodes[p + side]])

    n = len(arcs)
    h = n - 3 * cycles - 8
    corner = [h, n - cycles - 3, n - 1, n]
    lower, upper, costs, flows = [], [], [], []
    for a, (tail, head) in enumerate(arcs, 1):
        i, j = tail
        # A horizontal edge lies on row i and starts at column j. Transpose for a vertical edge.
        line, start = (i, j) if head[0] == i else (j, i)
        perimeter = line == 1 or line == side
        if perimeter:
            # Even starts are the one-edge ends of transverse rectangles.
            k = start // 2 if start % 2 == 0 else 0
        else:
            k = line // 2
        costs.append(cost[k])

        lo = hi = 0.0 if a % 3 == 0 else None
        if perimeter:
            lo, hi = perimeter_lower, None
        if a in corner:
            lo, hi = 4.0, 5.0
        lower.append(lo)
        upper.append(hi)
        flows.append(5.0 if perimeter else 0.0)

    if cycles > 2:
        # Traverse h upward, then turn along the top edge of the adjacent face.
        column = arcs[h - 1][0][1]
        if cycles % 3:
            opposite, bottom, top_column, turn = h - 2, h - 3, column - 1, -4.0
        else:
            opposite, bottom, top_column, turn = h + 2, h - 1, column, 4.0
        top = n - (side - 1) + top_column
        flows[h - 1] = 4.0
        flows[opposite - 1] = -4.0
        flows[bottom - 1] = -turn
        flows[top - 1] = 5.0 + turn

    data = {
        'cycle_count': cycles, 'log_condition': condition, 'bound_parameter': perimeter_lower,
        'nodes': nodes, 'arcs': arcs, 'node_balances': balances,
        'arc_lower_bounds': lower, 'arc_upper_bounds': upper, 'quadratic_costs': costs
    }
    data['feasibility_witness'] = model_from_solution(data, {'arc_flows': flows})
    return data


def build_model(data: dict) -> Model:
    model = Model('GRIDNETA')
    side = 2 * data['cycle_count'] + 2
    rows = [[] for _ in data['nodes']]
    variables = []
    for p in _retained(data):
        x = model.addVar(name=f'x_{p + 1}', vtype='C', lb=data['arc_lower_bounds'][p], ub=data['arc_upper_bounds'][p])
        variables.append((p, x))
        (i, j), (u, v) = data['arcs'][p]
        rows[(i - 1) * side + j - 1].append(x)
        rows[(u - 1) * side + v - 1].append(-x)
    for (i, j), terms, balance in zip(data['nodes'], rows, data['node_balances']):
        if terms:
            model.addCons(quicksum(terms) == balance, name=f'balance_{i}_{j}')
    objective = quicksum(data['quadratic_costs'][p] * x * x for p, x in variables)
    set_nonlinear_objective(model, objective, 'minimize')
    return model


def solution_from_model(data, values) -> dict:
    flows = [0.0] * len(data['arcs'])
    for p in _retained(data):
        flows[p] = float(values[f'x_{p + 1}'])
    return {'arc_flows': flows}


def model_from_solution(data, solution) -> dict:
    flows = solution['arc_flows']
    return {f'x_{p + 1}': float(flows[p]) for p in _retained(data)}
