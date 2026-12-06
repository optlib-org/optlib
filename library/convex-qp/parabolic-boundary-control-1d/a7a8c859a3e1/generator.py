from pyscipopt import Model, quicksum
from pyscipopt.recipes.nonlinear import set_nonlinear_objective


parameter_schema = [
    {'name': 'n', 'type': 'integer', 'default': 400, 'minimum': 3, 'maximum': 3200,
     'role': 'size', 'description': 'Number of equal spatial intervals and time steps.'}
]

DATA_FIELDS = {
    'n': 'Number of equal spatial intervals on the unit rod, with nodes j=0,...,n.',
    'm': 'Number of equal time steps from time zero to t, with levels i=0,...,m.',
    't': 'Terminal time in model time units.',
    'dx': 'Width of each spatial interval in model length units.',
    'dt': 'Duration of each time step in model time units.',
    'a': 'Control penalty weight converting integrated squared control into terminal tracking cost units.',
    'yt': 'yt[j] is the target terminal temperature in state units at node j=0,...,n, ordered from left to right.',
    'ic': 'ic[j] is the prescribed initial temperature in state units at node j=0,...,n, ordered from left to right.',
    'control_lower_bound': 'Inclusive lower limit in control units at every positive time level.',
    'control_upper_bound': 'Inclusive upper limit in control units at every positive time level.'
}

SOLUTION_FIELDS = {
    'state': 'state[i][j] is temperature in state units at time i*dt and position j*dx, for i=0,...,m and j=0,...,n. Row zero is the prescribed initial profile.',
    'boundary_control': 'boundary_control[i-1] is the right-endpoint control in control units at time i*dt, for i=1,...,m.'
}


def generate_data(seed: int, profile: dict) -> dict:
    n = int(profile['n'])
    m = n
    t = 1.58
    dx = 1.0 / n
    ic = [0.0] * (n + 1)
    witness = {}
    for i in range(1, m + 1):
        witness[f'u_{i}'] = 0.0
        for j in range(n + 1):
            witness[f'y_{i}_{j}'] = ic[j]
    return {
        'n': n, 'm': m, 't': t, 'dx': dx, 'dt': t / m, 'a': 0.001,
        'yt': [0.5 * (1.0 - (j * dx) ** 2) for j in range(n + 1)],
        'ic': ic, 'control_lower_bound': -1.0, 'control_upper_bound': 1.0,
        'feasibility_witness': witness
    }


def build_model(data: dict) -> Model:
    model = Model('cont5')
    n, m = data['n'], data['m']
    dx, dt = data['dx'], data['dt']
    r = dt / (2.0 * dx ** 2)
    previous = data['ic']
    controls = []
    for i in range(m):
        k = i + 1
        current = [model.addVar(name=f'y_{k}_{j}', vtype='C', lb=None, ub=None)
                   for j in range(n + 1)]
        control = model.addVar(name=f'u_{k}', vtype='C',
                               lb=data['control_lower_bound'], ub=data['control_upper_bound'])
        controls.append(control)
        for j in range(1, n):
            old_diff = previous[j-1] - 2 * previous[j] + previous[j+1]
            new_diff = current[j-1] - 2 * current[j] + current[j+1]
            model.addCons(current[j] - previous[j] == r * (old_diff + new_diff),
                          name=f'diffusion_{i}_{j}')
        model.addCons(3 * current[0] - 4 * current[1] + current[2] == 0,
                      name=f'insulation_{k}')
        model.addCons(3 * current[n] - 4 * current[n-1] + current[n-2]
                      == 2 * dx * (control - current[n]), name=f'robin_{k}')
        previous = current

    tracking = quicksum((1 if j == 0 or j == n else 2) * (previous[j] - data['yt'][j]) ** 2
                        for j in range(n + 1))
    effort = quicksum((1 if i == m else 2) * u ** 2 for i, u in enumerate(controls, 1))
    objective = (dx / 4) * tracking + (data['a'] * dt / 4) * effort
    set_nonlinear_objective(model, objective, 'minimize')
    return model


def solution_from_model(data, values) -> dict:
    state = [list(data['ic'])]
    controls = []
    for i in range(1, data['m'] + 1):
        state.append([float(values[f'y_{i}_{j}']) for j in range(data['n'] + 1)])
        controls.append(float(values[f'u_{i}']))
    return {'state': state, 'boundary_control': controls}


def model_from_solution(data, solution) -> dict:
    values = {}
    for i in range(1, data['m'] + 1):
        values[f'u_{i}'] = float(solution['boundary_control'][i-1])
        for j in range(data['n'] + 1):
            values[f'y_{i}_{j}'] = float(solution['state'][i][j])
    return values
