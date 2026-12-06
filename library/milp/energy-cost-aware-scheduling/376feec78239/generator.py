import random
from pyscipopt import Model, quicksum


parameter_schema = [
    {'name': 'num_tasks', 'type': 'integer', 'default': 100, 'minimum': 5, 'maximum': 2048},
    {'name': 'num_servers', 'type': 'integer', 'default': 5, 'minimum': 1, 'maximum': 40},
    {'name': 'resolution_index', 'type': 'integer', 'default': 11, 'minimum': 0, 'maximum': 11},
    {'name': 'window_slack', 'type': 'integer', 'default': 3, 'minimum': 1, 'maximum': 6},
]
RESOLUTIONS = (5, 6, 8, 9, 10, 12, 15, 16, 18, 20, 24, 30)
STATE_FIELDS = {'v': 'server_running', 'y': 'server_startups', 'z': 'server_shutdowns'}

DATA_FIELDS = {
    'num_tasks': 'Number of tasks in the day.',
    'num_servers': 'Number of available servers.',
    'num_resources': 'Number of resource types.',
    'period_minutes': 'Duration of one operating period in minutes.',
    'num_periods': 'Number of operating periods in the 1440-minute day.',
    'tasks': 'Zero-based task identifiers in task index j order.',
    'servers': 'Zero-based server identifiers in server index m order.',
    'resources': 'Resource names in index r order, each with its own integer capacity units.',
    'durations': 'Uninterrupted execution length of task j in periods, indexed by j.',
    'earliest_starts': 'Earliest legal start boundary in periods since midnight, indexed by j.',
    'latest_ends': 'Latest legal completion boundary in periods since midnight, indexed by j.',
    'task_power_kw': 'Constant incremental kW during execution, indexed by task j.',
    'resource_needs': 'Units of resource r occupied throughout task j, indexed by [j][r].',
    'resource_capacities': 'Units of resource r available per period on running server m, indexed by [m][r].',
    'idle_power_kw': 'Base kW drawn throughout each running period, indexed by server m.',
    'startup_costs': 'Euros per switch-on, indexed by server m.',
    'shutdown_costs': 'Euros per switch-off, indexed by server m.',
    'forecast_prices': 'Day-ahead electricity price in euros per kWh, indexed by operating period t.',
    'actual_prices': 'Realized electricity price in euros per kWh, indexed by operating period t.',
}
SOLUTION_FIELDS = {
    'task_starts': 'Binary [j][m][t], one if task j starts on server m at boundary t.',
    'server_running': 'Binary [m][t], one if server m runs during period t, including idle operation.',
    'server_startups': 'Binary [m][t], one if server m switches on at the beginning of period t.',
    'server_shutdowns': 'Binary [m][t], one if server m switches off at the end of period t.',
}


def _window(data, j):
    return range(data['earliest_starts'][j], data['latest_ends'][j] - data['durations'][j] + 1)


