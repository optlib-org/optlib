import math
import random
import numpy as np
from pyscipopt import Model, quicksum
from pyscipopt.recipes.nonlinear import set_nonlinear_objective


parameter_schema = [
    {'name': 'horizon', 'type': 'integer', 'default': 20, 'minimum': 2, 'maximum': 160, 'role': 'size', 'description': 'Number of predicted input stages.'},
    {'name': 'wall_half_distance', 'type': 'number', 'default': 0.5, 'minimum': 0.4, 'maximum': 0.6, 'role': 'difficulty', 'description': 'Distance from the centre to each wall in m.'},
    {'name': 'wall_stiffness', 'type': 'number', 'default': 100, 'minimum': 80, 'maximum': 120, 'role': 'data', 'description': 'Common wall stiffness in N/m.'},
    {'name': 'wall_damping', 'type': 'number', 'default': 10, 'minimum': 8, 'maximum': 12, 'role': 'data', 'description': 'Common wall damping in N s/m.'},
    {'name': 'noise_level', 'type': 'integer', 'default': 0, 'minimum': 0, 'maximum': 3, 'role': 'data', 'description': 'Index into the scales [0, 0.001, 0.003, 0.01].'},
    {'name': 'published_push', 'type': 'boolean', 'default': False, 'minimum': False, 'maximum': True, 'role': 'data', 'description': 'Select the published push as the initial measurement.'}
]

DATA_FIELDS = {
    'horizon': 'Number T of sampling intervals, with input stages 0 through T-1 and state times 0 through T.',
    'current_state': 'Measured [cart position, pole angle from upright, cart velocity, angular velocity] in [m, rad, m/s, rad/s].',
    'cart_mass': 'Mass of the cart in kg.',
    'pole_mass': 'Mass of the pole in kg.',
    'gravity': 'Gravitational acceleration in m/s^2.',
    'pole_length': 'Length of the pole in m.',
    'sample_time': 'Duration of one explicit Euler step in s.',
    'wall_half_distance': 'Distance d in m from the track centre to either wall, with wall 2 at -d and wall 3 at +d.',
    'wall_stiffness': 'Spring stiffness of each wall in N/m.',
    'wall_damping': 'Viscous damping coefficient of each wall in N s/m.',
    'state_bounds': 'Absolute state limits ordered as [cart position, pole angle, cart velocity, angular velocity] in [m, rad, m/s, rad/s].',
    'cart_force_limit': 'Maximum absolute actuated cart force in N.',
    'noise_scale': 'Dimensionless multiplier of each state bound for the corresponding disturbance standard deviation.',
    'model_error': 'Additive plant error [applied trial step 0 through 49][state component], ordered as current_state and in the same units.'
}

SOLUTION_FIELDS = {
    'state': 'Predicted [state time 0 through T][component] in current_state order and units.',
    'cart_force': 'Actuated cart force in N at each input stage, positive towards the right.',
    'wall_force': 'Nonnegative reaction magnitude in N at [input stage][wall], ordered left then right.',
    'penetration_indicator': 'Binary penetration selector at [input stage][wall], ordered left then right, with one selecting nonnegative penetration.',
    'force_indicator': 'Binary spring-damper selector at [input stage][wall], ordered left then right, with one selecting nonnegative spring-damper force.'
}


def _plant(data):
    mc, mp = data['cart_mass'], data['pole_mass']
    h, g, length = data['sample_time'], data['gravity'], data['pole_length']
    A = np.eye(4)
    A[0, 2] = A[1, 3] = h
    A[2, 1] = h * mp * g / mc
    A[3, 1] = h * (mc + mp) * g / (mc * length)
    B = np.array([0.0, 0.0, h / mc, h / (mc * length)])
    return A, B, h / (mp * length)


def _regulator(data, A, B):
    identity = np.eye(4)
    P = identity.copy()
    while True:
        K = (B @ P @ A) / (1.0 + B @ P @ B)
        F = A - np.outer(B, K)
        updated = identity + np.outer(K, K) + F.T @ P @ F
        updated = (updated + updated.T) * 0.5
        change = np.max(np.abs(updated - P))
        P = updated
        if change <= 1e-13 * np.max(np.abs(P)):
            break
    K = (B @ P @ A) / (1.0 + B @ P @ B)
    F = A - np.outer(B, K)
    bounds = np.array(data['state_bounds'])
    tip = [1.0, -data['pole_length'], 0.0, 0.0]
    positive = np.vstack((identity, K, tip))
    limits = np.array([*bounds, data['cart_force_limit'], data['wall_half_distance']] * 2)
    rows = np.vstack((positive, -positive))
    blocks = [rows]
    rows = rows @ F
    while np.any(np.abs(rows) @ bounds > limits):
        blocks.append(rows)
        rows = rows @ F
    return P, K, F, blocks, limits


