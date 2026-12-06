import math
import random

OBJECTIVE_SENSE = 'minimize'
ABS_TOL = 1e-6
REL_TOL = 1e-6


def _le(left, right):
    return left <= right or left - right <= ABS_TOL + REL_TOL * max(abs(left), abs(right))


def _finite(value):
    return isinstance(value, (int, float)) and math.isfinite(value)


def _sequence(value):
    return isinstance(value, (list, tuple))


def _at(values, index):
    if _sequence(values) and index < len(values):
        return values[index]
    return None


def _count_errors(data):
    errors = []
    for field in ('n_customers', 'n_facilities'):
        value = data.get(field)
        if type(value) is not int or value < 0:
            errors.append(f'{field} must specify a nonnegative integer count.')
    return errors


def check_objects(data):
    errors = _count_errors(data)
    if errors:
        return errors
    n = data['n_customers']
    m = data['n_facilities']
    demands = data.get('customer_demands')
    capacities = data.get('facility_capacities')
    opening = data.get('opening_costs')
    costs = data.get('assignment_costs')
    for field, values, size in (('customer_demands', demands, n), ('facility_capacities', capacities, m), ('opening_costs', opening, m), ('assignment_costs', costs, n)):
        if _sequence(values) and len(values) > size:
            errors.append(f'{field} contains entries beyond its declared count of {size}.')
    totals_available = True
    for i in range(n):
        demand = _at(demands, i)
        if not _finite(demand):
            totals_available = False
        if not _finite(demand) or demand < 0:
            errors.append(f'Customer {i + 1} requires a finite nonnegative demand.')
        row = _at(costs, i)
        if _sequence(row) and len(row) > m:
            errors.append(f'Customer {i + 1} has assignment costs beyond the {m} declared facilities.')
        for j in range(m):
            cost = _at(row, j)
            if not _finite(cost) or cost < 0:
                errors.append(f'Customer {i + 1}, facility {j + 1} requires a finite nonnegative whole-demand assignment cost.')
    for j in range(m):
        capacity = _at(capacities, j)
        cost = _at(opening, j)
        conditions = []
        if not _finite(capacity):
            totals_available = False
        if not _finite(capacity) or capacity <= 0:
            conditions.append('a finite strictly positive capacity')
        if not _finite(cost) or cost < 0:
            conditions.append('a finite nonnegative opening cost')
        if conditions:
            errors.append(f'Candidate facility {j + 1} requires ' + ' and '.join(conditions) + '.')
    if not totals_available:
        errors.append('The set of candidate facilities requires every capacity and demand to check total capacity against total demand.')
    else:
        demand_sum = math.fsum(demands[i] for i in range(n))
        capacity_sum = math.fsum(capacities[j] for j in range(m))
        if not _le(demand_sum, capacity_sum):
            errors.append(f'The set of candidate facilities has total capacity {capacity_sum} below total demand {demand_sum}.')
    return errors


def _decision(value):
    if not _finite(value):
        return None
    for bit in (0, 1):
        if _le(value, bit) and _le(bit, value):
            return bit
    return value


def _vector(field, values, size, errors):
    if not _sequence(values) or len(values) != size:
        errors.append(f'{field} must contain exactly {size} entries.')
    result = []
    for k in range(size):
        value = _decision(_at(values, k))
        if value not in (0, 1):
            errors.append(f'{field}[{k + 1}] must be binary.')
        result.append(value)
    return result


