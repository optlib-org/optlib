import itertools
import math
import random

import numpy as np


OBJECTIVE_SENSE = 'minimize'

# DIMACS-style relative errors, as the library measures an SDP solution: the linear requirements' violations,
# ||v||_2 / (1 + ||b||_1), and each semidefinite matrix's max(0, -smallest eigenvalue) / (1 + ||b||_1), with b the
# right-hand sides the requirements state (here the constant moment 1 and the constants b_j of the 47 affine slacks),
# must each be at most TOLERANCE.
TOLERANCE = 1e-5


def _monomials(n, degree):
    """Monomials as sorted tuples of one-based coordinates, by degree and then lexicographically."""
    return [combination for d in range(degree + 1)
            for combination in itertools.combinations_with_replacement(range(1, n + 1), d)]


def _slacks(data):
    """The affine inequalities g_j(x) = b_j + sum_i a_ji x_i >= 0 as (label, b_j, [(i, a_ji)]); coordinate
    i = units*(t-1)+g, one-based."""
    units, periods = int(data['num_units']), int(data['num_periods'])
    slacks = []
    for t in range(periods):
        for g in range(units):
            i = units * t + g + 1
            slacks.append((f'output of unit {g + 1} in period {t + 1} at least its lower bound',
                           -float(data['output_lower_bounds'][t][g]), [(i, 1.0)]))
            slacks.append((f'output of unit {g + 1} in period {t + 1} at most its upper bound',
                           float(data['output_upper_bounds'][t][g]), [(i, -1.0)]))
            if t > 0:
                slacks.append((f'ramp of unit {g + 1} into period {t + 1} at least its minimum',
                               -float(data['ramp_lower_bounds'][g]), [(i, 1.0), (i - units, -1.0)]))
                slacks.append((f'ramp of unit {g + 1} into period {t + 1} at most its maximum',
                               float(data['ramp_upper_bounds'][g]), [(i, -1.0), (i - units, 1.0)]))
        slacks.append((f'total output in period {t + 1} at least its demand', -float(data['period_demands'][t]),
                       [(units * t + g + 1, 1.0) for g in range(units)]))
    slacks.append(('unit 1 output over all periods at least its minimum', -float(data['unit_one_total_minimum']),
                   [(units * t + 1, 1.0) for t in range(periods)]))
    return slacks


def _name(monomial):
    return 'y_' + '_'.join(str(i) for i in monomial)


def _moments(data, value, issues):
    """The moment vector indexed like _monomials(n, 4), constant first, or None with an issue."""
    n = int(data['num_units']) * int(data['num_periods'])
    monomials = _monomials(n, 4)
    y = np.empty(len(monomials))
    y[0] = 1.0
    if isinstance(value, dict):
        constant = value.get('y_0', value.get('y_', 1.0))
        try:
            constant = float(constant)
        except (TypeError, ValueError):
            constant = float('nan')
        y[0] = constant
        missing = []
        for position, monomial in enumerate(monomials[1:], start=1):
            item = value.get(_name(monomial))
            if item is None:
                missing.append(_name(monomial))
                continue
            try:
                y[position] = float(item)
            except (TypeError, ValueError):
                y[position] = float('nan')
        if missing:
            issues.append(f'moments lacks {len(missing)} of the {len(monomials) - 1} moments of degree 1 to 4, '
                          f'for example {missing[0]}.')
            return None
    elif isinstance(value, (list, tuple)) and len(value) == len(monomials) - 1:
        try:
            y[1:] = np.array(value, dtype=float)
        except (TypeError, ValueError):
            issues.append('moments must hold numbers.')
            return None
    else:
        issues.append(f'moments must map each name y_i1_..._id (degrees 1 to 4) to its value, or list the '
                      f'{len(monomials) - 1} moments in degree-then-lexicographic order.')
        return None
    if not np.all(np.isfinite(y)):
        issues.append('moments has values that are not finite numbers.')
        return None
    return y


def _psd_error(matrix, scale):
    smallest = float(np.linalg.eigvalsh(matrix)[0])
    return smallest, max(0.0, -smallest) / scale


