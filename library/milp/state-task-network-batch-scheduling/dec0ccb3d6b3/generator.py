import random
import pyscipopt


parameter_schema = {
    'reactor_count': {'type': 'integer', 'minimum': 1, 'maximum': 16, 'default': 2},
    'grid_id': {'type': 'integer', 'minimum': 0, 'maximum': 20, 'default': 0}
}

DATA_FIELDS = {
    'tasks': 'tasks[i] identifies mixing task T1, reaction tasks T2 through T4, or separation task T5.',
    'units': 'units[j] identifies equipment in numerical identifier order. U1 mixes, U4 separates, and the other units are reactors.',
    'states': 'states[k] identifies material S1 through S9 in numerical order. S1 through S3 are feeds, S4 through S7 are intermediates, and S8 and S9 are products.',
    'num_time_points': 'Number of grid points including time zero and the final point.',
    'eligible_task_units': 'eligible_task_units[e] is a distinct [i,j] pair of zero-based task and capable unit positions, ordered by i then j.',
    'input_fractions': 'Each [i,k,f] gives units of state k consumed per material unit of task i started. Missing arcs have zero consumption.',
    'output_fractions': 'Each [i,k,f] gives units of state k released per material unit of task i completed. Missing arcs have zero production.',
    'physical_processing_times': 'Hours per batch execution at eligible pair position e.',
    'time_step_hours': 'Hours per grid interval.',
    'processing_times': 'Whole grid intervals from start to completion at eligible pair position e.',
    'min_batch_sizes': 'Minimum material units per started batch at eligible pair position e.',
    'max_batch_sizes': 'Maximum material units per started batch at eligible pair position e.',
    'initial_stocks': 'Material units of state k in storage immediately before time-zero starts.',
    'min_stocks': 'Minimum material units of state k in storage after events at each grid point.',
    'max_stocks': 'Maximum material units of state k in storage after events at each grid point.',
    'product_values': 'Terminal value in currency per material unit of state k.',
    'execution_costs': 'Fixed currency charge per batch started at eligible pair position e.'
}

SOLUTION_FIELDS = {
    'task_starts': 'task_starts[e][t] is one if a batch starts at eligible pair position e at grid point t, and zero otherwise.',
    'batch_sizes': 'batch_sizes[e][t] is the material quantity charged to eligible pair position e at grid point t.',
    'stocks': 'stocks[k][t] is the material quantity of state k in storage after all events at grid point t.'
}

GRIDS = [[1,120], [2,60], [3,40], [4,30], [5,24], [6,20], [7,17], [8,15], [9,13], [10,12], [12,10], [13,9], [15,8], [17,7], [20,6], [24,5], [30,4], [40,3], [60,2], [120,1]]


def _default_grid(seed):
    # Each aligned block of four seeds covers the four reference grids in a seeded order.
    block, position = divmod(seed, 4)
    grid_ids = [16, 17, 18, 19]
    random.Random(block).shuffle(grid_ids)
    return grid_ids[position]