def check_solution(data, solution):
    errors = _count_errors(data)
    if errors:
        return errors
    if not isinstance(solution, dict):
        return ['The solution must contain facility_open and customer_assignment.']
    n = data['n_customers']
    m = data['n_facilities']
    opened = _vector('facility_open', solution.get('facility_open'), m, errors)
    assignments = solution.get('customer_assignment')
    if not _sequence(assignments) or len(assignments) != n:
        errors.append(f'customer_assignment must contain exactly {n} customer rows.')
    loads = [[] for j in range(m)]
    load_known = [True] * m
    closed_customers = [[] for j in range(m)]
    for i in range(n):
        row = _vector(f'customer_assignment[{i + 1}]', _at(assignments, i), m, errors)
        if None not in row:
            total = math.fsum(row)
            if not (_le(1, total) and _le(total, 1)):
                errors.append(f'Customer {i + 1} must be assigned to exactly one facility.')
        demand = _at(data.get('customer_demands'), i)
        for j, value in enumerate(row):
            if value == 0:
                continue
            if value is None or not _finite(demand):
                load_known[j] = False
            else:
                loads[j].append(demand * value)
            if value is not None and value > 0 and opened[j] == 0:
                closed_customers[j].append(i + 1)
    for j in range(m):
        if closed_customers[j]:
            errors.append(f'Closed facility {j + 1} has assigned customers {closed_customers[j]}.')
        if opened[j] == 1:
            capacity = _at(data.get('facility_capacities'), j)
            if not load_known[j] or not _finite(capacity):
                errors.append(f'Facility {j + 1} requires a known load and capacity to check its capacity limit.')
            else:
                load = math.fsum(loads[j])
                if not _le(load, capacity):
                    errors.append(f'Facility {j + 1} has load {load} above capacity {capacity}.')
    return errors


def solution_objective(data, solution):
    n = data['n_customers']
    m = data['n_facilities']
    opened = solution['facility_open']
    assigned = solution['customer_assignment']
    fixed = math.fsum(data['opening_costs'][j] * _decision(opened[j]) for j in range(m))
    transport = math.fsum(data['assignment_costs'][i][j] * _decision(assigned[i][j]) for i in range(n) for j in range(m))
    return fixed + transport


def random_solutions(data, seed, count):
    if count <= 0 or check_objects(data):
        return []
    n = data['n_customers']
    m = data['n_facilities']
    if n and not m:
        return []
    rng = random.Random(seed)
    demands = data['customer_demands']
    capacities = data['facility_capacities']
    seen = set()
    results = []

    def record(suppliers, opened):
        key = (tuple(suppliers), tuple(opened))
        if key in seen:
            return
        seen.add(key)
        candidate = {'facility_open': opened, 'customer_assignment': [[int(j == supplier) for j in range(m)] for supplier in suppliers]}
        if not check_solution(data, candidate):
            results.append(candidate)

    for attempt in range(max(24, 6 * count)):
        order = list(range(n))
        rng.shuffle(order)
        if attempt % 4 != 3:
            order.sort(key=lambda i: demands[i], reverse=True)
        loads = [0] * m
        suppliers = [-1] * n
        for i in order:
            fits = [j for j in range(m) if _le(loads[j] + demands[i], capacities[j])]
            if not fits:
                break
            rng.shuffle(fits)
            if attempt % 3 == 0:
                chosen = min(fits, key=lambda j: capacities[j] - loads[j])
            elif attempt % 3 == 1:
                chosen = max(fits, key=lambda j: capacities[j] - loads[j])
            else:
                chosen = fits[0]
            suppliers[i] = chosen
            loads[chosen] += demands[i]
        else:
            used = set(suppliers)
            record(suppliers, [1 if j in used else rng.randrange(2) for j in range(m)])
            if len(results) == count:
                return results

    # Cyclic assignments provide additional candidates for the supplied synthetic generator.
    offsets = list(range(m)) if n else [0]
    rng.shuffle(offsets)
    for offset in offsets:
        suppliers = [(i + offset) % m for i in range(n)]
        loads = [0] * m
        for i, j in enumerate(suppliers):
            loads[j] += demands[i]
        if any(not _le(loads[j], capacities[j]) for j in range(m)):
            continue
        used = set(suppliers)
        unused = [j for j in range(m) if j not in used]
        rng.shuffle(unused)
        start = rng.getrandbits(len(unused))
        for step in range(1 << len(unused)):
            mask = start ^ step
            opened = [int(j in used) for j in range(m)]
            for bit, j in enumerate(unused):
                opened[j] = (mask >> bit) & 1
            record(suppliers, opened)
            if len(results) == count:
                return results
    return results
