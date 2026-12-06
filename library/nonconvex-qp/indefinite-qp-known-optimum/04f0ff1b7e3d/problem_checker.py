import itertools
import random
import numpy as np

OBJECTIVE_SENSE = 'minimize'
TOL = 1e-6


def _integer(value, lower):
    return isinstance(value, (int, np.integer)) and not isinstance(value, (bool, np.bool_)) and value >= lower


def _array(value, shape, name):
    raw = np.asarray(value)
    if raw.shape != shape or raw.dtype.kind not in 'iuf':
        raise ValueError(f'{name} must be a real numeric array of shape {shape}.')
    result = raw.astype(float, copy=False)
    if not np.all(np.isfinite(result)):
        raise ValueError(f'{name} must contain only finite numbers.')
    return result


def _le(left, right):
    margin = TOL + TOL * np.maximum(np.abs(left), np.abs(right))
    return np.isfinite(left) & np.isfinite(right) & (left - right <= margin)


def _close(left, right):
    return bool(np.all(_le(left, right) & _le(right, left)))


def _decisions(data, solution):
    n = data['num_variables']
    if not _integer(n, 1):
        raise ValueError('num_variables must be a positive integer.')
    if not isinstance(solution, dict) or 'x' not in solution:
        raise ValueError('The solution must contain the decision vector x.')
    return _array(solution['x'], (n,), 'x')


def check_solution(data, solution):
    try:
        x = _decisions(data, solution)
    except (KeyError, ValueError, TypeError, OverflowError) as exc:
        return [str(exc)]
    issues = [f'x[{j + 1}] violates nonnegativity.' for j in np.flatnonzero(~_le(0.0, x))]
    try:
        r = data['num_constraints']
        if not _integer(r, 0):
            raise ValueError('num_constraints must be a nonnegative integer.')
        a = _array(data['constraint_coefficients'], (r, len(x)), 'constraint_coefficients')
        b = _array(data['constraint_upper_bounds'], (r,), 'constraint_upper_bounds')
    except (KeyError, ValueError, TypeError, OverflowError) as exc:
        return issues + [f'Cannot check the delivered inequalities ({exc}).']
    with np.errstate(over='ignore', invalid='ignore'):
        lhs = a @ x
        for i in np.flatnonzero(~_le(lhs, b)):
            issues.append(f'Inequality {i + 1} violates its upper bound (activity {lhs[i]:.12g}, bound {b[i]:.12g}).')
    return issues


def solution_objective(data, solution):
    x = _decisions(data, solution)
    n = len(x)
    q = _array(data['quadratic_coefficients'], (n, n), 'quadratic_coefficients')
    c = _array(data['linear_coefficients'], (n,), 'linear_coefficients')
    return float(0.5 * (x @ (q @ x)) + c @ x)


def _scalar(record, key):
    return float(_array(record[key], (), key))


def _geometry(block):
    kind = block['type']
    if kind == 'concave':
        alpha = _scalar(block, 'alpha')
        beta = _scalar(block, 'beta')
        vertices = np.array([[0.0, 0.0], [1.0 + beta, 1.0], [1.0, 1.0 + alpha]])
        if np.linalg.det(vertices[1:]) == 0.0:
            raise ValueError('The concave block triangle is degenerate.')
        return vertices, None
    if kind not in ('convex', 'bilinear', 'indefinite'):
        raise ValueError(f'Unknown block type {kind!r}.')
    a = _scalar(block, 'a')
    b = _scalar(block, 'b')
    if a == 0.0 or b == 0.0:
        raise ValueError('The block coordinate scaling is singular.')
    shear = int(kind == 'indefinite')
    embedding = np.array([[a, -shear * a], [0.0, b]])
    triangle = np.array([[0.0, 2.0], [-2.0, 0.0], [2.0, -2.0]])
    return triangle @ embedding.T, embedding


def _block_objective(data, block, index, vertices, embedding):
    kind = block['type']
    if kind == 'concave':
        theta = block['theta']
        if not _integer(theta, 0) or theta > 1:
            raise ValueError('theta must be zero or one.')
        weight = 1.0
        if theta == 0:
            level = data['concave_scale_index']
            if not _integer(level, 1):
                raise ValueError('The concave scale index must be a positive integer.')
            weight = 4.0 ** (index - int(level))
        if not np.isfinite(weight) or weight <= 0.0:
            raise ValueError('The concave weight must be finite and positive.')
        center = float(4 ** theta)
        distances = np.sum((vertices - center) ** 2, axis=1)
        optima = [v for v, d in zip(vertices, distances) if _close(d, max(distances))]
        return -weight * np.eye(2), np.full(2, weight * center), optima
    frame = np.linalg.inv(embedding)
    if kind == 'convex':
        return 2.0 * frame.T @ frame, np.zeros(2), [np.zeros(2)]
    # On the triangle the maximum of p*q is 1/2 on each of two edges.
    hessian = frame.T @ np.array([[0.0, -1.0], [-1.0, 0.0]]) @ frame
    optima = [embedding @ point for point in ([0.5, 1.0], [-1.0, -0.5])]
    return hessian, np.zeros(2), optima


def _triangle_matches(rows, bounds, vertices):
    # Each normalized half-plane must support a different edge and contain the opposite vertex.
    edges = set()
    for row, bound in zip(rows, bounds):
        length = np.hypot(row[0], row[1])
        if not np.isfinite(length) or length == 0.0:
            return False
        activity = vertices @ (row / length)
        limit = bound / length
        if not np.all(_le(activity, limit)):
            return False
        tight = tuple(i for i, value in enumerate(activity) if _close(value, limit))
        if len(tight) != 2:
            return False
        edges.add(tight)
    return len(edges) == 3


