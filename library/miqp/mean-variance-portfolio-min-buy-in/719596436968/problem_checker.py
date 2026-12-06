import itertools
import random

import numpy as np


OBJECTIVE_SENSE = 'minimize'
ABS_TOL = 1e-6
REL_TOL = 1e-6


def _le(left, right):
    return left <= right + ABS_TOL + REL_TOL * np.maximum(np.abs(left), np.abs(right))


def _asset_count(data):
    value = data.get('n_assets')
    if isinstance(value, (bool, np.bool_)) or not isinstance(value, (int, np.integer)) or value < 0:
        return None
    return int(value)


def _array(record, field, shape):
    if not isinstance(record, dict) or field not in record:
        return None
    try:
        values = np.asarray(record[field])
        if values.shape != shape or values.dtype.kind not in 'biuf':
            return None
        values = np.asarray(values, dtype=float)
        if np.all(np.isfinite(values)):
            return values
    except (TypeError, ValueError, OverflowError):
        pass
    return None


def check_solution(data, solution):
    n = _asset_count(data)
    if n is None:
        return ['The asset count is missing or invalid.']
    issues = []
    x = _array(solution, 'holdings', (n,))
    z = _array(solution, 'selected_assets', (n,))
    if x is None:
        issues.append(f'holdings must contain {n} finite real numbers in asset order.')
    else:
        for i in np.flatnonzero(~_le(0.0, x)):
            issues.append(f'Asset {i + 1} has a negative holding.')
        total = float(np.sum(x))
        if not np.isfinite(total) or not (_le(total, 1.0) and _le(1.0, total)):
            issues.append(f'Total holdings are {total} and must equal 1.')
        returns = _array(data, 'expected_returns', (n,))
        target = _array(data, 'minimum_return', ())
        if returns is None or target is None:
            issues.append('Expected return cannot be checked from the supplied returns and target.')
        else:
            earned = float(returns @ x)
            if not np.isfinite(earned) or not _le(target, earned):
                issues.append(f'Portfolio return {earned} falls short of the required {float(target)} or is nonfinite.')
    if z is None:
        issues.append(f'selected_assets must contain {n} finite binary indicators in asset order.')
    else:
        near_zero = _le(0.0, z) & _le(z, 0.0)
        near_one = _le(1.0, z) & _le(z, 1.0)
        for i in np.flatnonzero(~(near_zero | near_one)):
            issues.append(f'Asset {i + 1} has a nonbinary selection indicator.')
        cap = _array(data, 'max_assets', ())
        if cap is None:
            issues.append('The selection limit is missing or invalid.')
        else:
            total = float(np.sum(z))
            if not np.isfinite(total) or not _le(total, cap):
                issues.append(f'The sum of selection indicators exceeds the limit of {float(cap)} or is nonfinite.')
    if x is not None and z is not None:
        for field in ('min_buy_in', 'max_buy_in'):
            bounds = _array(data, field, (n,))
            if bounds is None:
                issues.append(f'{field} must contain one finite bound per asset.')
                continue
            bound = bounds * z
            valid = _le(bound, x) if field == 'min_buy_in' else _le(x, bound)
            for i in np.flatnonzero(~(np.isfinite(bound) & valid)):
                issues.append(f'Asset {i + 1} violates its {field} bound for the submitted indicator.')
    return issues


def solution_objective(data, solution):
    n = _asset_count(data)
    x = _array(solution, 'holdings', (n,))
    q = _array(data, 'covariance_matrix', (n, n))
    if x is None or q is None:
        raise ValueError('Variance requires a finite holding for every asset and a finite asset-by-asset covariance matrix.')
    return float(x @ q @ x)


def _matrix_issue(matrix, name):
    if not np.all(np.isfinite(matrix)):
        return f'{name} contains a nonfinite entry.'
    if not np.all(_le(matrix, matrix.T)):
        return f'{name} is asymmetric.'
    if matrix.size:
        symmetric = 0.5 * matrix + 0.5 * matrix.T
        try:
            minimum = float(np.linalg.eigvalsh(symmetric)[0])
        except np.linalg.LinAlgError:
            return f'The eigenvalues of {name} could not be computed to check positive semidefiniteness.'
        if not np.isfinite(minimum) or not _le(0.0, minimum):
            return f'{name} fails the positive-semidefinite condition. Its smallest eigenvalue is {minimum}.'
    return None


