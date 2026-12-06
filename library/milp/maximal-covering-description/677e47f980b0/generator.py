import random
import pyscipopt


parameter_schema = [
    {'name': 'n_customers', 'type': 'integer', 'default': 10000, 'minimum': 10, 'maximum': 100000, 'role': 'size', 'description': 'Number of customer locations.'},
    {'name': 'p', 'type': 'string', 'default': '10', 'minimum': None, 'maximum': None, 'role': 'difficulty', 'description': 'Facility budget, chosen from the strings 10, 15 and 20.'}
]

DATA_FIELDS = {
    'n_customers': 'Number of customers, indexed by i starting at zero.',
    'n_sites': 'Number of candidate facility sites, indexed by j starting at zero.',
    'maximum_number_of_facilities': 'Maximum number of candidate sites that may open, in facilities.',
    'customer_demands': 'Entry i is the demand at customer i, in integer demand units.',
    'coverage_distance': 'Inclusive Euclidean coverage radius for every site, in distance units.',
    'customer_coordinates': 'Entry i gives the [x, y] position of customer i, in distance units.',
    'site_coordinates': 'Entry j gives the [x, y] position of candidate site j, in distance units.',
    'customers_by_site': 'Entry j lists all zero-based customer indices within the coverage radius of site j, in increasing order.'
}

SOLUTION_FIELDS = {
    'open_site': 'Binary list in site order, with entry j equal to 1 exactly when site j opens.',
    'covered_customer': 'Binary list in customer order, with entry i equal to 1 exactly when an open site covers customer i.'
}

RADII = {
    '10': [5.5, 5.75, 6.0, 6.25],
    '15': [4.0, 4.25, 4.5, 4.75, 5.0],
    '20': [3.25, 3.5, 3.75, 4.0, 4.25]
}


def generate_data(seed: int, profile: dict) -> dict:
    rng = random.Random(seed)
    n_customers = int(profile['n_customers'])
    n_sites = 100
    budget = int(profile['p'])
    customers = [[rng.uniform(0, 30), rng.uniform(0, 30)] for _ in range(n_customers)]
    sites = [[rng.uniform(0, 30), rng.uniform(0, 30)] for _ in range(n_sites)]
    demands = [int(rng.uniform(1, 100) + 0.5) for _ in range(n_customers)]
    radius = rng.choice(RADII[profile['p']])
    radius_squared = radius * radius
    customers_by_site = []
    for sx, sy in sites:
        members = []
        for i, (cx, cy) in enumerate(customers):
            dx = cx - sx
            dy = cy - sy
            if dx * dx + dy * dy <= radius_squared:
                members.append(i)
        customers_by_site.append(members)
    witness = {f'x_{j}': 0 for j in range(n_sites)}
    witness.update({f'y_{i}': 0 for i in range(n_customers)})
    return {
        'n_customers': n_customers,
        'n_sites': n_sites,
        'maximum_number_of_facilities': budget,
        'customer_demands': demands,
        'coverage_distance': radius,
        'customer_coordinates': customers,
        'site_coordinates': sites,
        'customers_by_site': customers_by_site,
        'feasibility_witness': witness
    }


def build_model(data: dict) -> pyscipopt.Model:
    model = pyscipopt.Model('maximal_covering_location')
    budget = data['maximum_number_of_facilities']
    x = [model.addVar(name=f'x_{j}', vtype='B', lb=0, ub=1) for j in range(data['n_sites'])]
    y = [model.addVar(name=f'y_{i}', vtype='B', lb=0, ub=1) for i in range(data['n_customers'])]
    model.addCons(pyscipopt.quicksum(x) <= budget, name='budget')
    sites_by_customer = [[] for _ in y]
    for j, members in enumerate(data['customers_by_site']):
        for i in members:
            sites_by_customer[i].append(j)
    for i, neighbors in enumerate(sites_by_customer):
        terms = [x[j] for j in neighbors]
        if terms:
            count = pyscipopt.quicksum(terms)
            model.addCons(y[i] <= count, name=f'cover_{i}')
            model.addCons(count <= min(len(terms), budget) * y[i], name=f'activation_{i}')
        else:
            model.addCons(y[i] <= 0, name=f'cover_{i}')
    model.setObjective(pyscipopt.quicksum(d * y[i] for i, d in enumerate(data['customer_demands'])), 'maximize')
    return model


def solution_from_model(data: dict, values: dict) -> dict:
    return {
        'open_site': [round(values[f'x_{j}']) for j in range(data['n_sites'])],
        'covered_customer': [round(values[f'y_{i}']) for i in range(data['n_customers'])]
    }


def model_from_solution(data: dict, solution: dict) -> dict:
    values = {f'x_{j}': solution['open_site'][j] for j in range(data['n_sites'])}
    values.update({f'y_{i}': solution['covered_customer'][i] for i in range(data['n_customers'])})
    return values