def _optional_array(data, key, shape):
    try:
        return _array(data[key], shape, key)
    except (KeyError, TypeError, ValueError, OverflowError):
        return None


def _indices(value, expected):
    return isinstance(value, (list, tuple, np.ndarray)) and np.shape(value) == (len(expected),) and all(_integer(v, 1) and v == e for v, e in zip(value, expected))


def check_objects(data):
    m = data.get('num_blocks')
    if not _integer(m, 1):
        return ['The block collection needs a positive integer num_blocks to establish coordinate and row ownership.']
    records = data.get('blocks')
    if not isinstance(records, (list, tuple)):
        records = []
    n = 2 * m
    inverse = None
    transform = _optional_array(data, 'variable_transformation', (n, n))
    if transform is not None:
        try:
            inverse = np.linalg.inv(transform)
        except np.linalg.LinAlgError:
            pass
    r = data.get('num_constraints')
    a = b = None
    if _integer(r, 3 * m):
        a = _optional_array(data, 'constraint_coefficients', (r, n))
        b = _optional_array(data, 'constraint_upper_bounds', (r,))
    q = _optional_array(data, 'quadratic_coefficients', (n, n))
    c = _optional_array(data, 'linear_coefficients', (n,))
    t = _optional_array(data, 'coordinate_shift', (n,))
    minima = _optional_array(data, 'minima', (n,))
    base = a[:3*m] @ inverse if a is not None and inverse is not None else None
    limits = b[:3*m] - a[:3*m] @ t if a is not None and b is not None and t is not None else None
    hessian = inverse.T @ q @ inverse if q is not None and inverse is not None else None
    linear = inverse.T @ (q @ t + c) if all(v is not None for v in (inverse, q, t, c)) else None
    issues = []
    for i in range(max(m, len(records))):
        name = f'Block {i + 1}'
        if i >= m:
            issues.append(f'{name} has no coordinate pair or base rows in the declared construction.')
            continue
        if i >= len(records) or not isinstance(records[i], dict):
            issues.append(f'{name} lacks its parameter record for the coordinate pair and three-row subproblem.')
            continue
        block = records[i]
        pair = [i, m + i]
        rows = slice(3*i, 3*i + 3)
        outside = [j for j in range(n) if j not in pair]
        index = block.get('index')
        owner_ok = (_integer(index, 1) and index == i + 1 and data.get('num_variables') == n and _indices(block.get('coordinates'), [i + 1, m + i + 1]))
        separable = (base is not None and hessian is not None and _close(base[rows][:, outside], 0.0) and _close(hessian[np.ix_(pair, outside)], 0.0) and _close(hessian[np.ix_(outside, pair)], 0.0))
        if not owner_ok or not separable:
            issues.append(f'{name} fails the independent-coordinate condition. Check its index, coordinate pair, transformation, base-row support and Hessian couplings.')
        try:
            if not _indices(block.get('base_rows'), list(range(3*i + 1, 3*i + 4))):
                raise ValueError('Its declared base rows do not match its three assigned inequalities.')
            vertices, embedding = _geometry(block)
            if base is None or limits is None:
                raise ValueError('The latent base inequalities cannot be recovered from the delivered data.')
            if not _triangle_matches(base[rows][:, pair], limits[rows], vertices):
                raise ValueError('The three base inequalities do not define the triangle of the recorded parameters.')
            expected_h, expected_c, optima = _block_objective(data, block, i + 1, vertices, embedding)
            if hessian is None or linear is None:
                raise ValueError('The latent block objective cannot be recovered from the delivered data.')
            if not _close(hessian[np.ix_(pair, pair)], expected_h) or not _close(linear[pair], expected_c):
                raise ValueError('The latent block objective disagrees with the recorded parameters.')
            if minima is None or not any(_close(minima[pair], point) for point in optima):
                raise ValueError('The selected latent pair must be a global minimizer of this block.')
        except (KeyError, ValueError, TypeError, OverflowError, np.linalg.LinAlgError) as exc:
            issues.append(f'{name} fails the three-row, known-minima condition ({exc}).')
    return issues


def random_solutions(data, seed, count):
    if count <= 0:
        return []
    rng = random.Random(seed)
    m = data['num_blocks']
    n = 2 * m
    transform = _array(data['variable_transformation'], (n, n), 'variable_transformation')
    shift = _array(data['coordinate_shift'], (n,), 'coordinate_shift')
    inverse = np.linalg.inv(transform)
    triangles = [_geometry(data['blocks'][i])[0] for i in range(m)]
    results = []
    seen = set()
    for attempt in range(4 * count + 4):
        z = np.empty(n)
        for i, triangle in enumerate(triangles):
            # Two ordered cuts give three nonnegative barycentric weights summing to one.
            first, second = sorted((rng.random(), rng.random()))
            weights = np.array([first, second - first, 1.0 - second])
            z[i], z[m + i] = weights @ triangle
        x = (shift + inverse @ z).tolist()
        candidate = {'x': x}
        key = tuple(x)
        if key not in seen and not check_solution(data, candidate):
            results.append(candidate)
            seen.add(key)
            if len(results) == count:
                break
    return results
