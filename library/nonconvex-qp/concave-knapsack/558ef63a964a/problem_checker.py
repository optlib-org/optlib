import math
import random

OBJECTIVE_SENSE = 'minimize'
ABS_TOL = 1e-6
REL_TOL = 1e-6


def _number(value):
    if isinstance(value, (bool, str, bytes)):
        return None
    try:
        value = float(value)
    except (TypeError, ValueError, OverflowError):
        return None
    return value if math.isfinite(value) else None


def _vector(record, field):
    values = record.get(field) if hasattr(record, 'get') else None
    if isinstance(values, (str, bytes, dict)):
        return ()
    if not hasattr(values, '__len__') or not hasattr(values, '__getitem__'):
        return ()
    return values


def _entry(values, i):
    return _number(values[i]) if i < len(values) else None


def _size(data):
    n = data.get('n')
    if isinstance(n, bool) or not isinstance(n, int) or n < 1:
        raise ValueError('n must be a positive integer.')
    return n


def _tolerance(left, right):
    return ABS_TOL + REL_TOL * max(abs(left), abs(right))


def check_objects(data):
    try:
        n = _size(data)
    except ValueError as error:
        return [str(error)]
    curvature = _vector(data, 'curvatures')
    lower = _vector(data, 'lower_bounds')
    upper = _vector(data, 'upper_bounds')
    issues = []
    for i in range(n):
        d = _entry(curvature, i)
        if d is None or d <= 0.0:
            issues.append(f'Item {i + 1} cost term requires a finite, strictly positive curvature.')
        lo = _entry(lower, i)
        hi = _entry(upper, i)
        if lo is None or hi is None or hi <= lo:
            issues.append(f'Item {i + 1} quantity interval requires finite bounds with upper strictly greater than lower.')
    for i in range(n, len(curvature)):
        issues.append(f'Cost term {i + 1} has no corresponding item among the {n} items.')
    for i in range(n, max(len(lower), len(upper))):
        issues.append(f'Quantity interval {i + 1} has no corresponding item among the {n} items.')
    return issues


def check_solution(data, solution):
    try:
        n = _size(data)
    except ValueError as error:
        return [str(error)]
    quantities = _vector(solution, 'quantities')
    lower = _vector(data, 'lower_bounds')
    upper = _vector(data, 'upper_bounds')
    weights = _vector(data, 'weights')
    issues = []
    if len(quantities) != n:
        issues.append(f'Expected {n} quantities, received {len(quantities)}.')
    products = []
    for i in range(n):
        x = _entry(quantities, i)
        if x is None:
            issues.append(f'Item {i + 1} requires a finite real quantity.')
            continue
        lo = _entry(lower, i)
        hi = _entry(upper, i)
        if lo is None:
            issues.append(f'Item {i + 1} has no finite lower bound to check.')
        elif lo - x > _tolerance(x, lo):
            issues.append(f'Item {i + 1} quantity {x} is below its lower bound {lo}.')
        if hi is None:
            issues.append(f'Item {i + 1} has no finite upper bound to check.')
        elif x - hi > _tolerance(x, hi):
            issues.append(f'Item {i + 1} quantity {x} is above its upper bound {hi}.')
        a = _entry(weights, i)
        if a is not None:
            products.append(a * x)
    rhs = _number(data.get('rhs'))
    if rhs is None or len(products) != n or not all(map(math.isfinite, products)):
        issues.append('The weighted equality requires a finite right-hand side and a finite contribution from every item.')
    else:
        try:
            total = math.fsum(products)
        except OverflowError:
            issues.append('The weighted total exceeds the finite numerical range.')
        else:
            if abs(total - rhs) > _tolerance(total, rhs):
                issues.append(f'Weighted total {total} differs from the required total {rhs}.')
    return issues


def solution_objective(data, solution):
    n = _size(data)
    quantities = _vector(solution, 'quantities')
    costs = _vector(data, 'linear_costs')
    curvatures = _vector(data, 'curvatures')
    if any(len(values) != n for values in (quantities, costs, curvatures)):
        raise ValueError('The objective requires one quantity, linear cost, and curvature per item.')
    terms = []
    for i in range(n):
        x = _entry(quantities, i)
        c = _entry(costs, i)
        d = _entry(curvatures, i)
        if x is None or c is None or d is None:
            raise ValueError(f'Item {i + 1} requires finite numeric inputs to its cost term.')
        terms.append(x * (c - 0.5 * d * x))
    return math.fsum(terms)


def _fill_vertex(order, lower, upper, weights, remaining):
    x = lower.copy()
    for i in order:
        if remaining <= 0.0:
            break
        capacity = weights[i] * (upper[i] - lower[i])
        if remaining < capacity:
            x[i] += remaining / weights[i]
            break
        x[i] = upper[i]
        remaining -= capacity
    return x


def random_solutions(data, seed, count):
    if count <= 0:
        return []
    n = _size(data)
    rng = random.Random(seed)
    weights = list(data['weights'])
    lower = list(data['lower_bounds'])
    upper = list(data['upper_bounds'])
    rhs = data['rhs']
    minimum = math.fsum(weights[i] * lower[i] for i in range(n))
    capacities = [weights[i] * (upper[i] - lower[i]) for i in range(n)]
    total_capacity = math.fsum(capacities)
    remaining = rhs - minimum
    fraction = min(1.0, max(0.0, remaining / total_capacity))
    center = [lower[i] + fraction * (upper[i] - lower[i]) for i in range(n)]
    order = list(range(n))
    rng.shuffle(order)
    results = []
    seen = set()
    for attempt in range(4 * count + 4):
        if attempt == 1:
            order.reverse()
        elif attempt > 1:
            rng.shuffle(order)
        if attempt == 2:
            x = center.copy()
        else:
            x = _fill_vertex(order, lower, upper, weights, remaining)
            if attempt >= 3 and attempt % 2:
                t = rng.random()
                x = [xi + t * (ci - xi) for xi, ci in zip(x, center)]
        key = tuple(x)
        candidate = {'quantities': x}
        if key not in seen and not check_solution(data, candidate):
            seen.add(key)
            results.append(candidate)
            if len(results) == count or n == 1 or remaining == 0.0 or remaining == total_capacity:
                break
    return results