def check_objects(data):
    n = _asset_count(data)
    if n is None:
        return ['covariance_matrix cannot be checked without a valid asset count.', 'extracted_diagonal cannot be checked without a valid asset count.']
    issues = []
    q = _array(data, 'covariance_matrix', (n, n))
    d = _array(data, 'extracted_diagonal', (n,))
    if q is None:
        issues.append(f'covariance_matrix must be a finite real {n} by {n} matrix to check symmetry and positive semidefiniteness.')
    else:
        issue = _matrix_issue(q, 'covariance_matrix')
        if issue is not None:
            issues.append(issue)
    if d is None:
        issues.append(f'extracted_diagonal requires {n} finite real entries to check nonnegativity and the residual covariance matrix.')
    else:
        for i in np.flatnonzero(~_le(0.0, d)):
            issues.append(f'extracted_diagonal is negative for asset {i + 1}.')
        if q is None:
            issues.append('extracted_diagonal requires a valid covariance_matrix to check positive semidefiniteness after subtraction.')
        else:
            residual = q.copy()
            indices = np.arange(n)
            residual[indices, indices] -= d
            issue = _matrix_issue(residual, 'covariance_matrix minus diag(extracted_diagonal)')
            if issue is not None:
                issues.append(issue)
    return issues


def _fill(lower, upper, order):
    weights = lower.copy()
    remaining = max(0.0, 1.0 - float(np.sum(weights)))
    for i in order:
        addition = min(remaining, upper[i] - weights[i])
        weights[i] += addition
        remaining -= addition
        if remaining <= 0.0:
            break
    return weights


def _portfolio(support, lower, upper, returns, target, rng):
    ids = list(support)
    lo = lower[ids]
    hi = upper[ids]
    if not _le(lo.sum(), 1.0) or not _le(1.0, hi.sum()):
        return None
    rates = returns[ids]
    order = list(range(len(ids)))
    rng.shuffle(order)
    best = _fill(lo, hi, sorted(order, key=lambda i: -rates[i]))
    best_return = float(rates @ best)
    if not _le(target, best_return):
        return None
    other = _fill(lo, hi, order)
    other_return = float(rates @ other)
    fraction = 1.0
    if other_return < target and other_return < best_return:
        fraction = max(0.0, min(1.0, (best_return - target) / (best_return - other_return)))
    weights = best + (rng.random() * fraction) * (other - best)
    x = np.zeros(len(returns))
    z = np.zeros(len(returns), dtype=int)
    x[ids] = weights
    z[ids] = 1
    return {'holdings': x.tolist(), 'selected_assets': z.tolist()}


def random_solutions(data, seed, count):
    rng = random.Random(seed)
    n = _asset_count(data)
    if count <= 0 or not n:
        return []
    returns = _array(data, 'expected_returns', (n,))
    lower = _array(data, 'min_buy_in', (n,))
    upper = _array(data, 'max_buy_in', (n,))
    target = _array(data, 'minimum_return', ())
    cap = min(n, int(data['max_assets']))
    if cap <= 0 or any(value is None for value in (returns, lower, upper, target)):
        return []
    lower = np.maximum(lower, 0.0)
    assets = [i for i in range(n) if lower[i] <= upper[i] and _le(lower[i], 1.0)]
    found = []
    seen = set()
    feasible_supports = set()

    def attempt(support):
        candidate = _portfolio(support, lower, upper, returns, float(target), rng)
        if candidate is None or check_solution(data, candidate):
            return
        selected = tuple(sorted(support))
        feasible_supports.add(selected)
        key = (selected, tuple(round(candidate['holdings'][i], 13) for i in selected))
        if key not in seen:
            seen.add(key)
            found.append(candidate)

    for trial in range(max(32, 4 * count)):
        order = assets.copy()
        rng.shuffle(order)
        mode = trial % 4
        if mode == 1:
            order.sort(key=lambda i: -returns[i])
        elif mode == 2:
            order.sort(key=lambda i: -upper[i])
        elif mode == 3:
            order.sort(key=lambda i: lower[i])
        support = []
        sizes = []
        minimum = maximum = 0.0
        for i in order:
            if not _le(minimum + lower[i], 1.0):
                continue
            support.append(i)
            minimum += lower[i]
            maximum += upper[i]
            if _le(1.0, maximum):
                sizes.append(len(support))
            if len(support) == cap:
                break
        rng.shuffle(sizes)
        for size in sizes:
            attempt(support[:size])
            if len(found) >= count:
                return found
    order = assets.copy()
    rng.shuffle(order)
    exhaustive_limit = min(len(order), cap) if len(order) <= 14 else 1
    for size in range(1, exhaustive_limit + 1):
        for support in itertools.combinations(order, size):
            attempt(support)
            if len(found) >= count:
                return found
    supports = sorted(feasible_supports)
    if supports:
        for _ in range(8 * count):
            attempt(rng.choice(supports))
            if len(found) >= count:
                break
    return found
