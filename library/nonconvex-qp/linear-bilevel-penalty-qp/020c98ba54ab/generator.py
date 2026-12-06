import random
from pyscipopt import Model, quicksum
from pyscipopt.recipes.nonlinear import set_nonlinear_objective


parameter_schema = {
    'n_x': {'type': 'integer', 'minimum': 1, 'maximum': 256, 'default': 32},
    'm_2': {'type': 'integer', 'minimum': 2, 'maximum': 256, 'default': 32},
}

DATA_FIELDS = {
    'n_x': 'Number of leader decisions, indexed by j from 1 to n_x.',
    'n_y': 'Number of follower activities, indexed by k from 1 to n_y.',
    'm_1': 'Number of leader inequality rows, indexed by i from 1 to m_1.',
    'm_2': 'Number of follower resource rows, indexed by r from 1 to m_2, excluding nonnegativity.',
    'a_1': 'Row i at position i-1 lists sorted [j, coefficient] pairs in row-i units per unit of x_j. Omitted coefficients are zero.',
    'b_1': 'Entry i-1 is the upper limit of leader row i in row-i units.',
    'a_2': 'Entry [r-1][j-1] is resource r consumed per unit of x_j. A negative value releases capacity.',
    'b_2_matrix': 'Row r at position r-1 lists sorted one-based activity indices k consuming one unit of resource r per unit of y_k. Other activities consume zero.',
    'b_2': 'Entry r-1 is the capacity of resource r before the leader acts, in resource-r units.',
    'c_1': 'Entry j-1 is leader cost per unit of decision x_j.',
    'd_1': 'Entry k-1 is leader cost per unit of activity y_k.',
    'd_2': 'Entry k-1 is follower cost per unit of activity y_k. Negative costs represent rewards.',
    'mu': 'Exact penalty weight in leader-cost units per follower-cost unit.',
}

SOLUTION_FIELDS = {
    'x': 'Entry j-1 is the nonnegative quantity of leader decision j.',
    'y': 'Entry k-1 is the nonnegative quantity of follower activity k.',
    'u': 'Entry r-1 is the nonnegative dual price of resource r in follower-cost units per resource-r unit.',
}


def model_from_solution(data: dict, solution: dict) -> dict:
    return {f'{family}_{i}': value for family in SOLUTION_FIELDS
            for i, value in enumerate(solution[family], 1)}


def solution_from_model(data: dict, values: dict) -> dict:
    sizes = {'x': data['n_x'], 'y': data['n_y'], 'u': data['m_2']}
    return {family: [values[f'{family}_{i}'] for i in range(1, count + 1)]
            for family, count in sizes.items()}


def generate_data(seed: int, profile: dict) -> dict:
    rng = random.Random(seed)
    nx = int(profile['n_x'])
    resources = int(profile['m_2'])
    planted_x = [0.5] * nx
    budget = sum(planted_x)
    height = 1 + budget
    unit_rows = [[[j, 1]] for j in range(1, nx + 1)]
    shared_row = [[j, 1] for j in range(1, nx + 1)]
    a1 = unit_rows + [shared_row]

    starts = [rng.randrange(resources) for _ in range(nx)]
    a2 = [[1 if (r - start) % resources < resources // 2 else -1 for start in starts]
          for r in range(resources)]
    b2 = [height + sum(a * x for a, x in zip(row, planted_x)) for row in a2]

    # Activity spans are half-open in zero-based resource positions.
    spans = [[r, r + 1] for r in range(resources)]
    for _ in range(resources):
        length = rng.randint(2, resources)
        start = rng.randrange(resources - length + 1)
        spans.append([start, start + length])
    spans.extend([[0, resources], [0, resources]])
    ny = len(spans)
    planted_y = [0] * ny
    planted_y[-2] = height
    planted_u = [rng.randint(2, 5) for _ in range(resources)]
    discounts = ([rng.randint(0, 1) for _ in range(resources)]
                 + [rng.randint(0, 2) for _ in range(resources)] + [0, 0])
    resource_rows = [[] for _ in range(resources)]
    d2 = []
    for k, (start, stop) in enumerate(spans):
        for r in range(start, stop):
            resource_rows[r].append(k + 1)
        d2.append(discounts[k] - sum(planted_u[start:stop]))

    c1 = [rng.randint(-3, 3) for _ in range(nx)]
    d1 = [rng.randint(-4, 4) for _ in range(ny - 2)] + [2, 1]
    data = {
        'n_x': nx, 'n_y': ny, 'm_1': len(a1), 'm_2': resources,
        'a_1': a1, 'b_1': [1] * nx + [budget], 'a_2': a2,
        'b_2_matrix': resource_rows, 'b_2': b2,
        'c_1': c1, 'd_1': d1, 'd_2': d2, 'mu': 1 + sum(abs(c) for c in d1),
    }
    planted = {'x': planted_x, 'y': planted_y, 'u': planted_u}
    data['feasibility_witness'] = model_from_solution(data, planted)
    return data


def build_model(data: dict) -> Model:
    model = Model('BilevelPenalty')
    a2 = data['a_2']
    b2 = data['b_2']
    rows = data['b_2_matrix']
    d2 = data['d_2']
    activity_rows = [[] for _ in range(data['n_y'])]
    for r, row in enumerate(rows):
        for k in row:
            activity_rows[k - 1].append(r)
    capacity_ub = [limit + sum(max(0, -a) for a in row) for limit, row in zip(b2, a2)]

    x = [model.addVar(name=f'x_{j}', vtype='C', lb=0, ub=1)
         for j in range(1, data['n_x'] + 1)]
    y = [model.addVar(name=f'y_{k}', vtype='C', lb=0, ub=min(capacity_ub[r] for r in used))
         for k, used in enumerate(activity_rows, 1)]
    u = [model.addVar(name=f'u_{r}', vtype='C', lb=0, ub=max(-d2[k - 1] for k in row))
         for r, row in enumerate(rows, 1)]

    for i, row in enumerate(data['a_1']):
        model.addCons(quicksum(a * x[j - 1] for j, a in row) <= data['b_1'][i],
                      name=f'leader_{i + 1}')
    shifts = [quicksum(a * var for a, var in zip(row, x)) for row in a2]
    for r, row in enumerate(rows):
        model.addCons(shifts[r] + quicksum(y[k - 1] for k in row) <= b2[r],
                      name=f'capacity_{r + 1}')
    for k, used in enumerate(activity_rows):
        model.addCons(quicksum(u[r] for r in used) >= -d2[k], name=f'dual_{k + 1}')

    leader_cost = (quicksum(c * var for c, var in zip(data['c_1'], x))
                   + quicksum(d * var for d, var in zip(data['d_1'], y)))
    gap = (quicksum(d * var for d, var in zip(d2, y))
           + quicksum(u[r] * (b2[r] - shifts[r]) for r in range(data['m_2'])))
    set_nonlinear_objective(model, leader_cost + data['mu'] * gap, 'minimize')
    return model