def generate_data(seed: int, profile: dict) -> dict:
    rng = random.Random(seed)
    count = int(profile['reactor_count'])
    grid = int(profile['grid_id'])
    if grid == 0:
        grid = _default_grid(seed)
    horizon, step = GRIDS[grid - 1]
    units = ['U1', 'U2']
    capacities = [100, 50]
    if count >= 2:
        units.append('U3')
        capacities.append(80)
    separator = len(units)
    units.append('U4')
    capacities.append(200)
    for number in range(5, count + 3):
        units.append(f'U{number}')
        capacities.append(rng.randint(50, 80))
    reactors = [j for j in range(1, len(units)) if j != separator]
    capable_units = [[0], reactors, reactors, reactors, [separator]]

    # Each row gives reference minutes and start costs for the 50- and 80-unit reactors.
    reactions = [[30, 90, 15, 30], [60, 150, 5, 25], [60, 300, 5, 20]]
    pairs, hours, durations, loads, costs = [], [], [], [], []
    for i, capable in enumerate(capable_units):
        for j in capable:
            capacity = capacities[j]
            if i == 0:
                minutes, cost = 30, 10
            elif i == 4:
                minutes, cost = 90, 20
            else:
                m50, m80, c50, c80 = reactions[i - 1]
                # Linear interpolation gives whole minutes for every integer reactor capacity.
                minutes = m50 + (capacity - 50) * (m80 - m50) // 30
                cost = ((80 - capacity) * c50 + (capacity - 50) * c80) / 30
            pairs.append([i, j])
            hours.append(minutes / 60)
            durations.append((minutes + 60 * step - 1) // (60 * step))
            loads.append(capacity)
            costs.append(cost)
    return {
        'tasks': ['T1', 'T2', 'T3', 'T4', 'T5'],
        'units': units,
        'states': [f'S{k}' for k in range(1, 10)],
        'num_time_points': horizon + 1,
        'eligible_task_units': pairs,
        'input_fractions': [[0,0,1], [1,2,0.5], [1,1,0.5], [2,3,0.4], [2,4,0.6], [3,5,0.8], [3,2,0.2], [4,6,1]],
        'output_fractions': [[0,3,1], [1,4,1], [2,5,0.6], [2,7,0.4], [3,6,1], [4,5,0.1], [4,8,0.9]],
        'physical_processing_times': hours,
        'time_step_hours': step,
        'processing_times': durations,
        'min_batch_sizes': [10] * len(pairs),
        'max_batch_sizes': loads,
        'initial_stocks': [4000, 4000, 4000, 0, 0, 0, 0, 0, 0],
        'min_stocks': [0] * 9,
        'max_stocks': [4000, 4000, 4000, 4000, 150, 500, 1000, 4000, 4000],
        'product_values': [0, 0, 0, 0, 0, 0, 0, 3, 4],
        'execution_costs': costs,
        'feasibility_witness': {f'x_{i}_{j}_{t}': 0 for i, j in pairs for t in range(horizon + 1)}
    }


def _state_arcs(data, field):
    arcs = [[] for _ in data['states']]
    for task, k, fraction in data[field]:
        for e, (i, j) in enumerate(data['eligible_task_units']):
            if i == task:
                arcs[k].append([e, fraction])
    return arcs


def build_model(data: dict) -> pyscipopt.Model:
    model = pyscipopt.Model('Kondili')
    total = pyscipopt.quicksum
    pairs = data['eligible_task_units']
    times = range(data['num_time_points'])
    horizon = len(times) - 1
    duration = data['processing_times']
    x, b = [], []
    per_unit = [[] for _ in data['units']]
    for e, (i, j) in enumerate(pairs):
        per_unit[j].append(e)
        low, high = data['min_batch_sizes'][e], data['max_batch_sizes'][e]
        starts, batches = [], []
        for t in times:
            suffix = f'_{i}_{j}_{t}'
            start = model.addVar(name='x' + suffix, vtype='B', lb=0, ub=int(t + duration[e] <= horizon))
            batch = model.addVar(name='b' + suffix, vtype='C', lb=0, ub=high)
            model.addCons(batch >= low * start, name='minload' + suffix)
            model.addCons(batch <= high * start, name='maxload' + suffix)
            starts.append(start)
            batches.append(batch)
        x.append(starts)
        b.append(batches)
    for j, eligible in enumerate(per_unit):
        for t in times:
            running = [x[e][u] for e in eligible for u in range(max(0, t - duration[e] + 1), t + 1)]
            if running:
                model.addCons(total(running) <= 1, name=f'occupancy_{j}_{t}')

    inputs = _state_arcs(data, 'input_fractions')
    outputs = _state_arcs(data, 'output_fractions')
    terminal_value = []
    for k in range(len(data['states'])):
        previous = data['initial_stocks'][k]
        for t in times:
            stock = model.addVar(name=f's_{k}_{t}', vtype='C', lb=data['min_stocks'][k], ub=data['max_stocks'][k])
            terms = [stock]
            terms.extend(f * b[e][t] for e, f in inputs[k])
            terms.extend(-f * b[e][t - duration[e]] for e, f in outputs[k] if duration[e] <= t)
            name = f'initial_{k}' if t == 0 else f'balance_{k}_{t}'
            model.addCons(total(terms) == previous, name=name)
            previous = stock
        terminal_value.append(data['product_values'][k] * previous)
    charges = total(data['execution_costs'][e] * x[e][t] for e in range(len(pairs)) for t in times)
    model.setObjective(total(terminal_value) - charges, 'maximize')
    return model


def solution_from_model(data, values) -> dict:
    times = range(data['num_time_points'])
    pairs = data['eligible_task_units']
    return {
        'task_starts': [[int(round(values[f'x_{i}_{j}_{t}'])) for t in times] for i, j in pairs],
        'batch_sizes': [[float(values[f'b_{i}_{j}_{t}']) for t in times] for i, j in pairs],
        'stocks': [[float(values[f's_{k}_{t}']) for t in times] for k in range(len(data['states']))]
    }


def model_from_solution(data, solution) -> dict:
    times = range(data['num_time_points'])
    values = {}
    for e, (i, j) in enumerate(data['eligible_task_units']):
        for t in times:
            values[f'x_{i}_{j}_{t}'] = solution['task_starts'][e][t]
            values[f'b_{i}_{j}_{t}'] = solution['batch_sizes'][e][t]
    for k in range(len(data['states'])):
        for t in times:
            values[f's_{k}_{t}'] = solution['stocks'][k][t]
    return values
