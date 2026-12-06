import math
import numpy as np
from pyscipopt import Model, quicksum
from pyscipopt.recipes.nonlinear import set_nonlinear_objective


parameter_schema = [
    {'name': 'capacity_fraction', 'type': 'number', 'role': 'difficulty', 'description': 'Available fraction of each resource total.', 'default': 0.75, 'minimum': 0.25, 'maximum': 0.85, 'adjustable': True},
    {'name': 'density_level', 'type': 'integer', 'role': 'difficulty', 'description': 'Target density in fifths for both the full symmetric Hessian and the linear cost vector.', 'default': 5, 'minimum': 1, 'maximum': 5, 'adjustable': True},
    {'name': 'num_items', 'type': 'integer', 'role': 'size', 'description': 'Number of selectable items.', 'default': 175, 'minimum': 12, 'maximum': 1400, 'adjustable': True},
    {'name': 'num_resources', 'type': 'integer', 'role': 'size', 'description': 'Number of knapsack resources.', 'default': 5, 'minimum': 1, 'maximum': 40, 'adjustable': True}
]

DATA_FIELDS = {
    'num_items': 'Number of selectable items, counted in items.',
    'num_resources': 'Number of knapsack dimensions, counted in resources.',
    'q': 'q[j][k] is the symmetric objective Hessian coefficient for items j and k, in objective units, with both triangles stored.',
    'eigenvalues': 'eigenvalues[t] is the prescribed eigenvalue at spectral position t+1, in objective units, ordered from largest to smallest including trailing zeros.',
    'linear_coefficients': 'linear_coefficients[j] is the linear cost of selecting item j, in objective units.',
    'resource_weights': 'resource_weights[i][j] is the amount of resource i consumed by selecting item j, in units of resource i.',
    'resource_capacities': 'resource_capacities[i] is the available amount of resource i, in units of that resource.'
}

SOLUTION_FIELDS = {
    'selected': 'selected[j] is 1 if item j is selected and 0 if it is omitted, in item order.'
}


def _rotation_pairs(n, rng):
    for _ in range(n.bit_length()):
        order = rng.permutation(n)
        for t in range(1, n, 2):
            yield order[t - 1], order[t]
    order = rng.permutation(n)
    for t in range(1, n):
        yield order[t - 1], order[t]
    for t in range(n - 1, 0, -1):
        yield order[t - 1], order[t]


def _affected_nonzeros(a, b, i, j):
    # The principal two-by-two block belongs to both the affected rows and columns.
    overlap = int(a[i] != 0) + 2 * int(a[j] != 0) + int(b[j] != 0)
    return 2 * (np.count_nonzero(a) + np.count_nonzero(b)) - overlap


def _hessian(spectrum, rank, density, rng):
    n = len(spectrum)
    matrix = np.diag(rng.permutation(spectrum))
    entries = rank
    target = round(density * n * n)
    for i, j in _rotation_pairs(n, rng):
        a, b = matrix[i], matrix[j]
        if a[i] == 0 and b[j] == 0:
            continue
        angle = rng.uniform(0.0, 2.0 * math.pi)
        c, s = math.cos(angle), math.sin(angle)
        u = c * a + s * b
        v = -s * a + c * b
        # Complete the two-sided rotation in the principal block before mirroring.
        diagonal_i = c * u[i] + s * u[j]
        shared = -s * u[i] + c * u[j]
        diagonal_j = -s * v[i] + c * v[j]
        u[i], u[j] = diagonal_i, shared
        v[i], v[j] = shared, diagonal_j
        next_entries = entries + _affected_nonzeros(u, v, i, j) - _affected_nonzeros(a, b, i, j)
        if next_entries >= target and next_entries - target >= target - entries:
            break
        matrix[i, :], matrix[j, :] = u, v
        matrix[:, i], matrix[:, j] = u, v
        entries = next_entries
        if entries >= target:
            break
    return matrix.tolist()


def generate_data(seed: int, profile: dict) -> dict:
    n = int(profile['num_items'])
    m = int(profile['num_resources'])
    fraction = float(profile['capacity_fraction'])
    level = int(profile['density_level'])
    if level != profile['density_level'] or not 1 <= level <= 5:
        raise ValueError('density_level must be an integer from 1 through 5')
    density = level / 5
    witness = {f'x_{j}': 0 for j in range(n)}
    rng = np.random.default_rng(seed)

    benchmark = (n, m, fraction, level) == (175, 5, 0.75, 5)
    rank = 31 if benchmark else int(rng.integers(2, n + 1))
    low = float(rng.uniform(1 / n, 2 / n))
    high = float(rng.uniform(math.sqrt(n) / 2, math.sqrt(n)))
    interior = rng.uniform(low, high, size=rank - 2).tolist()
    spectrum = [high] + sorted(interior, reverse=True) + [low] + [0.0] * (n - rank)
    q = _hessian(spectrum, rank, density, rng)

    count = round(density * n)
    if count == n:
        costs = rng.uniform(-1.0, 1.0, size=n).tolist()
    else:
        costs = [0.0] * n
        positions = rng.choice(n, size=count, replace=False).tolist()
        for j, cost in zip(positions, rng.uniform(-1.0, 1.0, size=count).tolist()):
            costs[j] = cost

    weights = rng.integers(1, 1001, size=(m, n)).tolist()
    capacities = [fraction * sum(row) for row in weights]
    return {
        'num_items': n, 'num_resources': m, 'q': q, 'eigenvalues': spectrum,
        'linear_coefficients': costs, 'resource_weights': weights,
        'resource_capacities': capacities, 'feasibility_witness': witness
    }


def build_model(data: dict) -> Model:
    model = Model('quadratic_knapsack')
    n = data['num_items']
    x = [model.addVar(name=f'x_{j}', vtype='B', lb=0, ub=1) for j in range(n)]
    for i, row in enumerate(data['resource_weights']):
        terms = [weight * x[j] for j, weight in enumerate(row) if weight != 0]
        if terms:
            model.addCons(quicksum(terms) <= data['resource_capacities'][i], name=f'capacity_{i}')

    q = data['q']
    linear = quicksum(c * x[j] for j, c in enumerate(data['linear_coefficients']) if c != 0)
    squares = quicksum(0.5 * q[j][j] * x[j] * x[j] for j in range(n) if q[j][j] != 0)
    pairs = quicksum(q[j][k] * x[j] * x[k] for j in range(n) for k in range(j + 1, n) if q[j][k] != 0)
    set_nonlinear_objective(model, linear + squares + pairs, 'minimize')
    return model


def solution_from_model(data: dict, values: dict) -> dict:
    return {'selected': [int(round(values[f'x_{j}'])) for j in range(data['num_items'])]}


def model_from_solution(data: dict, solution: dict) -> dict:
    return {f'x_{j}': solution['selected'][j] for j in range(data['num_items'])}
