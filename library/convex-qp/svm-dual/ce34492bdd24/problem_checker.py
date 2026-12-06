import math
import random

import numpy as np


OBJECTIVE_SENSE = 'minimize'
ABS_TOL = 1e-6
REL_TOL = 1e-6


def _sequence(value):
    return isinstance(value, (list, tuple)) or (isinstance(value, np.ndarray) and value.ndim > 0)


def _real(value):
    if isinstance(value, (bool, np.bool_)) or not isinstance(value, (int, float, np.integer, np.floating)):
        return False
    try:
        return math.isfinite(value)
    except OverflowError:
        return False


def _count(value):
    return isinstance(value, (int, np.integer)) and not isinstance(value, bool) and value >= 0


def _close(left, right):
    return abs(left - right) <= ABS_TOL + REL_TOL * max(abs(left), abs(right))


def check_objects(data):
    errors = []
    rows = data.get('attributes')
    labels = data.get('class_labels')
    count = data.get('num_examples')
    width = data.get('num_features')
    if not _sequence(rows):
        errors.append('The attributes field must supply the training vectors in row order.')
        rows = []
    if not _sequence(labels):
        errors.append('The class_labels field must supply the sign labels in row order.')
        labels = []
    if not _count(count):
        errors.append('The training vector and class label counts cannot be verified without a valid num_examples.')
        count = max(len(rows), len(labels))
    if not _count(width) and len(rows) == 0:
        errors.append('The training vector width cannot be verified without a valid num_features.')

    signs = set()
    for i in range(max(count, len(rows), len(labels))):
        number = i + 1
        if i >= len(rows):
            errors.append(f'Training vector {number} is missing.')
        else:
            if i >= count:
                errors.append(f'Training vector {number} exceeds num_examples.')
            row = rows[i]
            if not (_count(width) and _sequence(row) and len(row) == width and all(_real(x) for x in row)):
                errors.append(f'Training vector {number} must have num_features finite real coordinates.')
        if i >= len(labels):
            errors.append(f'Class label {number} is missing.')
            continue
        if i >= count or i >= len(rows):
            errors.append(f'Class label {number} has no corresponding declared training vector.')
        sign = labels[i]
        if not _real(sign) or sign not in (-1, 1):
            errors.append(f'Class label {number} must equal +1 or -1.')
        elif i < count and i < len(rows):
            signs.add(int(sign))
    if signs != {-1, 1}:
        errors.append('The class labels of the training vectors must represent both +1 and -1.')
    return errors


def check_solution(data, solution):
    count = data['num_examples']
    alpha = solution.get('alpha') if isinstance(solution, dict) else None
    if not _sequence(alpha) or len(alpha) != count:
        return [f'alpha must contain exactly {count} coefficients in training row order.']
    errors = []
    penalty = float(data['penalty_c'])
    signed = []
    labels = data['class_labels']
    for i, coefficient in enumerate(alpha):
        if not _real(coefficient):
            errors.append(f'alpha[{i + 1}] must be a finite real coefficient.')
            continue
        value = float(coefficient)
        if value < 0.0 and not _close(value, 0.0):
            errors.append(f'alpha[{i + 1}] is below zero.')
        if value > penalty and not _close(value, penalty):
            errors.append(f'alpha[{i + 1}] exceeds penalty_c.')
        signed.append(float(labels[i]) * value)
    if len(signed) == count:
        residual = math.fsum(signed)
        if not _close(residual, 0.0):
            errors.append(f'The signed sum of the coefficients must equal zero, but is {residual:.12g}.')
    return errors


def solution_objective(data, solution):
    alpha = np.asarray(solution['alpha'], dtype=float)
    labels = np.asarray(data['class_labels'], dtype=float)
    features = np.asarray(data['attributes'], dtype=float)
    count = data['num_examples']
    if alpha.shape != (count,) or labels.shape != (count,) or features.shape != (count, data['num_features']):
        raise ValueError('The coefficients, labels and feature matrix must match the declared dimensions.')
    signed = labels * alpha
    kernel = data['kernel']
    if kernel == 'linear':
        weights = signed @ features
        half_quadratic = 0.5 * float(weights @ weights)
    elif kernel == 'rbf':
        gamma = float(data['rbf_gamma'])
        active = np.flatnonzero(signed)
        points = features[active]
        coefficients = signed[active]
        terms = [0.5 * float(coefficients @ coefficients)]
        for i in range(1, len(active)):
            differences = points[:i] - points[i]
            squared_distances = np.einsum('ij,ij->i', differences, differences)
            similarities = np.exp(-gamma * squared_distances)
            terms.append(float(coefficients[i] * (similarities @ coefficients[:i])))
        half_quadratic = math.fsum(terms)
    else:
        raise ValueError('The kernel must be linear or rbf.')
    return float(half_quadratic - math.fsum(alpha))


def random_solutions(data, seed, count):
    rng = random.Random(seed)
    labels = data['class_labels']
    positive = [i for i, sign in enumerate(labels) if sign == 1]
    negative = [i for i, sign in enumerate(labels) if sign == -1]
    pair_limit = min(len(positive), len(negative))
    penalty = float(data['penalty_c'])
    solutions = []
    seen = set()
    for _ in range(max(0, 4 * count)):
        if len(solutions) >= count:
            break
        alpha = [0.0] * data['num_examples']
        pairs = rng.randint(1, pair_limit)
        for i, j in zip(rng.sample(positive, pairs), rng.sample(negative, pairs)):
            value = penalty if rng.randrange(5) == 0 else penalty * rng.random()
            alpha[i] = alpha[j] = value
        key = tuple(alpha)
        if key not in seen:
            solutions.append({'alpha': alpha})
            seen.add(key)
    return solutions