def _wall(data, state, side):
    p, theta, v, omega = state
    length = data['pole_length']
    delta = side * (p - length * theta) - data['wall_half_distance']
    rate = side * (v - length * omega)
    return delta, data['wall_stiffness'] * delta + data['wall_damping'] * rate


def _stage(data, state, force, loaded_wall):
    reactions, penetration_bits, force_bits = [], [], []
    for wall, side in ((2, -1), (3, 1)):
        delta, spring = _wall(data, state, side)
        if wall == loaded_wall:
            if delta < 0 or spring < 0:
                return None
            reaction, z, y = float(spring), 1, 1
        else:
            z, y = int(delta > 0), int(spring > 0)
            if z and y:
                return None
            reaction = 0.0
        reactions.append(reaction)
        penetration_bits.append(z)
        force_bits.append(y)
    return [state.tolist(), float(force), reactions, penetration_bits, force_bits]


def _synthetic_start(data, rng):
    T = data['horizon']
    bounds = np.array(data['state_bounds'])
    A, B, gain = _plant(data)
    _, K, F, blocks, limits = _regulator(data, A, B)
    direction = np.array([rng.uniform(-b, b) for b in data['state_bounds']])
    gauge = max(float(np.max((rows @ direction) / limits)) for rows in blocks)
    fraction = rng.uniform(0.60, 0.95)
    endpoint = direction * (fraction / gauge) if gauge > 0 else direction

    stiffness, damping = data['wall_stiffness'], data['wall_damping']
    length, distance = data['pole_length'], data['wall_half_distance']
    spring_row = np.array([stiffness, -length * stiffness, damping, -length * damping])
    modes = []
    for wall, side in ((0, 0), (2, -1), (3, 1)):
        matrix = A.copy()
        offset = np.zeros(4)
        if wall:
            matrix[3] = matrix[3] + gain * spring_row
            offset[3] = -gain * side * stiffness * distance
        if np.linalg.matrix_rank(matrix) == 4:
            modes.append((wall, np.linalg.inv(matrix), offset))

    earliest = endpoint
    stages = []
    force_limit = data['cart_force_limit']
    for _ in range(min(T, 20)):
        force = rng.uniform(-force_limit, force_limit)
        for wall, inverse, offset in modes:
            previous = inverse @ (earliest - B * force - offset)
            if np.any(np.abs(previous) > bounds):
                continue
            stage = _stage(data, previous, force, wall)
            if stage is not None:
                stages.append(stage)
                earliest = previous
                break
        else:
            break
    stages.reverse()
    state = endpoint
    for _ in range(T - len(stages)):
        stages.append(_stage(data, state, -(K @ state), 0))
        state = F @ state
    solution = {
        'state': [stage[0] for stage in stages] + [state.tolist()],
        'cart_force': [stage[1] for stage in stages],
        'wall_force': [stage[2] for stage in stages],
        'penetration_indicator': [stage[3] for stage in stages],
        'force_indicator': [stage[4] for stage in stages]
    }
    return earliest.tolist(), model_from_solution(data, solution)


def generate_data(seed: int, profile: dict) -> dict:
    rng = random.Random(seed)
    distance = float(profile['wall_half_distance'])
    scale = [0.0, 0.001, 0.003, 0.01][int(profile['noise_level'])]
    bounds = [distance, math.pi / 10.0, 1.0, 1.0]
    data = {
        'horizon': int(profile['horizon']), 'current_state': [0.0, 0.0, 1.0, 0.0],
        'cart_mass': 1.0, 'pole_mass': 1.0, 'gravity': 10.0, 'pole_length': 1.0,
        'sample_time': 0.05, 'cart_force_limit': 1.0, 'wall_half_distance': distance,
        'wall_stiffness': float(profile['wall_stiffness']),
        'wall_damping': float(profile['wall_damping']), 'state_bounds': bounds,
        'noise_scale': scale,
        'model_error': [[rng.gauss(0.0, scale * b) if scale else 0.0 for b in bounds] for _ in range(50)]
    }
    if not profile['published_push']:
        data['current_state'], data['feasibility_witness'] = _synthetic_start(data, rng)
    return data


def next_instance(data, solution, step):
    '''Advance one applied trial step using the first successor of the optimized trajectory.'''
    if not 0 <= step < len(data['model_error']):
        raise IndexError('Trial step outside the disturbance sequence')
    updated = {key: data[key] for key in DATA_FIELDS}
    updated['current_state'] = [float(x + e) for x, e in zip(solution['state'][1], data['model_error'][step])]
    return updated


