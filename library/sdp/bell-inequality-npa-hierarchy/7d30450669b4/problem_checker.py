import random

import numpy as np


OBJECTIVE_SENSE = 'maximize'

# DIMACS-style relative errors, as the library measures an SDP solution: the linear requirements' violations,
# ||v||_2 / (1 + ||b||_1), and the moment matrix's max(0, -smallest eigenvalue) / (1 + ||b||_1), with b the
# right-hand sides the requirements state (Gamma at the identity pair equal to 1, and each measurement pair's
# probabilities summing to 1), must each be at most TOLERANCE.
TOLERANCE = 1e-5


def _square(value, size, name, issues):
    """The solution's matrix as a float array of the given order, or None with an issue."""
    try:
        array = np.array(value, dtype=float)
    except (TypeError, ValueError):
        issues.append(f'{name} must be a {size} x {size} matrix of numbers.')
        return None
    if array.shape != (size, size):
        issues.append(f'{name} must be a {size} x {size} matrix; found shape {array.shape}.')
        return None
    if not np.all(np.isfinite(array)):
        issues.append(f'{name} has entries that are not finite numbers.')
        return None
    return array


def _symmetric_psd(array, name, scale, issues):
    """Check symmetry and positive semidefiniteness; the symmetric part of the matrix."""
    magnitude = 1.0 + float(np.max(np.abs(array))) if array.size else 1.0
    asymmetry = float(np.max(np.abs(array - array.T))) if array.size else 0.0
    if asymmetry > TOLERANCE * magnitude:
        issues.append(f'{name} must be symmetric; its largest asymmetry |G_ST - G_TS| is {asymmetry:.3g}.')
    symmetric = (array + array.T) / 2.0
    smallest = float(np.linalg.eigvalsh(symmetric)[0]) if array.size else 0.0
    if max(0.0, -smallest) / scale > TOLERANCE:
        issues.append(f'{name} must be positive semidefinite; its smallest eigenvalue is {smallest:.6g} '
                      f'(relative error {max(0.0, -smallest) / scale:.3g} > {TOLERANCE:g}).')
    return symmetric


def _owner(data):
    """Projector label -> (party, measurement)."""
    return {label: (p, x) for p, party in enumerate(data['measurement_outcomes'])
            for x, measurement in enumerate(party) for label in measurement}


def _reduce(product, owner):
    """The product of projectors reduced by the algebra: Alice's and Bob's projectors commute, so each party keeps its
    own ordered word; adjacent projectors of one measurement merge (idempotent) or vanish (orthogonal outcomes).
    Returns the pair of party words, or None when the product is zero."""
    parts = [[], []]
    for label in product:
        party, setting = owner[label]
        part = parts[party]
        if part and owner[part[-1]][1] == setting:
            if part[-1] != label:
                return None
        else:
            part.append(label)
    return tuple(parts[0]), tuple(parts[1])


def _key(product, owner):
    """Gamma holds real parts of moments, and Re<W> = Re<W^dagger>: a reduced word and its adjoint (each party's word
    reversed) share one key."""
    reduced = _reduce(product, owner)
    if reduced is None:
        return None
    alice, bob = reduced
    return min((alice, bob), (alice[::-1], bob[::-1]))


def _events(data):
    """For each (x, y, a, b): the probability P(a,b|x,y) as weighted Gamma entries u^T Gamma v, an omitted outcome's
    projector being the identity less the measurement's retained projectors."""
    words = [list(word) for word in data['certificate_words']]
    singleton = {word[0]: i for i, word in enumerate(words) if len(word) == 1}
    identity = next(i for i, word in enumerate(words) if not word)
    vectors = []
    for party in data['measurement_outcomes']:
        settings = []
        for measurement in party:
            retained = [singleton[label] for label in measurement[:-1]]
            settings.append([[(i, 1.0)] for i in retained] + [[(identity, 1.0)] + [(i, -1.0) for i in retained]])
        vectors.append(settings)
    events = []
    for x, alice in enumerate(vectors[0]):
        for y, bob in enumerate(vectors[1]):
            for a, u in enumerate(alice):
                for b, v in enumerate(bob):
                    events.append((x, y, a, b, [(i, j, c * e) for i, c in u for j, e in v]))
    return events


def _probabilities(data, gamma):
    table = [[[[0.0] * len(row) for row in block] for block in setting] for setting in data['bell_coefficients']]
    for x, y, a, b, entries in _events(data):
        table[x][y][a][b] = float(sum(weight * gamma[i, j] for i, j, weight in entries))
    return table


