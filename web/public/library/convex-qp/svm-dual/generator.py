import random

import numpy as np
from pyscipopt import Model, quicksum
from pyscipopt.recipes.nonlinear import set_nonlinear_objective


parameter_schema = [
    {'name': 'num_examples', 'type': 'integer', 'default': 270, 'minimum': 2, 'maximum': 2160, 'role': 'size'},
    {'name': 'num_features', 'type': 'integer', 'default': 13, 'minimum': 1, 'maximum': 104, 'role': 'size'},
    {'name': 'use_rbf', 'type': 'boolean', 'default': True, 'minimum': False, 'maximum': True, 'role': 'data'},
    {'name': 'c_grid_index', 'type': 'integer', 'default': 4, 'minimum': 0, 'maximum': 10, 'role': 'difficulty'},
    {'name': 'gamma_grid_index', 'type': 'integer', 'default': 6, 'minimum': 0, 'maximum': 9, 'role': 'data'},
]

DATA_FIELDS = {
    'num_examples': 'Number of labeled examples in the training set, counted in rows.',
    'num_features': 'Number of real-valued features per example, counted in columns.',
    'raw_attributes': 'raw_attributes[i-1][k-1] is the Gaussian measurement of feature k for example i, in synthetic measurement units.',
    'attributes': 'attributes[i-1][k-1] is the dimensionless scaled value of feature k for example i, in [-1, 1].',
    'class_labels': 'class_labels[i-1] is the dimensionless class sign of example i, either +1 or -1.',
    'kernel': 'Fixed kernel for all example pairs, either linear (inner product) or rbf (Gaussian).',
    'rbf_gamma': 'Positive Gaussian kernel parameter in inverse squared scaled-feature-distance units, used only for rbf.',
    'penalty_c': 'Positive common upper bound on each dual coefficient, in dual-coefficient units.',
}

SOLUTION_FIELDS = {
    'alpha': 'alpha[i-1] is the real dual coefficient of training example i, in the same units as penalty_c.',
}


def _alpha_name(i):
    return f'alpha_{i + 1}'


def generate_data(seed: int, profile: dict) -> dict:
    count = int(profile['num_examples'])
    width = int(profile['num_features'])
    kernel = 'rbf' if profile['use_rbf'] else 'linear'
    penalty = 2.0 ** (-5 + 2 * int(profile['c_grid_index']))
    gamma = 2.0 ** (-15 + 2 * int(profile['gamma_grid_index']))
    witness = {_alpha_name(i): 0.0 for i in range(count)}

    rng = random.Random(seed)
    positive = count // 2
    labels = [1] * positive + [-1] * (count - positive)
    rng.shuffle(labels)
    raw = [[rng.gauss(0.65 * sign if k == 0 else 0.0, 1.0)
            for k in range(width)] for sign in labels]
    scaled = [[0.0] * width for _ in labels]
    for k in range(width):
        low = min(row[k] for row in raw)
        high = max(row[k] for row in raw)
        if high > low:
            for i, row in enumerate(raw):
                scaled[i][k] = 2.0 * (row[k] - low) / (high - low) - 1.0

    return {
        'num_examples': count,
        'num_features': width,
        'raw_attributes': raw,
        'attributes': scaled,
        'class_labels': labels,
        'kernel': kernel,
        'rbf_gamma': gamma,
        'penalty_c': penalty,
        'feasibility_witness': witness,
    }


def _quadratic_terms(data, alpha):
    features = np.asarray(data['attributes'], dtype=float)
    labels = data['class_labels']
    for i, row in enumerate(features):
        if data['kernel'] == 'rbf':
            differences = features[i:] - row
            distances_sq = np.einsum('ij,ij->i', differences, differences)
            similarities = np.exp(-data['rbf_gamma'] * distances_sq)
        else:
            similarities = np.einsum('ij,j->i', features[i:], row)
        yield 0.5 * float(similarities[0]) * alpha[i] * alpha[i]
        for j in range(i + 1, len(alpha)):
            coefficient = labels[i] * labels[j] * float(similarities[j - i])
            yield coefficient * alpha[i] * alpha[j]


def build_model(data: dict) -> Model:
    model = Model('csvc')
    alpha = [model.addVar(name=_alpha_name(i), vtype='C', lb=0.0, ub=data['penalty_c'])
             for i in range(data['num_examples'])]
    balance = quicksum(sign * a for sign, a in zip(data['class_labels'], alpha))
    model.addCons(balance == 0.0, name='balance')
    objective = quicksum(_quadratic_terms(data, alpha)) - quicksum(alpha)
    set_nonlinear_objective(model, objective, 'minimize')
    return model


def solution_from_model(data: dict, values: dict) -> dict:
    return {'alpha': [float(values[_alpha_name(i)]) for i in range(data['num_examples'])]}


def model_from_solution(data: dict, solution: dict) -> dict:
    return {_alpha_name(i): float(solution['alpha'][i]) for i in range(data['num_examples'])}
