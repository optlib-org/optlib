import itertools
import math
import random

import numpy as np


OBJECTIVE_SENSE = 'minimize'
ATOL = 1e-6
RTOL = 1e-6


def _le(a, b):
    return a <= b or a - b <= ATOL + RTOL * max(abs(a), abs(b))


def _close(a, b):
    return _le(a, b) and _le(b, a)


def _number(value):
    if not isinstance(value, (int, float, np.integer, np.floating, np.bool_)):
        return None
    try:
        value = float(value)
    except (ValueError, OverflowError):
        return None
    return value if math.isfinite(value) else None


def _count(value):
    return isinstance(value, (int, np.integer)) and not isinstance(value, bool) and value >= 0


def _length(value):
    if isinstance(value, (list, tuple, np.ndarray)):
        try:
            return len(value)
        except TypeError:
            pass
    return None


def _solution_vector(solution, name, p, errors):
    values = solution.get(name) if isinstance(solution, dict) else None
    if _length(values) != p:
        errors.append(f'{name} must contain exactly {p} entries.')
        return [None] * p
    result = [_number(v) for v in values]
    for j, value in enumerate(result):
        if value is None:
            errors.append(f'{name}[{j}] must be a finite real number.')
    return result


def check_solution(data, solution):
    p, k = data['p'], data['k']
    m = _number(data.get('big_m'))
    errors = []
    beta = _solution_vector(solution, 'beta', p, errors)
    z = _solution_vector(solution, 'z', p, errors)
    for j, value in enumerate(z):
        if value is None:
            continue
        if _close(value, 0.0):
            z[j] = 0
        elif _close(value, 1.0):
            z[j] = 1
        else:
            errors.append(f'z[{j}] must be binary.')
        if beta[j] is not None and m is not None:
            limit = m * z[j]
            if not (_le(-limit, beta[j]) and _le(beta[j], limit)):
                errors.append(f'beta[{j}] violates the bounds implied by big_m and z[{j}].')
    if m is None:
        errors.append('The coefficient bounds require a finite big_m.')
    if all(value is not None for value in z) and not _le(sum(z), k):
        errors.append(f'The sum of the selection indicators exceeds k = {k}.')
    return errors


def _real_array(values, shape, name):
    array = np.asarray(values)
    if array.shape != shape or array.dtype.kind not in 'biuf':
        raise ValueError(f'{name} must be a real array with shape {shape}.')
    array = np.asarray(array, dtype=float)
    if not np.all(np.isfinite(array)):
        raise ValueError(f'{name} must contain finite entries.')
    return array


def solution_objective(data, solution):
    n, p = data['n'], data['p']
    x = _real_array(data['x'], (n, p), 'x')
    y = _real_array(data['y'], (n,), 'y')
    beta = _real_array(solution['beta'], (p,), 'beta')
    residual = y - x @ beta
    return float(0.5 * np.dot(residual, residual))


def random_solutions(data, seed, count):
    if count <= 0:
        return []
    rng = random.Random(seed)
    p, k = data['p'], data['k']
    m = float(data['big_m'])
    features = list(range(p))
    rng.shuffle(features)
    results = []
    if k == 0 or m <= 0:
        sizes = list(range(k + 1))
        rng.shuffle(sizes)
        for size in sizes:
            for support in itertools.combinations(features, size):
                z = [0] * p
                for j in support:
                    z[j] = 1
                candidate = {'beta': [0.0] * p, 'z': z}
                if not check_solution(data, candidate):
                    results.append(candidate)
                    if len(results) == count:
                        return results
        return results
    seen = set()
    for attempt in range(8 * count + 16):
        size = rng.randint(0 if attempt == 0 else 1, k)
        support = sorted(rng.sample(features, size))
        beta, z = [0.0] * p, [0] * p
        for j in support:
            z[j] = 1
            beta[j] = m * (2.0 * rng.random() - 1.0)
        key = tuple((j, beta[j]) for j in support)
        if key not in seen:
            candidate = {'beta': beta, 'z': z}
            if not check_solution(data, candidate):
                results.append(candidate)
                seen.add(key)
                if len(results) == count:
                    break
    return results


def _fits_box(beta, row_basis, m):
    if _le(float(np.max(np.abs(beta))), m):
        return True
    width = len(beta)
    rank = row_basis.shape[0]
    nullity = width - rank
    if nullity == 0:
        return False
    # All least-squares coefficients are beta + null_basis @ t. A nonempty
    # intersection with a finite box has a vertex with nullity independent
    # active faces, even when the minimum-norm coefficient is outside it.
    null_basis = np.linalg.qr(row_basis.T, mode='complete')[0][:, rank:]
    radius = (max(0.0, m) + ATOL) / (1.0 - RTOL)
    eps = np.finfo(float).eps
    for indices in itertools.combinations(range(width), nullity):
        rows = list(indices)
        faces = null_basis[rows, :]
        if np.linalg.matrix_rank(faces) != nullity:
            continue
        for signs in itertools.product((-1.0, 1.0), repeat=nullity):
            target = radius * np.asarray(signs) - beta[rows]
            shift = np.linalg.solve(faces, target)
            candidate = beta + null_basis @ shift
            peak = float(np.max(np.abs(candidate)))
            rounding = 16.0 * eps * max(1.0, radius, peak) * width
            if peak <= radius + rounding:
                return True
    return False


