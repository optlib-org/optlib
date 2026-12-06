import math
import random


parameter_schema = [
    {'name': 'expression', 'type': 'string', 'default': 'random', 'role': 'data', 'enum': ['random', 'i3322', 'cglmp_2', 'cglmp_3', 'cglmp_4', 'cglmp_5', 'cglmp_6', 'cglmp_7', 'cglmp_8'], 'description': 'Bell expression defining the event scores.'},
    {'name': 'local_strategy_budget', 'type': 'integer', 'default': 125, 'minimum': 4, 'maximum': 3125, 'role': 'size', 'description': 'Maximum number of deterministic responses per party in a random scenario.'},
    {'name': 'hierarchy_level', 'type': 'string', 'default': '1+AB', 'role': 'difficulty', 'enum': ['1', '1+AB', '2'], 'description': 'NPA certificate level.'}
]

DATA_FIELDS = {
    'measurement_outcomes': 'Dimensionless projector labels indexed by party (Alice 0, Bob 1), measurement, and local outcome. The final label in each measurement denotes its omitted outcome.',
    'bell_coefficients': 'Dimensionless Bell score per event indexed by Alice setting x, Bob setting y, Alice local outcome a, and Bob local outcome b.',
    'hierarchy_level': 'Dimensionless certificate selector taking the string value 1, 1+AB, or 2.',
    'certificate_words': 'Dimensionless projector labels indexed by moment-matrix word index and then position in operator order. The empty word is the identity.'
}

SOLUTION_FIELDS = {
    'moment_matrix': 'Dimensionless real symmetric PSD matrix Gamma indexed by certificate words S and T, representing the real part of the moment of the adjoint of S times T.',
    'joint_probabilities': 'Dimensionless conditional probabilities indexed by Alice setting x, Bob setting y, Alice local outcome a, and Bob local outcome b.'
}


def _words(outcomes, level):
    retained = [[a for measurement in party for a in measurement[:-1]] for party in outcomes]
    words = [[]] + [[a] for party in retained for a in party]
    if level in ('1+AB', '2'):
        words.extend([a, b] for a in retained[0] for b in retained[1])
    if level == '2':
        for party in outcomes:
            for x, first in enumerate(party):
                for a in first[:-1]:
                    for y, second in enumerate(party):
                        if x != y:
                            words.extend([a, b] for b in second[:-1])
    return words


def _feasibility_witness(outcomes, words):
    '''Evaluate every word on a one-dimensional state with deterministic measurements.''' 
    selected = [[measurement[-1] for measurement in party] for party in outcomes]
    # Labels are consecutive in party, measurement, and local outcome order.
    projectors = [int(label == selected[p][x])
                  for p, party in enumerate(outcomes)
                  for x, measurement in enumerate(party)
                  for label in measurement]
    # The empty product is one. The outer product of this factor is Gamma.
    factor = [math.prod(projectors[label] for label in word) for word in words]
    return {'selected_outcome_labels': selected, 'projector_value_by_label': projectors,
            'gram_factor_by_word': factor}


def _cglmp(d, x, y, a, b):
    # Positive events have residue k and their negative partners have residue d-1-k.
    if x == y:
        difference = a - b
    elif x == 1:
        difference = b - a - 1
    else:
        difference = b - a
    residue = difference % d
    return (d - 1 - 2 * residue) / (d - 1)


def _i3322(x, y, a, b):
    joint = [[1, 1, 1], [1, 1, -1], [1, -1, 0]]
    value = joint[x][y] if a == 0 and b == 0 else 0
    if y == 0 and a == 0:
        value -= [2, 1, 0][x]
    if x == 0 and y == 0 and b == 0:
        value -= 1
    return value


