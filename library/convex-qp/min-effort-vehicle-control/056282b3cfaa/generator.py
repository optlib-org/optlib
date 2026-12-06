from pyscipopt import Model, quicksum
from pyscipopt.recipes.nonlinear import set_nonlinear_objective


parameter_schema = [
    {'name': 'num_grid_points', 'type': 'integer', 'default': 5001, 'minimum': 3, 'maximum': 40008, 'role': 'size', 'description': 'Number of uniform time nodes including departure and arrival.'}
]

DATA_FIELDS = {
    'num_grid_points': 'Dimensionless count of time nodes including both endpoints, ordered from departure to arrival.',
    'initial_time': 'Departure time in model time units.',
    'final_time': 'Arrival time in model time units.',
    'stepsize': 'Duration of each interval between consecutive nodes in model time units.',
    'initial_position': 'Initial position in model length units, indexed by axis i in SIF order 1, 2, 3.',
    'initial_velocity': 'Initial velocity in model length units per time unit, indexed by axis i in SIF order 1, 2, 3.',
    'acceleration_lower_bound': 'Minimum acceleration component on every axis and node in model length units per squared time unit.',
    'acceleration_upper_bound': 'Maximum acceleration component on every axis and node in model length units per squared time unit.'
}

SOLUTION_FIELDS = {
    'position': 'position[i][k] is the position in model length units on axis i at time node k.',
    'velocity': 'velocity[i][k] is the velocity in model length units per time unit on axis i at time node k.',
    'acceleration': 'acceleration[i][k] is the acceleration in model length units per squared time unit on axis i at time node k.'
}

_FAMILIES = {'position': 'p', 'velocity': 'v', 'acceleration': 'a'}


def generate_data(seed: int, profile: dict) -> dict:
    count = int(profile['num_grid_points'])
    n = count - 1
    data = {
        'num_grid_points': count,
        'initial_time': 0.0,
        'final_time': 1000.0,
        'initial_position': [1000.0, 1000.0, 1000.0],
        'initial_velocity': [-10.0, 10.0, -10.0],
        'acceleration_lower_bound': -1.0,
        'acceleration_upper_bound': 1.0
    }
    duration = data['final_time'] - data['initial_time']
    h = duration / n
    data['stepsize'] = h
    witness = {}
    for i in range(3):
        position = data['initial_position'][i]
        initial_v = data['initial_velocity'][i]
        c = 6.0 * (-position / duration - initial_v / 2.0) / (1.0 - 1.0 / (n * n))
        previous_v = initial_v
        for k in range(count):
            s = k / n
            velocity = (1.0 - s) * (initial_v + c * s)
            acceleration = (-initial_v + c * (1.0 - 2.0 * s)) / duration
            if k > 0:
                position = position + (h / 2.0) * (previous_v + velocity)
            witness[f'p_{i}_{k}'] = 0.0 if k == n else position
            witness[f'v_{i}_{k}'] = velocity
            witness[f'a_{i}_{k}'] = acceleration
            previous_v = velocity
    data['feasibility_witness'] = witness
    return data


def _state_axis(model, family, i, count, initial):
    axis = []
    for k in range(count):
        bound = None
        if k == 0:
            bound = initial
        elif k == count - 1:
            bound = 0.0
        axis.append(model.addVar(name=f'{family}_{i}_{k}', vtype='C', lb=bound, ub=bound))
    return axis


def build_model(data: dict) -> Model:
    model = Model('UBH1')
    count = data['num_grid_points']
    h = data['stepsize']
    controls = []
    for i in range(3):
        p = _state_axis(model, 'p', i, count, data['initial_position'][i])
        v = _state_axis(model, 'v', i, count, data['initial_velocity'][i])
        a = [model.addVar(name=f'a_{i}_{k}', vtype='C', lb=data['acceleration_lower_bound'], ub=data['acceleration_upper_bound']) for k in range(count)]
        controls.append(a)
        for k in range(1, count):
            model.addCons(p[k] - p[k-1] == (h / 2.0) * (v[k-1] + v[k]), name=f'displacement_{i}_{k}')
            model.addCons(v[k] - v[k-1] == (h / 2.0) * (a[k-1] + a[k]), name=f'impulse_{i}_{k}')
    effort = quicksum(
        (h / 2.0 if k in (0, count - 1) else h) * control * control
        for axis in controls for k, control in enumerate(axis)
    )
    set_nonlinear_objective(model, effort, 'minimize')
    return model


def solution_from_model(data: dict, values: dict) -> dict:
    nodes = range(data['num_grid_points'])
    return {
        field: [[float(values[f'{family}_{i}_{k}']) for k in nodes] for i in range(3)]
        for field, family in _FAMILIES.items()
    }


def model_from_solution(data: dict, solution: dict) -> dict:
    return {
        f'{family}_{i}_{k}': float(solution[field][i][k])
        for field, family in _FAMILIES.items()
        for i in range(3) for k in range(data['num_grid_points'])
    }
