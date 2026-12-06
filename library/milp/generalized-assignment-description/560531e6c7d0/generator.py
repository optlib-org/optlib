import random
import pyscipopt


parameter_schema = [
    {'name': 'num_agents', 'type': 'integer', 'role': 'size', 'minimum': 2, 'maximum': 64, 'default': 8},
    {'name': 'num_jobs', 'type': 'integer', 'role': 'size', 'minimum': 4, 'maximum': 320, 'default': 40},
    {'name': 'reserve_percent', 'type': 'integer', 'role': 'difficulty', 'minimum': 0, 'maximum': 50, 'default': 10},
]

DATA_FIELDS = {
    'num_agents': 'Number of agents, labeled i from 1 through num_agents.',
    'num_jobs': 'Number of indivisible jobs, labeled j from 1 through num_jobs.',
    'assignment_costs': 'Entry [i-1][j-1] is the total charge in cost units for agent i to perform job j.',
    'resource_consumption': 'Entry [i-1][j-1] is the number of minutes agent i needs to perform job j.',
    'agent_capacities': 'Entry [i-1] is the total number of minutes available to agent i.',
    'job_operations': 'Entry [j-1] gives the integer counts of preparation and finishing operations for job j, in that order.',
    'agent_minutes': 'Entry [i-1] gives agent i\'s minutes per preparation operation and per finishing operation, in that order.',
    'agent_rates': 'Entry [i-1] is the charge in cost units per minute of work by agent i.',
}

SOLUTION_FIELDS = {
    'assignment': 'Binary matrix with entry [i-1][j-1] equal to 1 if agent i performs job j and 0 otherwise.',
}


def _x_name(i, j):
    return f'x_{i + 1}_{j + 1}'


def generate_data(seed: int, profile: dict) -> dict:
    m = int(profile['num_agents'])
    n = int(profile['num_jobs'])
    reserve = int(profile['reserve_percent'])
    rng = random.Random(seed)
    witness = {_x_name(i, j): int(i == j % m) for i in range(m) for j in range(n)}
    operations = [[rng.randint(1, 12), rng.randint(1, 12)] for j in range(n)]
    minutes = []
    rates = []
    for i in range(m):
        minutes.append([rng.randint(1, 6), rng.randint(1, 6)])
        rates.append(rng.randint(2, 8))

    consumption = []
    costs = []
    capacities = []
    for i in range(m):
        prep_time, finish_time = minutes[i]
        row = [prep * prep_time + finish * finish_time for prep, finish in operations]
        consumption.append(row)
        costs.append([duration * rates[i] for duration in row])
        load = sum(row[j] * witness[_x_name(i, j)] for j in range(n))
        baseline = load if load > 0 else max(row)
        capacities.append(baseline + baseline * reserve // 100)

    return {
        'num_agents': m,
        'num_jobs': n,
        'assignment_costs': costs,
        'resource_consumption': consumption,
        'agent_capacities': capacities,
        'job_operations': operations,
        'agent_minutes': minutes,
        'agent_rates': rates,
        'feasibility_witness': witness,
    }


def build_model(data: dict) -> pyscipopt.Model:
    model = pyscipopt.Model('generalized_assignment')
    agents = range(data['num_agents'])
    jobs = range(data['num_jobs'])
    costs = data['assignment_costs']
    consumption = data['resource_consumption']
    x = [[model.addVar(name=_x_name(i, j), vtype='B', lb=0, ub=1) for j in jobs]
         for i in agents]
    for j in jobs:
        model.addCons(pyscipopt.quicksum(x[i][j] for i in agents) == 1,
                      name=f'assign_{j + 1}')
    for i in agents:
        load = pyscipopt.quicksum(consumption[i][j] * x[i][j] for j in jobs)
        model.addCons(load <= data['agent_capacities'][i], name=f'capacity_{i + 1}')
    total_cost = pyscipopt.quicksum(costs[i][j] * x[i][j] for i in agents for j in jobs)
    model.setObjective(total_cost, 'minimize')
    return model


def solution_from_model(data, values) -> dict:
    return {'assignment': [[int(values[_x_name(i, j)] > 0.5) for j in range(data['num_jobs'])]
                           for i in range(data['num_agents'])]}


def model_from_solution(data, solution) -> dict:
    assignment = solution['assignment']
    return {_x_name(i, j): assignment[i][j]
            for i in range(data['num_agents']) for j in range(data['num_jobs'])}