def generate_data(seed: int, profile: dict) -> dict:
    expression = profile['expression']
    budget = int(profile['local_strategy_budget'])
    level = profile['hierarchy_level']
    if expression not in parameter_schema[0]['enum'] or level not in parameter_schema[2]['enum']:
        raise ValueError('Unknown Bell expression or certificate level')
    rng = random.Random(seed)
    if expression == 'random':
        shapes = [[s, d] for s in range(2, 6) for d in range(2, 6) if d ** s <= budget]
        best = max(d ** s for s, d in shapes)
        s, d = rng.choice([shape for shape in shapes if shape[1] ** shape[0] == best])
    elif expression == 'i3322':
        s, d = 3, 2
    else:
        s, d = 2, int(expression.split('_')[1])

    outcomes = [[[d * (party * s + x) + a for a in range(d)] for x in range(s)] for party in range(2)]
    words = _words(outcomes, level)
    witness = _feasibility_witness(outcomes, words)

    def payoff(x, y, a, b):
        if expression == 'random':
            return rng.randint(-3, 3)
        if expression == 'i3322':
            return _i3322(x, y, a, b)
        return _cglmp(d, x, y, a, b)

    scores = [[[[payoff(x, y, a, b) for b in range(d)] for a in range(d)] for y in range(s)] for x in range(s)]
    return {'measurement_outcomes': outcomes, 'bell_coefficients': scores,
            'hierarchy_level': level, 'certificate_words': words, 'feasibility_witness': witness}


def _moment_key(product, owner):
    parts = [[], []]
    for label in product:
        party, setting = owner[label]
        part = parts[party]
        if part and owner[part[-1]][1] == setting:
            if part[-1] != label:
                return None
        else:
            part.append(label)
    alice, bob = map(tuple, parts)
    return min((alice, bob), (alice[::-1], bob[::-1]))


def _row(name, terms, lower, upper):
    return {'name': name, 'terms': terms, 'lower': lower, 'upper': upper}


def _certificate_rows(data):
    words = data['certificate_words']
    owner = {label: (p, x) for p, party in enumerate(data['measurement_outcomes'])
             for x, measurement in enumerate(party) for label in measurement}
    rows = [_row('norm', [[['Gamma', 0, 0], 1.0]], 1.0, 1.0)]
    first = {}
    for i, word in enumerate(words):
        adjoint = word[::-1]
        for j in range(i, len(words)):
            key = _moment_key(adjoint + words[j], owner)
            ref = ['Gamma', i, j]
            if key is None:
                rows.append(_row(f'zero_{i}_{j}', [[ref, 1.0]], 0.0, 0.0))
            elif key in first:
                rows.append(_row(f'equal_{i}_{j}', [[ref, 1.0], [first[key], -1.0]], 0.0, 0.0))
            else:
                first[key] = ref
    return rows


def _events(data):
    singleton = {w[0]: i for i, w in enumerate(data['certificate_words']) if len(w) == 1}
    vectors = []
    for party in data['measurement_outcomes']:
        settings = []
        for measurement in party:
            indices = [singleton[label] for label in measurement[:-1]]
            retained = [[(i, 1.0)] for i in indices]
            omitted = [(0, 1.0)] + [(i, -1.0) for i in indices]
            settings.append(retained + [omitted])
        vectors.append(settings)
    for x, alice in enumerate(vectors[0]):
        for y, bob in enumerate(vectors[1]):
            for a, u in enumerate(alice):
                for b, v in enumerate(bob):
                    entries = [(min(i, j), max(i, j), c * e) for i, c in u for j, e in v]
                    yield x, y, a, b, entries


def build_model(data: dict) -> dict:
    rows = _certificate_rows(data)
    objective = {}
    for x, y, a, b, entries in _events(data):
        score = data['bell_coefficients'][x][y][a][b]
        for i, j, weight in entries:
            objective[i, j] = objective.get((i, j), 0.0) + score * weight
        if data['hierarchy_level'] == '1':
            terms = [[['Gamma', i, j], weight] for i, j, weight in entries]
            rows.append(_row(f'prob_{x}_{y}_{a}_{b}', terms, 0.0, None))
    terms = [[['Gamma', i, j], value] for (i, j), value in sorted(objective.items()) if value != 0.0]
    return {'sense': 'maximize', 'matrices': [{'name': 'Gamma', 'size': len(data['certificate_words'])}],
            'scalars': [], 'objective': {'constant': 0.0, 'terms': terms}, 'constraints': rows}


def decode_solution(data: dict, gamma: list) -> dict:
    '''Recover the full behavior from Gamma in certificate-word order.'''
    probabilities = [[[[0.0] * len(row) for row in block] for block in setting]
                     for setting in data['bell_coefficients']]
    for x, y, a, b, entries in _events(data):
        probabilities[x][y][a][b] = sum(weight * gamma[i][j] for i, j, weight in entries)
    return {'moment_matrix': gamma, 'joint_probabilities': probabilities}
