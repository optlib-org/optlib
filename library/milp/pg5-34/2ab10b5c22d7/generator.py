import random
import pyscipopt
from pyscipopt import quicksum


parameter_schema = [
    {'name': 'num_products', 'type': 'integer', 'default': 25, 'minimum': 2, 'maximum': 200, 'role': 'size', 'description': 'Number of distinct products.'},
    {'name': 'additional_customers', 'type': 'integer', 'default': 75, 'minimum': 1, 'maximum': 900, 'role': 'size', 'description': 'Number of customers in excess of the product count.'},
]

DATA_FIELDS = {
    'num_customers': 'Number of customers placing orders, in customers.',
    'num_products': 'Number of distinct products in inventory, in product types.',
    'demand': 'Entry [i][j] is the quantity of product j requested by customer i, in product units.',
    'inventory': 'Entry [j] is the initial stock of product j, in product units.',
    'fixed_reward': 'Entry [i] is the reward for a qualifying shipment to customer i, in reward units.',
    'full_demand_revenue': 'Entry [i][j] is the revenue for filling the entire demand of customer i for product j, in reward units.',
    'min_fill_fraction': 'Dimensionless minimum fraction of total requested units that each recipient must receive.',
}

SOLUTION_FIELDS = {
    'receives_shipment': 'Entry [i] is 1 if customer i receives a shipment and 0 otherwise.',
    'shipped_quantity': 'Entry [i][j] is the continuous quantity of product j shipped to customer i, in product units.',
}


def _inventory_bounds(n):
    # The origin gives proportional scaling below the first Table I size.
    table = [(0, 0, 0), (100, 1000, 2500), (300, 4000, 5000),
             (500, 7000, 8500), (600, 8500, 9500), (1000, 14500, 15500)]
    if n > table[-1][0]:
        left, right = table[0], table[-1]
    else:
        k = next(k for k in range(1, len(table)) if n <= table[k][0])
        left, right = table[k - 1], table[k]
    width = right[0] - left[0]
    bounds = []
    for column in (1, 2):
        numerator = left[column] * width + (n - left[0]) * (right[column] - left[column])
        bounds.append((2 * numerator + width) // (2 * width))
    return bounds


def generate_data(seed: int, profile: dict) -> dict:
    rng = random.Random(seed)
    m = int(profile['num_products'])
    n = m + int(profile['additional_customers'])
    witness = {f'w_{i}': 0 for i in range(n)}
    low, high = _inventory_bounds(n)
    return {
        'num_customers': n,
        'num_products': m,
        'demand': [[rng.uniform(1, 100) for j in range(m)] for i in range(n)],
        'fixed_reward': [rng.uniform(1, 100) for i in range(n)],
        'full_demand_revenue': [[rng.uniform(1, 15) for j in range(m)] for i in range(n)],
        'inventory': [rng.uniform(low, high) for j in range(m)],
        'min_fill_fraction': 0.6,
        'feasibility_witness': witness,
    }


def build_model(data: dict) -> pyscipopt.Model:
    model = pyscipopt.Model('partial_shipments')
    customers = range(data['num_customers'])
    products = range(data['num_products'])
    demand = data['demand']
    w = [model.addVar(name=f'w_{i}', vtype='B', lb=0, ub=1) for i in customers]
    x = [[model.addVar(name=f'x_{i}_{j}', vtype='C', lb=0, ub=1) for j in products]
         for i in customers]
    for j in products:
        used = quicksum(demand[i][j] * x[i][j] for i in customers)
        model.addCons(used <= data['inventory'][j], name=f'inventory_{j}')
    for i in customers:
        requested = sum(demand[i])
        shipped = quicksum(demand[i][j] * x[i][j] for j in products)
        model.addCons(shipped >= data['min_fill_fraction'] * requested * w[i], name=f'minimum_{i}')
        model.addCons(shipped <= requested * w[i], name=f'activation_{i}')
    fixed = quicksum(data['fixed_reward'][i] * w[i] for i in customers)
    revenue = quicksum(data['full_demand_revenue'][i][j] * x[i][j]
                       for i in customers for j in products)
    model.setObjective(-fixed - revenue, 'minimize')
    return model


def solution_from_model(data, values) -> dict:
    customers = range(data['num_customers'])
    products = range(data['num_products'])
    return {
        'receives_shipment': [int(round(values[f'w_{i}'])) for i in customers],
        'shipped_quantity': [[data['demand'][i][j] * float(values[f'x_{i}_{j}'])
                              for j in products] for i in customers],
    }


def model_from_solution(data, solution) -> dict:
    values = {}
    for i in range(data['num_customers']):
        values[f'w_{i}'] = solution['receives_shipment'][i]
        for j in range(data['num_products']):
            values[f'x_{i}_{j}'] = solution['shipped_quantity'][i][j] / data['demand'][i][j]
    return values
