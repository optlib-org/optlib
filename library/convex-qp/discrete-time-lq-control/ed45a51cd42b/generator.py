from pyscipopt import Model, quicksum
from pyscipopt.recipes.nonlinear import set_nonlinear_objective


parameter_schema = {
    'num_periods': {'type': 'integer', 'role': 'size', 'default': 200000, 'minimum': 2, 'maximum': 200000}
}

DATA_FIELDS = {
    'num_periods': 'Number N of state periods, from period 1 through period N, spanning N-1 control intervals.',
    'step_size': 'Duration h = 1/N of each control interval in model time units.',
    'initial_state': 'Entry [i] is the fixed period-1 value of state component i+1 in its state units.',
    'state_transition_matrix': 'Entry [i][j] maps current component j+1 to successor component i+1, in successor units per current unit.',
    'control_input_vector': 'Entry [i] is the change in successor component i+1 per unit of control.',
    'state_cost_weights': 'Entry [i] weights squared successor component i+1, in cost per model time unit per squared component unit.',
    'control_cost_weight': 'Weight on squared interval control, in cost per model time unit per squared control unit.',
    'stage_cost_multiplier': 'Common factor h/2 in model time units multiplying the weighted cost on each interval.'
}

SOLUTION_FIELDS = {
    'state': 'Entry [t-1][i-1] is the real value of component i at period t, for t from 1 through N and i from 1 through 2.',
    'control': 'Entry [t-1] is the real scalar control applied from period t to period t+1, for t from 1 through N-1.'
}


def _successor_component(row, gain, state, control):
    value = row[0] * state[0] + row[1] * state[1]
    return value + gain * control if gain else value


def generate_data(seed: int, profile: dict) -> dict:
    n = int(profile['num_periods'])
    h = 1.0 / n
    data = {
        'num_periods': n,
        'step_size': h,
        'initial_state': [15.0, 5.0],
        'state_transition_matrix': [[1.0, h], [-h, 1.0]],
        'control_input_vector': [0.0, h],
        'state_cost_weights': [2.0, 1.0],
        'control_cost_weight': 6.0,
        'stage_cost_multiplier': h / 2.0
    }
    matrix = data['state_transition_matrix']
    gain = data['control_input_vector']
    state = data['initial_state']
    witness = {'y_1_1': state[0], 'y_1_2': state[1]}
    action = 0.0
    for t in range(2, n + 1):
        state = [_successor_component(matrix[i], gain[i], state, action) for i in range(2)]
        witness[f'y_{t}_1'] = state[0]
        witness[f'y_{t}_2'] = state[1]
    for t in range(1, n):
        witness[f'u_{t}'] = action
    data['feasibility_witness'] = witness
    return data


def build_model(data: dict) -> Model:
    model = Model('DTOC3')
    n = data['num_periods']
    initial = data['initial_state']
    matrix = data['state_transition_matrix']
    gain = data['control_input_vector']
    y = []
    for t in range(n):
        row = []
        for i in range(2):
            bound = initial[i] if t == 0 else None
            row.append(model.addVar(name=f'y_{t+1}_{i+1}', vtype='C', lb=bound, ub=bound))
        y.append(row)
    u = [model.addVar(name=f'u_{t+1}', vtype='C', lb=None, ub=None) for t in range(n - 1)]
    for t in range(n - 1):
        for i in range(2):
            successor = _successor_component(matrix[i], gain[i], y[t], u[t])
            model.addCons(y[t+1][i] == successor, name=f'transition_{t+1}_{i+1}')

    q1, q2 = data['state_cost_weights']
    r = data['control_cost_weight']
    objective = data['stage_cost_multiplier'] * quicksum(
        q1 * y[t+1][0]**2 + q2 * y[t+1][1]**2 + r * u[t]**2
        for t in range(n - 1)
    )
    set_nonlinear_objective(model, objective, 'minimize')
    return model


def solution_from_model(data: dict, values: dict) -> dict:
    n = data['num_periods']
    return {
        'state': [[float(values[f'y_{t}_{i}']) for i in (1, 2)] for t in range(1, n + 1)],
        'control': [float(values[f'u_{t}']) for t in range(1, n)]
    }


def model_from_solution(data: dict, solution: dict) -> dict:
    n = data['num_periods']
    values = {f'y_{t+1}_{i+1}': float(solution['state'][t][i]) for t in range(n) for i in range(2)}
    values.update({f'u_{t+1}': float(solution['control'][t]) for t in range(n - 1)})
    return values
