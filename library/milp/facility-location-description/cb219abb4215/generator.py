import math
import random
import pyscipopt


parameter_schema = [
    {'name': 'n_customers', 'type': 'integer', 'default': 50, 'minimum': 1, 'maximum': 400, 'role': 'size', 'description': 'Number of customer delivery locations.'},
    {'name': 'n_facilities', 'type': 'integer', 'default': 16, 'minimum': 1, 'maximum': 128, 'role': 'size', 'description': 'Number of candidate warehouses.'},
    {'name': 'reserve_percent', 'type': 'integer', 'default': 25, 'minimum': 0, 'maximum': 100, 'role': 'difficulty', 'description': 'Extra capacity as a percentage of each warehouse baseline, rounded upward to whole units.'}
]

DATA_FIELDS = {
    'n_customers': 'Customer count defining customer IDs 1 through n_customers.',
    'n_facilities': 'Candidate warehouse count defining facility IDs 1 through n_facilities.',
    'customer_demands': 'Goods units required for the period by each customer, in customer ID order.',
    'facility_capacities': 'Goods units available for the period at each open warehouse, in facility ID order.',
    'opening_costs': 'Monetary units paid once per open warehouse, in facility ID order.',
    'assignment_costs': 'Monetary units to supply one complete order, with rows in customer ID order and columns in facility ID order.',
    'customer_locations': 'Customer delivery coordinates [east, north] in kilometers, in customer ID order.',
    'facility_locations': 'Candidate warehouse coordinates [east, north] in kilometers, in facility ID order.'
}

SOLUTION_FIELDS = {
    'facility_open': 'Binary list in facility ID order, with 1 for each open warehouse, including any unused open warehouse.',
    'customer_assignment': 'Binary matrix with rows in customer ID order and columns in facility ID order, with 1 when the warehouse supplies the complete customer order.'
}


def _site_name(j):
    return f'y_{j + 1}'


def _pair_name(i, j):
    return f'x_{i + 1}_{j + 1}'


def _location(rng, center, radius):
    return [rng.randint(coord - radius, coord + radius) for coord in center]


def generate_data(seed: int, profile: dict) -> dict:
    rng = random.Random(seed)
    n = int(profile['n_customers'])
    m = int(profile['n_facilities'])
    reserve = int(profile['reserve_percent'])
    first = rng.randrange(m)
    supplier = [(first + i) % m for i in range(n)]

    towns = [[20, 20], [50, 20], [20, 50], [50, 50]]
    count = min(4, n, m)
    customers = [_location(rng, towns[i % count], 10) for i in range(n)]
    site_centers = [towns[j * count // m] for j in range(m)]
    sites = [_location(rng, center, 12) for center in site_centers]
    demands = [rng.randint(0, 30) for i in range(n)]

    loads = [0] * m
    for i, j in enumerate(supplier):
        loads[j] += demands[i]
    average_up = (sum(demands) + m - 1) // m
    baseline = [max(1, average_up, load) for load in loads]
    capacity = [b + (b * reserve + 99) // 100 for b in baseline]
    opening = []
    for j, site in enumerate(sites):
        distance = math.dist(site, site_centers[j])
        premium = 2 * max(0, 12 - distance)
        opening.append(math.floor(80 + 8 * baseline[j] + premium + 0.5))
    freight = [[math.floor(demands[i] * math.dist(point, site) + 0.5) for site in sites]
               for i, point in enumerate(customers)]

    witness = {_site_name(j): 1 for j in range(m)}
    for i, chosen in enumerate(supplier):
        for j in range(m):
            witness[_pair_name(i, j)] = int(j == chosen)
    return {
        'n_customers': n, 'n_facilities': m,
        'customer_demands': demands, 'facility_capacities': capacity,
        'opening_costs': opening, 'assignment_costs': freight,
        'customer_locations': customers, 'facility_locations': sites,
        'feasibility_witness': witness
    }


def build_model(data: dict) -> pyscipopt.Model:
    model = pyscipopt.Model('SSCFLP')
    customers = range(data['n_customers'])
    sites = range(data['n_facilities'])
    y = [model.addVar(name=_site_name(j), vtype='B', lb=0, ub=1) for j in sites]
    x = [[model.addVar(name=_pair_name(i, j), vtype='B', lb=0, ub=1) for j in sites]
         for i in customers]

    for i in customers:
        model.addCons(pyscipopt.quicksum(x[i]) == 1, name=f'assignment_{i + 1}')
        for j in sites:
            model.addCons(x[i][j] <= y[j], name=f'link_{i + 1}_{j + 1}')
    for j in sites:
        load = pyscipopt.quicksum(data['customer_demands'][i] * x[i][j] for i in customers)
        model.addCons(load <= data['facility_capacities'][j] * y[j], name=f'capacity_{j + 1}')

    fixed = pyscipopt.quicksum(data['opening_costs'][j] * y[j] for j in sites)
    freight = pyscipopt.quicksum(data['assignment_costs'][i][j] * x[i][j]
                                for i in customers for j in sites)
    model.setObjective(fixed + freight, 'minimize')
    return model


def solution_from_model(data, values) -> dict:
    sites = range(data['n_facilities'])
    return {
        'facility_open': [int(round(values[_site_name(j)])) for j in sites],
        'customer_assignment': [[int(round(values[_pair_name(i, j)])) for j in sites]
                                for i in range(data['n_customers'])]
    }


def model_from_solution(data, solution) -> dict:
    sites = range(data['n_facilities'])
    values = {_site_name(j): solution['facility_open'][j] for j in sites}
    for i in range(data['n_customers']):
        for j in sites:
            values[_pair_name(i, j)] = solution['customer_assignment'][i][j]
    return values