def _bound_preserves_optimum(x, y, k, m):
    if not _le(0.0, m):
        return False
    if k == 0 or not np.any(y):
        return True
    n, p = x.shape
    u, singular, vt = np.linalg.svd(x, full_matrices=False)
    eps = np.finfo(float).eps
    rank = int(np.count_nonzero(singular > eps * max(n, p) * singular[0]))
    if rank == 0:
        return True
    # Restricting a full-column-rank matrix to a subset of columns cannot
    # decrease its smallest singular value. Every fitted response is an
    # orthogonal projection and has norm at most the norm of y.
    if rank == p and _le(float(np.linalg.norm(y)) / float(singular[-1]), m):
        return True
    # The component of y orthogonal to all features contributes the same
    # loss to every support. Remove it before comparing supports.
    target = u[:, :rank].T @ y
    design = singular[:rank, None] * vt[:rank, :]
    if k == p:
        beta = vt[:rank, :].T @ (target / singular[:rank])
        return _fits_box(beta, vt[:rank, :], m)
    best = math.inf
    best_with_witness = math.inf
    rounding = 32.0 * eps * max(n, p) * float(np.linalg.norm(target))
    # Every smaller support is contained in one of size k. Its coefficients
    # can be extended by zeros, including when the box is binding.
    for support in itertools.combinations(range(p), k):
        a = design[:, list(support)]
        left, s, right = np.linalg.svd(a, full_matrices=False)
        r = int(np.count_nonzero(s > eps * max(a.shape) * s[0]))
        coordinates = left[:, :r].T @ target
        error = float(np.linalg.norm(target - left[:, :r] @ coordinates))
        best = min(best, error)
        if error > best + rounding or error >= best_with_witness:
            continue
        beta = right[:r, :].T @ (coordinates / s[:r])
        if _fits_box(beta, right[:r, :], m):
            best_with_witness = error
            if error <= rounding:
                return True
    return best_with_witness <= best + rounding


def check_objects(data):
    errors = []
    n, p = data.get('n'), data.get('p')
    if not _count(p):
        return ['Feature columns require a valid feature count p.', 'The coefficient bound requires a valid feature count p.']
    raw = data.get('x')
    row_count = _length(raw)
    valid_rows = _count(n) and n > 0 and row_count == n
    widths = [_length(row) for row in raw] if row_count is not None else []
    exact_shape = valid_rows and all(width == p for width in widths)
    extra = max((width for width in widths if width is not None), default=0)
    for j in range(p, extra):
        errors.append(f'Feature column x[:, {j}] exceeds the declared feature count p.')
    x = np.empty((n, p), dtype=float) if valid_rows else None
    complete = exact_shape
    for j in range(p):
        label = f'Feature column x[:, {j}]'
        if not valid_rows or any(width is None or width <= j for width in widths):
            errors.append(f'{label} requires a value for each of the n observations to check its mean and norm.')
            complete = False
            continue
        values = [_number(row[j]) for row in raw]
        if any(v is None for v in values):
            errors.append(f'{label} requires finite real observations to check its mean and norm.')
            complete = False
            continue
        x[:, j] = values
        mean = math.fsum(v / n for v in values)
        norm = math.hypot(*values)
        failed = []
        if not _close(mean, 0.0):
            failed.append(f'mean {mean:.12g} must be zero')
        if not math.isfinite(norm) or not _close(norm, 1.0):
            failed.append(f'Euclidean norm {norm:.12g} must be one')
        if failed:
            errors.append(f'{label} fails standardization because ' + ' and '.join(failed) + '.')
    k, m = data.get('k'), _number(data.get('big_m'))
    if m is None or not complete or not _count(k) or k > p:
        errors.append('The coefficient bound big_m requires a finite value, a complete n by p design, and a budget from zero through p to check preservation of an optimal fit.')
        return errors
    try:
        y = _real_array(data.get('y'), (n,), 'y')
    except (TypeError, ValueError, OverflowError):
        errors.append('The coefficient bound big_m requires n finite response values to check preservation of an optimal fit.')
        return errors
    if not _bound_preserves_optimum(x, y, k, m):
        errors.append('The coefficient bound big_m excludes every optimal fit with at most k nonzero coefficients.')
    return errors