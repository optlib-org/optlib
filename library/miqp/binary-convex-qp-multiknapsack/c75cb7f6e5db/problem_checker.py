import random

import numpy as np


OBJECTIVE_SENSE = 'minimize'
ABS_TOL = 1e-6
REL_TOL = 1e-6


def _tolerance(a, b):
    return ABS_TOL + REL_TOL * np.maximum(np.abs(a), np.abs(b))


def _exceeds(a, b):
    return a - b > _tolerance(a, b)


def _real_array(value, shape, name):
    array = np.asarray(value)
    if array.shape != shape:
        raise ValueError(f'{name} must have shape {shape}, received {array.shape}.')
    if array.dtype.kind not in 'biuf':
        raise ValueError(f'{name} must contain real numeric values.')
    result = array.astype(float, copy=False)
    if not np.all(np.isfinite(result)):
        raise ValueError(f'{name} must contain finite values.')
    return result


def _resources(data):
    n, m = data['num_items'], data['num_resources']
    weights = _real_array(data['resource_weights'], (m, n), 'resource_weights')
    capacities = _real_array(data['resource_capacities'], (m,), 'resource_capacities')
    return weights, capacities


def check_solution(data, solution):
    n = data['num_items']
    if not isinstance(solution, dict) or 'selected' not in solution:
        return ['The solution must supply the selected vector.']
    try:
        x = _real_array(solution['selected'], (n,), 'selected')
    except (TypeError, ValueError, OverflowError) as error:
        return [str(error)]

    near_zero = np.abs(x) <= _tolerance(x, 0.0)
    near_one = np.abs(x - 1.0) <= _tolerance(x, 1.0)
    issues = [f'selected[{j}] must be binary, received {x[j]:.12g}.'
              for j in np.flatnonzero(~(near_zero | near_one))]
    try:
        weights, capacities = _resources(data)
    except (KeyError, TypeError, ValueError, OverflowError) as error:
        issues.append(f'Cannot check the resource capacities because of invalid instance data ({error}).')
        return issues
    usage = weights @ x
    for i in np.flatnonzero(_exceeds(usage, capacities)):
        issues.append(f'Resource {i} uses {usage[i]:.12g}, exceeding its capacity of {capacities[i]:.12g}.')
    return issues


def solution_objective(data, solution):
    n = data['num_items']
    x = _real_array(solution['selected'], (n,), 'selected')
    q = _real_array(data['q'], (n, n), 'q')
    c = _real_array(data['linear_coefficients'], (n,), 'linear_coefficients')
    return float(0.5 * (x @ q @ x) + c @ x)


def check_objects(data):
    try:
        n = data['num_items']
        q = _real_array(data['q'], (n, n), 'q')
    except (KeyError, TypeError, ValueError, OverflowError) as error:
        return [f'Quadratic objective matrix q cannot be checked for real symmetry ({error}).',
                f'Quadratic objective matrix q cannot be checked for positive semidefiniteness ({error}).']

    issues = []
    mismatch = np.argwhere(np.abs(q - q.T) > _tolerance(q, q.T))
    if mismatch.size:
        i, j = mismatch[0]
        issues.append(f'Quadratic objective matrix q violates symmetry at [{i}, {j}] and [{j}, {i}].')
    if n:
        # The symmetric part has exactly the same real quadratic form as q.
        try:
            smallest = float(np.linalg.eigvalsh(0.5 * q + 0.5 * q.T)[0])
            if not np.isfinite(smallest):
                issues.append('Quadratic objective matrix q has an indeterminate minimum eigenvalue.')
            elif _exceeds(0.0, smallest):
                issues.append(f'Quadratic objective matrix q violates positive semidefiniteness. Its symmetric part has minimum eigenvalue {smallest:.12g}.')
        except np.linalg.LinAlgError:
            issues.append('Quadratic objective matrix q could not be checked for positive semidefiniteness because the eigendecomposition failed.')
    return issues


def random_solutions(data, seed, count):
    if count <= 0:
        return []
    rng = random.Random(seed)
    weights, capacities = _resources(data)
    m, n = weights.shape
    order = list(range(n))
    results = []
    seen = set()

    def record(mask):
        if mask in seen:
            return
        candidate = {'selected': [(mask >> j) & 1 for j in range(n)]}
        if not check_solution(data, candidate):
            seen.add(mask)
            results.append(candidate)

    # Vary both the order and the target subset size across constructions.
    misses = 0
    while len(results) < count and misses < 12:
        rng.shuffle(order)
        target = rng.randrange(n + 1)
        mask = 0
        size = 0
        usage = np.zeros(m)
        for j in order:
            if size == target:
                break
            updated = usage + weights[:, j]
            if not np.any(_exceeds(updated, capacities)):
                mask |= 1 << j
                usage = updated
                size += 1
        previous = len(results)
        record(mask)
        misses = misses + 1 if len(results) == previous else 0

    if len(results) == count:
        return results

    # Complete sparse or nearly exhausted samples by branching on each item.
    rng.shuffle(order)
    lower = np.zeros((n + 1, m))
    for depth in reversed(range(n)):
        lower[depth] = lower[depth + 1] + np.minimum(weights[:, order[depth]], 0.0)
    stack = [(0, 0, np.zeros(m))]
    while stack and len(results) < count:
        depth, mask, usage = stack.pop()
        if np.any(_exceeds(usage + lower[depth], capacities)):
            continue
        if depth == n:
            record(mask)
            continue
        j = order[depth]
        branches = [(depth + 1, mask, usage),
                    (depth + 1, mask | (1 << j), usage + weights[:, j])]
        if rng.getrandbits(1):
            branches.reverse()
        stack.extend(branches)
    return results
