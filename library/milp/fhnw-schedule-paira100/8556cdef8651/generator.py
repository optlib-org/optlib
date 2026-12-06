import bisect
import random
import pyscipopt


parameter_schema = [
    {'name': 'num_projects', 'type': 'integer', 'default': 34, 'minimum': 2, 'maximum': 272, 'role': 'size', 'description': 'Number of candidate projects sharing one resource.'},
    {'name': 'release_factor', 'type': 'integer', 'default': 5, 'minimum': 1, 'maximum': 20, 'role': 'difficulty', 'description': 'Time units per project controlling the latest possible release.'},
    {'name': 'due_factor', 'type': 'integer', 'default': 5, 'minimum': 1, 'maximum': 20, 'role': 'difficulty', 'description': 'Time units per project controlling maximum slack after earliest completion.'}
]

DATA_FIELDS = {
    'num_projects': 'Number of candidate projects, a dimensionless count.',
    'projects': 'Ordered list of dimensionless integer project identifiers, with identifier j at position j.',
    'processing_times': 'Entry j is the uninterrupted duration of project j in integer time units.',
    'release_dates': 'Entry j is the earliest permitted start of project j in integer time units from time zero.',
    'due_dates': 'Entry j is the latest permitted completion of project j in integer time units from time zero.',
    'project_values': 'Entry j is the value earned for completing project j by its deadline, in integer value units.'
}

SOLUTION_FIELDS = {
    'selected': 'Entry j is 1 if project j is selected for on-time completion and 0 otherwise.',
    'start_times': 'Entry j is the real start time of selected project j in time units from time zero, or null if omitted.'
}

_PROBABILITIES = (0.0, 0.05, 0.25, 0.50, 0.75, 0.95, 1.0)
_MAGNITUDES = (0.00079254, 0.0477162, 0.249569, 0.511621, 0.745266, 0.938597, 0.980936)


def _project_value(rng):
    u = rng.random()
    k = bisect.bisect_right(_PROBABILITIES, u) - 1
    fraction = (u - _PROBABILITIES[k]) / (_PROBABILITIES[k + 1] - _PROBABILITIES[k])
    magnitude = _MAGNITUDES[k] + fraction * (_MAGNITUDES[k + 1] - _MAGNITUDES[k])
    return round(100000 * magnitude)


def generate_data(seed: int, profile: dict) -> dict:
    n = int(profile['num_projects'])
    release_factor = int(profile['release_factor'])
    due_factor = int(profile['due_factor'])
    projects = list(range(n))
    selected = [int(j == 0) for j in projects]
    rng = random.Random(seed)
    durations = [rng.randint(1, 100) for j in projects]
    releases = [rng.randint(0, n * release_factor) for j in projects]
    deadlines = [releases[j] + durations[j] + rng.randint(0, n * due_factor) for j in projects]
    data = {
        'num_projects': n,
        'projects': projects,
        'processing_times': durations,
        'release_dates': releases,
        'due_dates': deadlines,
        'project_values': [_project_value(rng) for j in projects]
    }
    starts = [releases[j] if selected[j] else None for j in projects]
    data['feasibility_witness'] = model_from_solution(data, {'selected': selected, 'start_times': starts})
    return data


def build_model(data: dict) -> pyscipopt.Model:
    model = pyscipopt.Model('project_selection')
    projects = data['projects']
    durations = data['processing_times']
    releases = data['release_dates']
    deadlines = data['due_dates']
    horizon = max(deadlines)
    x = [model.addVar(name=f'x_{j}', vtype='B', lb=0, ub=1) for j in projects]
    s = [model.addVar(name=f's_{j}', vtype='C', lb=0, ub=horizon) for j in projects]
    end = [s[j] + durations[j] * x[j] for j in projects]
    for j in projects:
        model.addCons(s[j] >= releases[j] * x[j], name=f'release_{j}')
        model.addCons(s[j] <= (deadlines[j] - durations[j]) * x[j], name=f'deadline_{j}')
        for i in range(j):
            y = model.addVar(name=f'y_{i}_{j}', vtype='B', lb=0, ub=1)
            model.addCons(end[i] <= s[j] + horizon * (1 - y), name=f'forward_{i}_{j}')
            model.addCons(end[j] <= s[i] + horizon * y, name=f'reverse_{i}_{j}')
    model.setObjective(pyscipopt.quicksum(data['project_values'][j] * x[j] for j in projects), 'maximize')
    return model


def solution_from_model(data: dict, values: dict) -> dict:
    projects = data['projects']
    selected = [int(values[f'x_{j}'] >= 0.5) for j in projects]
    starts = [float(values[f's_{j}']) if selected[j] else None for j in projects]
    return {'selected': selected, 'start_times': starts}


def model_from_solution(data: dict, solution: dict) -> dict:
    projects = data['projects']
    selected = solution['selected']
    starts = solution['start_times']
    values = {}
    order_keys = []
    for j in projects:
        chosen = int(selected[j])
        start = float(starts[j]) if chosen else 0.0
        values[f'x_{j}'] = chosen
        values[f's_{j}'] = start
        order_keys.append((chosen, start, j))
        for i in range(j):
            values[f'y_{i}_{j}'] = int(order_keys[i] < order_keys[j])
    return values