def check_solution(data, solution):
    words = [list(word) for word in data['certificate_words']]
    size = len(words)
    if not isinstance(solution, dict) or 'moment_matrix' not in solution or 'joint_probabilities' not in solution:
        return ['The solution must be a dict with the keys moment_matrix and joint_probabilities.']
    issues = []
    matrix = _square(solution['moment_matrix'], size, 'moment_matrix', issues)
    if matrix is None:
        return issues
    events = _events(data)
    reported = solution['joint_probabilities']
    given = {}
    try:
        for x, y, a, b, _ in events:
            given[x, y, a, b] = float(reported[x][y][a][b])
    except (IndexError, KeyError, TypeError, ValueError):
        issues.append('joint_probabilities must give P(a,b|x,y) for every setting and outcome pair, indexed '
                      '[x][y][a][b].')
        return issues
    if not np.all(np.isfinite(list(given.values()))):
        issues.append('joint_probabilities has values that are not finite numbers.')
        return issues
    settings = sorted({(x, y) for x, y, _, _, _ in events})
    scale = 1.0 + 1.0 + len(settings)  # 1 + ||b||_1: Gamma_00 = 1 and each pair's probabilities summing to 1
    gamma = _symmetric_psd(matrix, 'moment_matrix', scale, issues)
    owner = _owner(data)
    identity = next(i for i, word in enumerate(words) if not word)

    groups = [('The identity-identity entry of Gamma must equal 1', [abs(gamma[identity, identity] - 1.0)])]
    zero, equal, first = [], [], {}
    for i, left in enumerate(words):
        for j in range(i, size):
            key = _key(left[::-1] + words[j], owner)
            if key is None:
                zero.append(abs(gamma[i, j]))
            elif key in first:
                equal.append(abs(gamma[i, j] - gamma[first[key]]))
            else:
                first[key] = (i, j)
    groups.append(('Entries of Gamma whose word product S^dagger T reduces to zero must equal 0', zero))
    groups.append(('Entries of Gamma whose word products reduce to the same moment must be equal', equal))
    derived = {}
    for x, y, a, b, entries in events:
        derived[x, y, a, b] = float(sum(weight * gamma[i, j] for i, j, weight in entries))
    groups.append(('Each joint probability P(a,b|x,y) must equal its moment-matrix entry (omitted outcomes '
                   'reconstructed as the identity less the retained projectors)',
                   [abs(given[key] - derived[key]) for key in given]))
    totals = []
    for x, y in settings:
        totals.append(abs(sum(value for (p, q, _, _), value in given.items() if (p, q) == (x, y)) - 1.0))
    groups.append(('The joint probabilities of each measurement pair must sum to 1', totals))
    alice_marginal, bob_marginal = {}, {}
    for (x, y, a, b), value in given.items():
        alice_marginal[x, y, a] = alice_marginal.get((x, y, a), 0.0) + value
        bob_marginal[x, y, b] = bob_marginal.get((x, y, b), 0.0) + value
    signalling = [abs(value - alice_marginal[x, w, a]) for (x, y, a), value in alice_marginal.items()
                  for (z, w) in settings if z == x and w != y]
    signalling += [abs(value - bob_marginal[z, y, b]) for (x, y, b), value in bob_marginal.items()
                   for (z, w) in settings if w == y and z != x]
    groups.append(("Each party's marginal must not depend on the other party's measurement", signalling))
    groups.append(('Every joint probability must be nonnegative (explicit at level 1, implied by the certificate at '
                   'levels 1+AB and 2)', [max(0.0, -value) for value in given.values()]))

    every = []
    flagged = False
    for label, violations in groups:
        violations = np.array(violations, dtype=float)
        every.append(violations)
        error = float(np.linalg.norm(violations)) / scale if len(violations) else 0.0
        if error > TOLERANCE:
            issues.append(f'{label}: relative error {error:.3g} > {TOLERANCE:g} (largest violation '
                          f'{float(violations.max()):.3g}).')
            flagged = True
    total = float(np.linalg.norm(np.concatenate(every))) / scale
    if total > TOLERANCE and not flagged:
        issues.append(f'The linear requirements together exceed the tolerance: relative error {total:.3g}.')
    return issues


def solution_objective(data, solution):
    """sum over x, y, a, b of c[x,y,a,b] P(a,b|x,y), with P read from the moment matrix."""
    matrix = np.array(solution['moment_matrix'], dtype=float)
    gamma = (matrix + matrix.T) / 2.0
    total = 0.0
    for x, y, a, b, entries in _events(data):
        total += float(data['bell_coefficients'][x][y][a][b]) * sum(weight * gamma[i, j] for i, j, weight in entries)
    return float(total)


def random_solutions(data, seed, count):
    """Mixtures of deterministic local strategies: each party answers one fixed outcome per measurement, a commuting
    one-dimensional projector model whose word values f(W) (products of 0/1 projector values) give the rank-one moment
    matrix f f^T; random convex combinations of one to four strategies, with the probabilities they determine."""
    rng = random.Random(seed)
    words = [list(word) for word in data['certificate_words']]
    outcomes = data['measurement_outcomes']
    solutions = []
    for _ in range(max(0, int(count))):
        weights = [rng.random() + 0.1 for _ in range(rng.randint(1, 4))]
        total = sum(weights)
        gamma = np.zeros((len(words), len(words)))
        for weight in weights:
            value = {}
            for party in outcomes:
                for measurement in party:
                    chosen = rng.choice(measurement)
                    for label in measurement:
                        value[label] = 1.0 if label == chosen else 0.0
            f = np.array([float(np.prod([value[label] for label in word])) for word in words])
            gamma += (weight / total) * np.outer(f, f)
        solutions.append({'moment_matrix': gamma.tolist(), 'joint_probabilities': _probabilities(data, gamma)})
    return solutions