def _period_prices(curve, q):
    result = []
    for start in range(0, 1440, q):
        end = start + q
        weighted = 0.0
        for k in range(start // 30, (end - 1) // 30 + 1):
            minutes = min(end, 30 * (k + 1)) - max(start, 30 * k)
            weighted += minutes * curve[k]
        result.append(weighted / q)
    return result


def _market_day(rng, q):
    morning = rng.uniform(0.020, 0.045)
    evening = rng.uniform(0.050, 0.100)
    midday = rng.uniform(-0.045, 0.010)
    forecast = []
    actual = []
    error = 0.0
    for k in range(48):
        hour = (k + 0.5) / 2
        price = (0.030 + morning * max(0, 1 - abs(hour - 8) / 3)
                 + evening * max(0, 1 - abs(hour - 19) / 3)
                 + midday * max(0, 1 - abs(hour - 13) / 2))
        error = 0.7 * error + rng.uniform(-0.012, 0.012)
        forecast.append(price)
        actual.append(price + error)
    return _period_prices(forecast, q), _period_prices(actual, q)


def generate_data(seed: int, profile: dict) -> dict:
    rng = random.Random(seed)
    count = int(profile['num_tasks'])
    machines = int(profile['num_servers'])
    q = RESOLUTIONS[int(profile['resolution_index'])]
    max_slack = int(profile['window_slack'])
    horizon = 1440 // q
    data = {
        'num_tasks': count, 'num_servers': machines, 'num_resources': 3,
        'period_minutes': q, 'num_periods': horizon, 'tasks': list(range(count)),
        'servers': list(range(machines)), 'resources': ['CPU', 'memory', 'I/O'],
        'durations': [], 'earliest_starts': [], 'latest_ends': [], 'task_power_kw': [],
        'resource_needs': [], 'resource_capacities': [], 'idle_power_kw': [],
        'startup_costs': [], 'shutdown_costs': [],
    }
    load = [[[0, 0, 0] for t in range(horizon)] for m in data['servers']]
    witness = {}
    for j in data['tasks']:
        host = rng.randrange(machines)
        duration = (rng.randint(25, 220) + q - 1) // q
        minute = rng.triangular(0, 1440, rng.choice((480, 780, 1080)))
        start = min(int(minute) // q, horizon - duration)
        slack = rng.randint(0, max_slack)
        left = rng.randint(0, slack)
        data['durations'].append(duration)
        data['earliest_starts'].append(max(0, start - left))
        data['latest_ends'].append(min(horizon, start + duration + slack - left))
        dominant = rng.randrange(3)
        needs = [rng.randint(10, 29) if r == dominant else rng.randint(8, 18) for r in range(3)]
        data['resource_needs'].append(needs)
        data['task_power_kw'].append((30 + 3 * needs[0] + rng.randint(0, 50)) / 1000)
        for t in range(start, start + duration):
            for r in range(3):
                load[host][t][r] += needs[r]
        for m in data['servers']:
            for s in _window(data, j):
                witness[f'x_{j}_{m}_{s}'] = int(m == host and s == start)
    for m in data['servers']:
        peaks = [max(row[r] for row in load[m]) for r in range(3)]
        data['resource_capacities'].append([max(rng.randint(60, 135), peak) for peak in peaks])
        data['idle_power_kw'].append(rng.randint(50, 100) / 1000)
        data['startup_costs'].append(rng.randint(1, 100) / 100)
        data['shutdown_costs'].append(rng.randint(1, 100) / 100)
        running = [0] + [int(row[0] > 0) for row in load[m]] + [0]
        for t in range(horizon):
            prev, on, following = running[t:t + 3]
            witness[f'v_{m}_{t}'] = on
            witness[f'y_{m}_{t}'] = on * (1 - prev)
            witness[f'z_{m}_{t}'] = on * (1 - following)
    data['forecast_prices'], data['actual_prices'] = _market_day(rng, q)
    data['feasibility_witness'] = witness
    return data


def _bill_coefficients(data, prices):
    hours = data['period_minutes'] / 60
    for j in data['tasks']:
        duration = data['durations'][j]
        for s in _window(data, j):
            charge = hours * data['task_power_kw'][j] * sum(prices[s:s + duration])
            for m in data['servers']:
                yield f'x_{j}_{m}_{s}', charge
    for m in data['servers']:
        for t, price in enumerate(prices):
            yield f'v_{m}_{t}', hours * data['idle_power_kw'][m] * price
            yield f'y_{m}_{t}', data['startup_costs'][m]
            yield f'z_{m}_{t}', data['shutdown_costs'][m]


def build_model(data: dict) -> Model:
    model = Model('ICON059')
    horizon = data['num_periods']
    variables = {}
    assignment = [[] for j in data['tasks']]
    for m in data['servers']:
        active = [[] for t in range(horizon)]
        for j in data['tasks']:
            for s in _window(data, j):
                name = f'x_{j}_{m}_{s}'
                start = model.addVar(name=name, vtype='B', lb=0, ub=1)
                variables[name] = start
                assignment[j].append(start)
                for t in range(s, s + data['durations'][j]):
                    active[t].append((j, start))
        for family in STATE_FIELDS:
            for t in range(horizon):
                name = f'{family}_{m}_{t}'
                variables[name] = model.addVar(name=name, vtype='B', lb=0, ub=1)
        calendar = [0] + [variables[f'v_{m}_{t}'] for t in range(horizon)] + [0]
        for t in range(horizon):
            prev, on, following = calendar[t:t + 3]
            up = variables[f'y_{m}_{t}']
            down = variables[f'z_{m}_{t}']
            model.addCons(up <= on, name=f'starton_{m}_{t}')
            model.addCons(up <= 1 - prev, name=f'startoff_{m}_{t}')
            model.addCons(up >= on - prev, name=f'startchange_{m}_{t}')
            model.addCons(down <= on, name=f'stopon_{m}_{t}')
            model.addCons(down <= 1 - following, name=f'stopoff_{m}_{t}')
            model.addCons(down >= on - following, name=f'stopchange_{m}_{t}')
            if active[t]:
                for r, cap in enumerate(data['resource_capacities'][m]):
                    usage = quicksum(data['resource_needs'][j][r] * x for j, x in active[t])
                    model.addCons(usage <= cap * on, name=f'capacity_{m}_{r}_{t}')
    for j, terms in enumerate(assignment):
        model.addCons(quicksum(terms) == 1, name=f'assignment_{j}')
    costs = _bill_coefficients(data, data['forecast_prices'])
    model.setObjective(quicksum(cost * variables[name] for name, cost in costs), 'minimize')
    return model


def solution_from_model(data, values) -> dict:
    horizon = data['num_periods']
    starts = []
    for j in data['tasks']:
        rows = []
        for m in data['servers']:
            row = [0] * horizon
            for s in _window(data, j):
                row[s] = int(values[f'x_{j}_{m}_{s}'] > 0.5)
            rows.append(row)
        starts.append(rows)
    solution = {'task_starts': starts}
    for family, field in STATE_FIELDS.items():
        solution[field] = [[int(values[f'{family}_{m}_{t}'] > 0.5) for t in range(horizon)]
                           for m in data['servers']]
    return solution


def model_from_solution(data, solution) -> dict:
    values = {f'x_{j}_{m}_{s}': solution['task_starts'][j][m][s]
              for j in data['tasks'] for m in data['servers'] for s in _window(data, j)}
    for family, field in STATE_FIELDS.items():
        for m in data['servers']:
            for t in range(data['num_periods']):
                values[f'{family}_{m}_{t}'] = solution[field][m][t]
    return values


def actual_bill(data, solution) -> float:
    values = model_from_solution(data, solution)
    return sum(cost * values[name] for name, cost in _bill_coefficients(data, data['actual_prices']))
