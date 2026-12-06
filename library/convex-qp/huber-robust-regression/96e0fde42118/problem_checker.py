import math
import random
import numpy as np

OBJECTIVE_SENSE = 'minimize'
ABS_TOL = 1e-6
REL_TOL = 1e-6


def _read_vector(solution, name, size):
    values = solution.get(name)
    if not isinstance(values, (list, tuple, np.ndarray)):
        raise ValueError(f'{name} must be a vector of length {size}.')
    if isinstance(values, np.ndarray) and values.ndim != 1:
        raise ValueError(f'{name} must be one-dimensional.')
    if len(values) != size:
        raise ValueError(f'{name} has length {len(values)} but requires {size}.')
    result = []
    for i, value in enumerate(values, start=1):
        if isinstance(value, (bool, np.bool_)) or not isinstance(value, (int, float, np.integer, np.floating)):
            raise ValueError(f'{name}[{i}] must be a real number.')
        try:
            number = float(value)
        except OverflowError:
            raise ValueError(f'{name}[{i}] exceeds the floating-point range.')
        if not math.isfinite(number):
            raise ValueError(f'{name}[{i}] must be finite.')
        result.append(number)
    return result


def _residual(data, coefficients, i):
    products = (weight * coefficients[j - 1] for j, weight in data['a'][i])
    return math.fsum(products) - data['b'][i]


def _tolerance(left, right):
    return ABS_TOL + REL_TOL * max(abs(left), abs(right))


def check_solution(data, solution):
    if not isinstance(solution, dict):
        return ['The solution must be a dictionary of decision vectors.']
    m = data['m']
    sizes = {'coefficients': data['num_features'], 'quadratic_residual': m,
             'positive_excess': m, 'negative_excess': m}
    errors = []
    vectors = {}
    for name, size in sizes.items():
        try:
            vectors[name] = _read_vector(solution, name, size)
        except ValueError as error:
            errors.append(str(error))
    for name in ('positive_excess', 'negative_excess'):
        if name in vectors:
            for i, value in enumerate(vectors[name], start=1):
                if value < -_tolerance(value, 0.0):
                    errors.append(f'{name}[{i}] violates its zero lower bound.')
    if len(vectors) == len(sizes):
        x = vectors['coefficients']
        u = vectors['quadratic_residual']
        r = vectors['positive_excess']
        s = vectors['negative_excess']
        for i in range(m):
            try:
                observed = _residual(data, x, i)
                represented = math.fsum((u[i], r[i], -s[i]))
                balanced = (math.isfinite(observed) and math.isfinite(represented)
                            and abs(observed - represented) <= _tolerance(observed, represented))
            except (OverflowError, ValueError):
                balanced = False
            if not balanced:
                errors.append(f'Observation {i + 1} violates the residual balance Ax - b = u + r - s.')
    return errors


def solution_objective(data, solution):
    m = data['m']
    u = _read_vector(solution, 'quadratic_residual', m)
    r = _read_vector(solution, 'positive_excess', m)
    s = _read_vector(solution, 'negative_excess', m)
    factor = 2.0 * data['threshold_m']
    return math.fsum(u[i] * u[i] + factor * (r[i] + s[i]) for i in range(m))


def random_solutions(data, seed, count):
    rng = random.Random(seed)
    n = data['num_features']
    threshold = data['threshold_m']
    solutions = []
    for k in range(count):
        x = [rng.gauss(0.0, 1.0 / math.sqrt(n)) for _ in range(n)]
        u, r, s = [], [], []
        for i in range(data['m']):
            residual = _residual(data, x, i)
            common = 0.0
            if k % 3 == 0:
                quadratic = max(-threshold, min(threshold, residual))
            elif k % 3 == 1:
                quadratic = residual
            else:
                quadratic = residual + rng.uniform(-threshold, threshold)
                common = rng.random() * threshold
            excess = residual - quadratic
            u.append(quadratic)
            r.append(common + max(excess, 0.0))
            s.append(common + max(-excess, 0.0))
        solutions.append({'coefficients': x, 'quadratic_residual': u,
                          'positive_excess': r, 'negative_excess': s})
    return solutions
