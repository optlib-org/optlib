import random
import pyscipopt


parameter_schema = [
    {'name': 'n_accounts', 'type': 'integer', 'default': 30, 'minimum': 4, 'maximum': 240, 'role': 'size', 'description': 'Number of indivisible customer accounts.'},
    {'name': 'n_products', 'type': 'integer', 'default': 4, 'minimum': 1, 'maximum': 32, 'role': 'size', 'description': 'Number of products with sales targets.'}
]

DATA_FIELDS = {
    'n_accounts': 'Number of customer accounts, indexed from zero by j.',
    'n_products': 'Number of products, indexed from zero by i.',
    'sales': 'sales[j][i] is the number of units of product i bought by account j in the allocation period. Zero denotes no purchase.',
    'target': 'target[i] is the designated distributor\'s sales target in units of product i for the allocation period.'
}

SOLUTION_FIELDS = {
    'selected_accounts': 'Ascending list of distinct zero-based account indices assigned to the designated distributor. The other distributor receives all remaining accounts.'
}


def _distribute(rng, sales, product, buyers, volume):
    rng.shuffle(buyers)
    base, extra = divmod(volume, len(buyers))
    for position, account in enumerate(buyers):
        sales[account][product] = base + int(position < extra)

    for sweep in range(8):
        rng.shuffle(buyers)
        for position in range(0, len(buyers) - 1, 2):
            first, second = buyers[position:position + 2]
            total = sales[first][product] + sales[second][product]
            quantity = rng.randint(max(1, total - 99), min(99, total - 1))
            sales[first][product] = quantity
            sales[second][product] = total - quantity


def generate_data(seed: int, profile: dict) -> dict:
    rng = random.Random(seed)
    n = int(profile['n_accounts'])
    m = int(profile['n_products'])
    initial_assignment = {'selected_accounts': []}
    volumes = []
    for start in range(0, m, 4):
        block = [649, 759, 786, 888]
        rng.shuffle(block)
        for reference in block[:m - start]:
            half = (reference * n + 15) // 30
            volumes.append(2 * half + rng.randint(0, 1))

    accounts = list(range(n))
    products = list(range(m))
    rng.shuffle(accounts)
    rng.shuffle(products)
    sales = [[0] * m for j in range(n)]
    for k, i in enumerate(products):
        start = k * n // 120
        stop = (k + 1) * n // 120
        omitted = {accounts[t % n] for t in range(start, stop)}
        buyers = [j for j in accounts if j not in omitted]
        _distribute(rng, sales, i, buyers, volumes[i])

    target = [sum(row[i] for row in sales) // 2 for i in range(m)]
    data = {'n_accounts': n, 'n_products': m, 'sales': sales, 'target': target}
    data['feasibility_witness'] = model_from_solution(data, initial_assignment)
    return data


def build_model(data: dict) -> pyscipopt.Model:
    model = pyscipopt.Model('marketshare')
    accounts = range(data['n_accounts'])
    products = range(data['n_products'])
    sales = data['sales']
    x = [model.addVar(name=f'x_{j}', vtype='B', lb=0, ub=1) for j in accounts]
    s = [model.addVar(name=f's_{i}', vtype='C', lb=0, ub=None) for i in products]
    for i in products:
        terms = [s[i]]
        terms.extend(sales[j][i] * x[j] for j in accounts if sales[j][i] > 0)
        model.addCons(pyscipopt.quicksum(terms) == data['target'][i], name=f'balance_{i}')
    model.setObjective(pyscipopt.quicksum(s), 'minimize')
    return model


def solution_from_model(data: dict, values: dict) -> dict:
    selected = [j for j in range(data['n_accounts']) if values[f'x_{j}'] > 0.5]
    return {'selected_accounts': selected}


def model_from_solution(data: dict, solution: dict) -> dict:
    selected = set(solution['selected_accounts'])
    values = {f'x_{j}': int(j in selected) for j in range(data['n_accounts'])}
    for i, target in enumerate(data['target']):
        values[f's_{i}'] = target - sum(data['sales'][j][i] for j in selected)
    return values
