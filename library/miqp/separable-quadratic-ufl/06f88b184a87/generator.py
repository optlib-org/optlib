import math
import random
from pyscipopt import Model, quicksum
from pyscipopt.recipes.nonlinear import set_nonlinear_objective


parameter_schema = [
    {'name': 'num_facilities', 'type': 'integer', 'default': 40, 'minimum': 2, 'maximum': 320, 'role': 'size', 'description': 'Number of candidate facilities.'},
    {'name': 'num_customers', 'type': 'integer', 'default': 80, 'minimum': 4, 'maximum': 640, 'role': 'size', 'description': 'Number of customers with unit demand.'},
]

DATA_FIELDS = {
    'num_facilities': 'Count of candidate facilities, with IDs from 1 through this count.',
    'num_customers': 'Count of customers, with IDs from 1 through this count.',
    'customer_demands': 'Entry [j-1] is customer j demand in shipment units, always one.',
    'opening_costs': 'Entry [i-1] is the fixed cost in cost units incurred once when facility i opens.',
    'quadratic_shipping_costs': 'Entry [i-1][j-1] is the shipping coefficient from facility i to customer j, in cost units per shipment unit squared.',
    'facility_locations': 'Entry [i-1] gives the synthetic [east, north] coordinates of facility i in kilometers.',
    'customer_locations': 'Entry [j-1] gives the synthetic [east, north] coordinates of customer j in kilometers.',
}

SOLUTION_FIELDS = {
    'facility_open': 'Entry [i-1] equals one if facility i opens and zero if it stays closed.',
    'shipment_fractions': 'Entry [i-1][j-1] is the fraction of customer j demand supplied by facility i.',
}

TOWNS = [[0, 0], [40, 0], [0, 40], [40, 40]]


def _locations(rng, count, half_width):
    return [
        [rng.triangular(center - half_width, center + half_width, center)
         for center in TOWNS[k % 4]]
        for k in range(count)
    ]


def generate_data(seed: int, profile: dict) -> dict:
    m = int(profile['num_facilities'])
    n = int(profile['num_customers'])
    witness = {}
    for i in range(1, m + 1):
        opened = int(i == 1)
        witness[f'y_{i}'] = opened
        for j in range(1, n + 1):
            witness[f'x_{i}_{j}'] = opened

    demands = [witness[f'x_1_{j}'] for j in range(1, n + 1)]
    rng = random.Random(seed)
    facilities = _locations(rng, m, 12)
    customers = _locations(rng, n, 8)
    opening_costs = []
    shipping_costs = []
    for i, (east, north) in enumerate(facilities):
        town_east, town_north = TOWNS[i % 4]
        radius = math.hypot(east - town_east, north - town_north)
        opening_costs.append(6.0 + 8.0 / (1.0 + radius / 8.0))
        shipping_costs.append([
            2.0 + (abs(east - customer_east) + abs(north - customer_north))
            for customer_east, customer_north in customers
        ])
    return {
        'num_facilities': m,
        'num_customers': n,
        'customer_demands': demands,
        'opening_costs': opening_costs,
        'quadratic_shipping_costs': shipping_costs,
        'facility_locations': facilities,
        'customer_locations': customers,
        'feasibility_witness': witness,
    }


def build_model(data: dict) -> Model:
    facilities = range(data['num_facilities'])
    customers = range(data['num_customers'])
    model = Model('SQUFL')
    y = [model.addVar(name=f'y_{i+1}', vtype='B', lb=0, ub=1) for i in facilities]
    x = [[model.addVar(name=f'x_{i+1}_{j+1}', vtype='C', lb=0, ub=None)
          for j in customers] for i in facilities]

    for j in customers:
        model.addCons(quicksum(x[i][j] for i in facilities) == data['customer_demands'][j],
                      name=f'demand_{j+1}')
    for i in facilities:
        for j in customers:
            model.addCons(x[i][j] <= y[i], name=f'link_{i+1}_{j+1}')

    fixed = quicksum(data['opening_costs'][i] * y[i] for i in facilities)
    shipping = quicksum(data['quadratic_shipping_costs'][i][j] * x[i][j] * x[i][j]
                        for i in facilities for j in customers)
    set_nonlinear_objective(model, fixed + shipping, 'minimize')
    return model


def solution_from_model(data: dict, values: dict) -> dict:
    facilities = range(1, data['num_facilities'] + 1)
    customers = range(1, data['num_customers'] + 1)
    return {
        'facility_open': [int(round(values[f'y_{i}'])) for i in facilities],
        'shipment_fractions': [[float(values[f'x_{i}_{j}']) for j in customers]
                               for i in facilities],
    }


def model_from_solution(data: dict, solution: dict) -> dict:
    values = {}
    for i in range(data['num_facilities']):
        values[f'y_{i+1}'] = solution['facility_open'][i]
        for j in range(data['num_customers']):
            values[f'x_{i+1}_{j+1}'] = solution['shipment_fractions'][i][j]
    return values
