import itertools
import math
import random


OBJECTIVE_SENSE = 'maximize'
ABS_TOL = 1e-6
REL_TOL = 1e-6


def _binary(value):
    if not isinstance(value, (int, float)) or not -2 < value < 3:
        return None
    for bit in (0, 1):
        tolerance = ABS_TOL + REL_TOL * max(abs(value), bit)
        if abs(value - bit) <= tolerance:
            return bit
    return None


def _bits(solution, field, size, errors):
    values = solution.get(field) if isinstance(solution, dict) else None
    if not isinstance(values, (list, tuple)):
        errors.append(f'{field} must contain a binary decision for each of its {size} entries.')
        return [None] * size
    if len(values) != size:
        errors.append(f'{field} has {len(values)} entries, expected {size}.')
    bits = [None] * size
    for index in range(min(size, len(values))):
        bits[index] = _binary(values[index])
        if bits[index] is None:
            errors.append(f'{field}[{index}] must be binary.')
    return bits


def _point(data, field, index):
    points = data.get(field)
    if isinstance(points, (list, tuple)) and index < len(points):
        point = points[index]
        if isinstance(point, (list, tuple)) and len(point) == 2:
            if all(isinstance(v, (int, float)) and math.isfinite(v) for v in point):
                return point
    raise ValueError(f'{field}[{index}] needs two finite coordinates.')


def _customer_geometry(data):
    size = data.get('n_customers')
    if type(size) is not int or size < 0:
        raise ValueError('The customer count is missing or invalid.')
    radius = data.get('coverage_distance')
    if not isinstance(radius, (int, float)) or not math.isfinite(radius):
        raise ValueError('The coverage distance is missing or invalid.')
    customers = [_point(data, 'customer_coordinates', i) for i in range(size)]
    return customers, radius


def _coverage(customers, radius, sites):
    return [int(any(math.dist(customer, site) <= radius for site in sites))
            for customer in customers]


def check_solution(data, solution):
    errors = []
    opened = _bits(solution, 'open_site', data['n_sites'], errors)
    reported = _bits(solution, 'covered_customer', data['n_customers'], errors)
    open_count = opened.count(1)
    budget = data['maximum_number_of_facilities']
    if open_count > budget:
        errors.append(f'{open_count} facilities are open but the limit is {budget}.')
    try:
        customers, radius = _customer_geometry(data)
        sites = [_point(data, 'site_coordinates', j) for j, bit in enumerate(opened) if bit == 1]
        covered = _coverage(customers, radius, sites)
        unknown_sites = [_point(data, 'site_coordinates', j) for j, bit in enumerate(opened) if bit is None]
    except ValueError as exc:
        errors.append(f'Customer coverage cannot be checked. {exc}')
        return errors
    for i, bit in enumerate(reported):
        if bit == 0 and covered[i]:
            errors.append(f'Customer {i} is within range of an open facility but is marked uncovered.')
        elif bit == 1 and not covered[i]:
            if not any(math.dist(customers[i], site) <= radius for site in unknown_sites):
                errors.append(f'Customer {i} is marked covered but has no open facility within range.')
    return errors


def solution_objective(data, solution):
    errors = []
    opened = _bits(solution, 'open_site', data['n_sites'], errors)
    if errors:
        raise ValueError(' '.join(errors))
    customers, radius = _customer_geometry(data)
    sites = [_point(data, 'site_coordinates', j) for j, bit in enumerate(opened) if bit == 1]
    covered = _coverage(customers, radius, sites)
    return math.fsum(data['customer_demands'][i] for i, bit in enumerate(covered) if bit)


def check_objects(data):
    rows = data.get('customers_by_site')
    has_rows = isinstance(rows, (list, tuple))
    if not has_rows:
        rows = []
    size = data.get('n_sites')
    if type(size) is not int or size < 0:
        return [f'Coverage set {j} cannot be matched to a candidate site because n_sites is missing or invalid.' for j in range(len(rows))] or ['The candidate site count is missing or invalid.']
    errors = []
    try:
        customers, radius = _customer_geometry(data)
        geometry_error = None
    except ValueError as exc:
        geometry_error = str(exc)
    for j in range(max(size, len(rows))):
        label = f'Coverage set for site {j}'
        if j >= size:
            errors.append(f'{label} has no corresponding candidate site.')
            continue
        if j >= len(rows):
            errors.append(f'{label} is missing.')
            continue
        if geometry_error:
            errors.append(f'{label} cannot be checked. {geometry_error}')
            continue
        try:
            site = _point(data, 'site_coordinates', j)
        except ValueError as exc:
            errors.append(f'{label} cannot be checked. {exc}')
            continue
        row = rows[j]
        if not isinstance(row, (list, tuple, set, frozenset)):
            errors.append(f'{label} must contain customer indices.')
            continue
        if any(type(i) is not int or not 0 <= i < len(customers) for i in row):
            errors.append(f'{label} contains an invalid customer index.')
            continue
        members = set(row)
        expected = {i for i, customer in enumerate(customers) if math.dist(customer, site) <= radius}
        if members != expected:
            errors.append(f'{label} omits {len(expected - members)} in-range customers and includes {len(members - expected)} out-of-range customers.')
        elif len(members) != len(row):
            errors.append(f'{label} repeats a customer index in its set representation.')
    return errors


def random_solutions(data, seed, count):
    if count <= 0:
        return []
    rng = random.Random(seed)
    size = data['n_sites']
    limit = min(size, data['maximum_number_of_facilities'])
    customers, radius = _customer_geometry(data)
    sites = [_point(data, 'site_coordinates', j) for j in range(size)]
    seen = set()
    selections = []
    for _ in range(2 * count + 8):
        selected = tuple(sorted(rng.sample(range(size), rng.randint(0, limit))))
        if selected not in seen:
            seen.add(selected)
            selections.append(selected)
            if len(selections) == count:
                break
    if len(selections) < count:
        order = list(range(size))
        rng.shuffle(order)
        for k in range(limit + 1):
            for subset in itertools.combinations(order, k):
                selected = tuple(sorted(subset))
                if selected not in seen:
                    selections.append(selected)
                    if len(selections) == count:
                        break
            if len(selections) == count:
                break
    results = []
    for selected in selections:
        opened = [0] * size
        for j in selected:
            opened[j] = 1
        covered = _coverage(customers, radius, [sites[j] for j in selected])
        results.append({'open_site': opened, 'covered_customer': covered})
    return results
