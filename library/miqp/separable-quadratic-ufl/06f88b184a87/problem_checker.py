import math
import random
import numpy as np


OBJECTIVE_SENSE = 'minimize'
ABS_TOL = 1e-6
REL_TOL = 1e-6


def _is_vector(value):
    return isinstance(value, (list, tuple)) or (isinstance(value, np.ndarray) and value.ndim >= 1)


def _number(value):
    if not isinstance(value, (int, float, np.integer, np.floating, np.bool_)):
        return None
    try:
        value = float(value)
    except OverflowError:
        return None
    return value if math.isfinite(value) else None


def _close(a, b):
    return abs(a - b) <= ABS_TOL + REL_TOL * max(abs(a), abs(b))


def _read_vector(value, size, name, issues):
    if not _is_vector(value):
        issues.append(f'{name} must be an array with {size} entries.')
        return ()
    if len(value) != size:
        issues.append(f'{name} has {len(value)} entries and requires {size}.')
    return value


def check_objects(data):
    count = data.get('num_customers')
    if isinstance(count, bool) or not isinstance(count, (int, np.integer)) or count < 0:
        return ['num_customers must give a nonnegative integer customer count.']
    demands = data.get('customer_demands')
    if not _is_vector(demands):
        demands = ()
        if count == 0:
            return ['customer_demands must be an empty array for zero customers.']
    issues = []
    for j in range(max(count, len(demands))):
        if j >= count:
            issues.append(f'Customer {j + 1} lies outside the declared customer count.')
        if j >= len(demands):
            issues.append(f'Customer {j + 1} is missing the required unit demand.')
        else:
            demand = _number(demands[j])
            if demand is None or not _close(demand, 1.0):
                issues.append(f'Customer {j + 1} must have exactly one unit of demand.')
    return issues


def check_solution(data, solution):
    m = data['num_facilities']
    n = data['num_customers']
    if not isinstance(solution, dict):
        return ['The solution must contain facility_open and shipment_fractions arrays.']
    issues = []
    flags = _read_vector(solution.get('facility_open'), m, 'facility_open', issues)
    rows = _read_vector(solution.get('shipment_fractions'), m, 'shipment_fractions', issues)
    columns = [[] for _ in range(n)]
    for i in range(m):
        opened = None
        if i < len(flags):
            opened = _number(flags[i])
            if opened is None or not (_close(opened, 0.0) or _close(opened, 1.0)):
                issues.append(f'Facility {i + 1} must have a binary opening decision.')
        if i >= len(rows):
            continue
        row = _read_vector(rows[i], n, f'Shipments from facility {i + 1}', issues)
        for j in range(min(n, len(row))):
            amount = _number(row[j])
            pair = f'Shipment from facility {i + 1} to customer {j + 1}'
            if amount is None:
                issues.append(f'{pair} must be a finite real number.')
                continue
            columns[j].append(amount)
            if amount < 0.0 and not _close(amount, 0.0):
                issues.append(f'{pair} must be nonnegative.')
            if opened is not None and amount > opened and not _close(amount, opened):
                issues.append(f'{pair} exceeds the facility opening decision.')
    for j, column in enumerate(columns):
        if len(column) != m:
            continue
        try:
            balanced = _close(math.fsum(column), 1.0)
        except OverflowError:
            balanced = False
        if not balanced:
            issues.append(f'Shipments to customer {j + 1} must sum to one.')
    return issues


def solution_objective(data, solution):
    m = data['num_facilities']
    n = data['num_customers']
    flags = solution['facility_open']
    shipments = solution['shipment_fractions']
    costs = data['quadratic_shipping_costs']
    opening = math.fsum(float(data['opening_costs'][i]) * float(flags[i]) for i in range(m))
    shipping = math.fsum(float(costs[i][j]) * float(shipments[i][j]) ** 2
                         for i in range(m) for j in range(n))
    return opening + shipping


def random_solutions(data, seed, count):
    m = int(data['num_facilities'])
    n = int(data['num_customers'])
    if count <= 0 or (m == 0 and n > 0):
        return []
    if m == 0:
        return [{'facility_open': [], 'shipment_fractions': []}]

    rng = random.Random(seed)
    patterns = 1 << m
    mask = rng.randrange(patterns)
    # An odd stride visits every opening pattern once per cycle.
    stride = rng.getrandbits(m) | 1
    visited = 0
    results = []
    while len(results) < count:
        first_cycle = visited < patterns
        if not first_cycle and (n == 0 or m == 1):
            break
        current = mask
        mask = (mask + stride) % patterns
        visited += 1
        if n and current == 0:
            continue
        flags = [(current >> i) & 1 for i in range(m)]
        opened = [i for i in range(m) if flags[i]]
        if not first_cycle and len(opened) == 1:
            continue
        shipments = [[0.0] * n for _ in range(m)]
        for j in range(n):
            if len(opened) == 1:
                shipments[opened[0]][j] = 1.0
                continue
            # Spacings between sorted cuts split one unit among the selected facilities.
            suppliers = opened if j == 0 else rng.sample(opened, rng.randint(1, len(opened)))
            cuts = sorted(rng.random() for _ in range(len(suppliers) - 1))
            cuts.append(1.0)
            left = 0.0
            for i, right in zip(suppliers, cuts):
                shipments[i][j] = right - left
                left = right
        results.append({'facility_open': flags, 'shipment_fractions': shipments})
    return results