def check_solution(data, solution):
    if not isinstance(solution, dict) or 'moments' not in solution:
        return ['The solution must be a dict with the key moments.']
    issues = []
    y = _moments(data, solution['moments'], issues)
    if y is None:
        return issues
    n = int(data['num_units']) * int(data['num_periods'])
    index = {monomial: position for position, monomial in enumerate(_monomials(n, 4))}
    slacks = _slacks(data)
    scale = 1.0 + 1.0 + sum(abs(b) for _, b, _ in slacks)  # 1 + ||b||_1
    error = abs(y[0] - 1.0) / scale
    if error > TOLERANCE:
        issues.append(f'The constant moment y_0 must equal 1; it is {y[0]:.6g}.')

    second = _monomials(n, 2)
    moment = np.array([[y[index[tuple(sorted(a + b))]] for b in second] for a in second])
    smallest, error = _psd_error(moment, scale)
    if error > TOLERANCE:
        issues.append(f'The moment matrix of order {len(second)} must be positive semidefinite; its smallest '
                      f'eigenvalue is {smallest:.6g} (relative error {error:.3g}).')
    first = _monomials(n, 1)
    for label, constant, linear in slacks:
        local = np.array([[constant * y[index[tuple(sorted(a + b))]]
                           + sum(c * y[index[tuple(sorted(a + b + (i,)))]] for i, c in linear)
                           for b in first] for a in first])
        smallest, error = _psd_error(local, scale)
        if error > TOLERANCE:
            issues.append(f'The localizing matrix of the slack "{label}" must be positive semidefinite; its smallest '
                          f'eigenvalue is {smallest:.6g} (relative error {error:.3g}).')
    return issues


def solution_objective(data, solution):
    """Sum over periods and units of linear_costs[g] y_{e_i} + quartic_costs[g] y_{4 e_i}."""
    issues = []
    y = _moments(data, solution['moments'], issues)
    units, periods = int(data['num_units']), int(data['num_periods'])
    n = units * periods
    index = {monomial: position for position, monomial in enumerate(_monomials(n, 4))}
    total = 0.0
    for t in range(periods):
        for g in range(units):
            i = units * t + g + 1
            total += float(data['linear_costs'][g]) * y[index[(i,)]]
            total += float(data['quartic_costs'][g]) * y[index[(i, i, i, i)]]
    return total


def _dispatch(data, rng, bias):
    """A dispatch drawn period by period inside the bounds and ramp windows, skewed towards high outputs; None when it
    misses a demand or the unit 1 total."""
    units, periods = int(data['num_units']), int(data['num_periods'])
    x = [[0.0] * units for _ in range(periods)]
    for g in range(units):
        for t in range(periods):
            low = float(data['output_lower_bounds'][t][g])
            high = float(data['output_upper_bounds'][t][g])
            if t > 0:
                low = max(low, x[t - 1][g] + float(data['ramp_lower_bounds'][g]))
                high = min(high, x[t - 1][g] + float(data['ramp_upper_bounds'][g]))
            if low > high:
                return None
            x[t][g] = high - (high - low) * rng.random() ** bias
    for t in range(periods):
        if sum(x[t]) < float(data['period_demands'][t]):
            return None
    if sum(x[t][0] for t in range(periods)) < float(data['unit_one_total_minimum']):
        return None
    return [value for row in x for value in row]


def random_solutions(data, seed, count):
    """Moment vectors of probability measures on feasible dispatches: y_alpha = sum_k w_k x_k^alpha over one to three
    feasible dispatches x_k with random weights; their moment and localizing matrices are positive semidefinite."""
    rng = random.Random(seed)
    n = int(data['num_units']) * int(data['num_periods'])
    monomials = _monomials(n, 4)
    points = []
    for _ in range(2000):
        if len(points) >= 3 * max(1, int(count)):
            break
        point = _dispatch(data, rng, 1.0 + 4.0 * rng.random())
        if point is not None:
            points.append(point)
    solutions = []
    for _ in range(max(0, int(count))):
        if not points:
            break
        chosen = rng.sample(points, min(len(points), rng.randint(1, 3)))
        weights = [rng.random() + 0.1 for _ in chosen]
        total = sum(weights)
        moments = {}
        for monomial in monomials[1:]:
            moments[_name(monomial)] = sum(w / total * math.prod(x[i - 1] for i in monomial)
                                           for w, x in zip(weights, chosen))
        solutions.append({'moments': moments})
    return solutions
