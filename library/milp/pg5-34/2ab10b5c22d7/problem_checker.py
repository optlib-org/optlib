import math
import random

import numpy as np


OBJECTIVE_SENSE = 'minimize'
QUANTITY_TOLERANCE = 1e-7


def _solution_field(solution, name, shape, errors):
    try:
        values = np.asarray(solution[name])
    except (KeyError, TypeError, ValueError, OverflowError):
        errors.append(f'{name} is missing or cannot be read as a numeric array.')
        return None
    if values.shape != shape:
        errors.append(f'{name} must have shape {shape}, received {values.shape}.')
        return None
    if values.dtype.kind not in 'buif':
        errors.append(f'{name} must contain real numeric values.')
        return None
    return values


def check_solution(data, solution):
    n = data['num_customers']
    m = data['num_products']
    errors = []
    flags = _solution_field(solution, 'receives_shipment', (n,), errors)
    quantities = _solution_field(solution, 'shipped_quantity', (n, m), errors)
    if flags is not None:
        binary = (flags == 0) | (flags == 1)
        for i in np.flatnonzero(~binary):
            errors.append(f'receives_shipment[{i}] must be 0 or 1.')
    if quantities is None:
        return errors

    finite = np.isfinite(quantities)
    for i, j in np.argwhere(~finite):
        errors.append(f'shipped_quantity[{i}][{j}] must be finite.')
    for i, j in np.argwhere(finite & (quantities < -QUANTITY_TOLERANCE)):
        errors.append(f'shipped_quantity[{i}][{j}] must be nonnegative.')

    inventory = data['inventory']
    for j in range(m):
        if finite[:, j].all():
            total = np.sum(quantities[:, j], dtype=np.longdouble)
            if total > inventory[j] + QUANTITY_TOLERANCE:
                errors.append(f'Total shipments of product {j} exceed its inventory.')

    if flags is not None:
        demand = np.asarray(data['demand'])
        for i in range(n):
            if not binary[i]:
                continue
            upper = demand[i] if flags[i] == 1 else 0.0
            for j in np.flatnonzero(finite[i] & (quantities[i] > upper + QUANTITY_TOLERANCE)):
                errors.append(f'shipped_quantity[{i}][{j}] exceeds the upper bound for this shipment decision.')
            if flags[i] == 1 and finite[i].all():
                minimum = data['min_fill_fraction'] * math.fsum(demand[i])
                total = np.sum(quantities[i], dtype=np.longdouble)
                if total + QUANTITY_TOLERANCE < minimum:
                    errors.append(f'Customer {i} receives less than its minimum aggregate shipment.')
    return errors


def solution_objective(data, solution):
    flags = solution['receives_shipment']
    quantities = solution['shipped_quantity']
    customers = range(data['num_customers'])
    products = range(data['num_products'])
    fixed = math.fsum(data['fixed_reward'][i] * flags[i] for i in customers)
    variable = math.fsum(
        data['full_demand_revenue'][i][j] * (quantities[i][j] / data['demand'][i][j])
        for i in customers for j in products
    )
    return -(fixed + variable)


def random_solutions(data, seed, count):
    if count <= 0:
        return []
    rng = random.Random(seed)
    n = data['num_customers']
    m = data['num_products']
    demand = data['demand']
    stock = data['inventory']
    minimum = [data['min_fill_fraction'] * math.fsum(row) for row in demand]
    eligible = [
        i for i in range(n)
        if math.fsum(min(stock[j], demand[i][j]) for j in range(m)) >= minimum[i]
    ]
    empty = {'receives_shipment': [0] * n, 'shipped_quantity': [[0.0] * m for _ in range(n)]}
    if not eligible:
        return [empty]

    results = [empty] if count > 1 else []
    for _ in range(8 * count + 8):
        if len(results) >= count:
            break
        remaining = list(stock)
        flags = [0] * n
        shipments = [[0.0] * m for _ in range(n)]
        rng.shuffle(eligible)
        recipient_limit = rng.randint(1, len(eligible))
        recipients = 0
        for i in eligible:
            caps = [min(remaining[j], demand[i][j]) for j in range(m)]
            available = math.fsum(caps)
            if available < minimum[i]:
                continue
            target = rng.uniform(minimum[i], available)
            order = list(range(m))
            rng.shuffle(order)
            for j in order:
                amount = min(caps[j], target)
                shipments[i][j] = amount
                remaining[j] -= amount
                target -= amount
                if target <= 0.0:
                    break
            flags[i] = 1
            recipients += 1
            if recipients == recipient_limit:
                break
        candidate = {'receives_shipment': flags, 'shipped_quantity': shipments}
        if candidate not in results and not check_solution(data, candidate):
            results.append(candidate)
    return results or [empty]