def _linear(coefficients, variables):
    return quicksum(float(c) * v for c, v in zip(coefficients, variables) if c != 0.0)


def build_model(data: dict) -> Model:
    model = Model('cartpole')
    T = data['horizon']
    b = data['state_bounds']
    length, distance = data['pole_length'], data['wall_half_distance']
    stiffness, damping = data['wall_stiffness'], data['wall_damping']
    delta_lo = -b[0] - length * b[1] - distance
    delta_hi = b[0] + length * b[1] - distance
    rate_hi = b[2] + length * b[3]
    spring_lo = stiffness * delta_lo - damping * rate_hi
    spring_hi = stiffness * delta_hi + damping * rate_hi
    force_limit = data['cart_force_limit']
    A, B, gain = _plant(data)
    P, _, _, blocks, limits = _regulator(data, A, B)

    x = [[model.addVar(name=f'x_{t}_{j}', vtype='C', lb=-b[j], ub=b[j]) for j in range(4)] for t in range(T + 1)]
    for j in range(4):
        model.addCons(x[0][j] == data['current_state'][j], name=f'initial_{j}')
    stage_costs = []
    for t in range(T):
        u = model.addVar(name=f'u_{t}', vtype='C', lb=-force_limit, ub=force_limit)
        reactions = []
        for i, side in ((2, -1), (3, 1)):
            w = model.addVar(name=f'w_{t}_{i}', vtype='C', lb=0.0, ub=spring_hi)
            z = model.addVar(name=f'z_{t}_{i}', vtype='B', lb=0, ub=1)
            y = model.addVar(name=f'y_{t}_{i}', vtype='B', lb=0, ub=1)
            delta, spring = _wall(data, x[t], side)
            model.addCons(delta >= delta_lo * (1 - z), name=f'penetration_{t}_{i}_0')
            model.addCons(delta <= delta_hi * z, name=f'penetration_{t}_{i}_1')
            model.addCons(spring >= spring_lo * (1 - y), name=f'forcebranch_{t}_{i}_0')
            model.addCons(spring <= spring_hi * y, name=f'forcebranch_{t}_{i}_1')
            model.addCons(w <= spring_hi * z, name=f'contact_{t}_{i}_0')
            model.addCons(w <= spring_hi * y, name=f'contact_{t}_{i}_1')
            model.addCons(w - spring >= damping * rate_hi * (z - 1), name=f'reaction_{t}_{i}_0')
            model.addCons(w - spring <= spring_lo * (y - 1), name=f'reaction_{t}_{i}_1')
            reactions.append(w)
        for j in range(4):
            successor = _linear(A[j], x[t]) + float(B[j]) * u
            if j == 3:
                successor = successor + gain * (reactions[1] - reactions[0])
            model.addCons(x[t + 1][j] == successor, name=f'dynamics_{t}_{j}')
        stage_costs.append(quicksum(v * v for v in x[t]) + u * u)
    for k, rows in enumerate(blocks):
        for a, row in enumerate(rows):
            model.addCons(_linear(row, x[T]) <= float(limits[a]), name=f'terminal_{k}_{a}')
    terminal_cost = quicksum(float(P[i, j]) * x[T][i] * x[T][j] for i in range(4) for j in range(4))
    set_nonlinear_objective(model, quicksum(stage_costs) + terminal_cost, 'minimize')
    return model


def solution_from_model(data, values) -> dict:
    T = data['horizon']
    solution = {
        'state': [[float(values[f'x_{t}_{j}']) for j in range(4)] for t in range(T + 1)],
        'cart_force': [float(values[f'u_{t}']) for t in range(T)]
    }
    for key, family in (('wall_force', 'w'), ('penetration_indicator', 'z'), ('force_indicator', 'y')):
        rows = [[float(values[f'{family}_{t}_{i}']) for i in (2, 3)] for t in range(T)]
        solution[key] = rows if family == 'w' else [[round(v) for v in row] for row in rows]
    return solution


def model_from_solution(data, solution) -> dict:
    T = data['horizon']
    values = {f'x_{t}_{j}': solution['state'][t][j] for t in range(T + 1) for j in range(4)}
    for t in range(T):
        values[f'u_{t}'] = solution['cart_force'][t]
        for i in (2, 3):
            values[f'w_{t}_{i}'] = solution['wall_force'][t][i - 2]
            values[f'z_{t}_{i}'] = solution['penetration_indicator'][t][i - 2]
            values[f'y_{t}_{i}'] = solution['force_indicator'][t][i - 2]
    return values
