import math
import random
from collections import Counter
from collections.abc import Mapping

import numpy as np


OBJECTIVE_SENSE = 'maximize'
ABS_TOL = 1e-6
REL_TOL = 1e-6


def _sequence(value):
    return isinstance(value, (list, tuple)) or (isinstance(value, np.ndarray) and value.ndim >= 1)


def _integer(value):
    return isinstance(value, (int, np.integer)) and not isinstance(value, (bool, np.bool_))


def _side_length(data):
    n = data.get('side_length')
    if not _integer(n) or n < 1:
        raise ValueError('side_length must be a positive integer.')
    return int(n)


def _grid_bonds(n):
    for site in range(1, n * n + 1):
        row, col = divmod(site - 1, n)
        yield site, 1 + row * n + (col + 1) % n
        yield site, 1 + ((row + 1) % n) * n + col


def _pair(a, b):
    return (a, b) if a <= b else (b, a)


def _binary_label(value):
    if not isinstance(value, (int, float, np.integer, np.floating, np.bool_)):
        return None
    if not -1 <= value <= 2 or not math.isfinite(value):
        return None
    value = float(value)
    label = int(value >= 0.5)
    tolerance = ABS_TOL + REL_TOL * max(abs(value), label)
    return label if abs(value - label) <= tolerance else None


def _read_labels(data, solution):
    n = _side_length(data)
    labels = solution.get('spin_labels') if isinstance(solution, Mapping) else None
    if not _sequence(labels):
        return [], ['spin_labels must be a vector with one binary label per site.']
    errors = []
    if len(labels) != n * n:
        errors.append(f'Expected {n * n} spin labels, received {len(labels)}.')
    bits = []
    for site, value in enumerate(labels, start=1):
        bit = _binary_label(value)
        if bit is None:
            errors.append(f'spin_labels[{site - 1}] must be a finite binary label.')
        bits.append(bit)
    return bits, errors


def check_solution(data, solution):
    _, errors = _read_labels(data, solution)
    return errors


def check_objects(data):
    bonds = data.get('bonds')
    if not _sequence(bonds):
        return ['The bonds field must contain the nearest-neighbour pairs of the torus.']
    try:
        n = _side_length(data)
    except ValueError as error:
        return [f'bonds[{i}] cannot be checked for periodic adjacency without a valid side_length.' for i in range(len(bonds))] or [str(error)]

    expected = {_pair(a, b) for a, b in _grid_bonds(n) if a != b}
    sites = data.get('spin_sites')
    if not _sequence(sites):
        sites = ()
    errors = []
    if len(sites) != n * n:
        errors.append(f'spin_sites must contain {n * n} row-major site identifiers, received {len(sites)}.')
    present = {i for i, value in enumerate(sites, start=1) if i <= n * n and _integer(value) and value == i}
    pairs = []
    for bond in bonds:
        if _sequence(bond) and len(bond) == 2 and all(_integer(v) for v in bond):
            pairs.append(_pair(int(bond[0]), int(bond[1])))
        else:
            pairs.append(None)
    counts = Counter(pair for pair in pairs if pair is not None)
    for i, pair in enumerate(pairs):
        if pair is None:
            errors.append(f'bonds[{i}] must have two integer site identifiers to check periodic adjacency.')
            continue
        failures = []
        if any(site not in present for site in pair):
            failures.append('an endpoint is missing from its row-major position in spin_sites')
        if pair not in expected:
            failures.append('the endpoints are not distinct horizontal or vertical periodic neighbours')
        if counts[pair] > 1:
            failures.append(f'the undirected pair occurs {counts[pair]} times')
        if failures:
            errors.append(f'bonds[{i}] {pair} breaks the bond condition because ' + ' and '.join(failures) + '.')
    for pair in sorted(expected.difference(counts)):
        errors.append(f'Required periodic nearest-neighbour bond {pair} is missing.')
    return errors


def solution_objective(data, solution):
    bits, errors = _read_labels(data, solution)
    if errors:
        raise ValueError(' '.join(errors))
    n = _side_length(data)
    weights = data['bond_weights']
    if len(weights) != 2 * n * n:
        raise ValueError(f'Expected {2 * n * n} signed bond weights, received {len(weights)}.')
    return math.fsum(weight for (a, b), weight in zip(_grid_bonds(n), weights) if bits[a - 1] != bits[b - 1])


def random_solutions(data, seed, count):
    n = _side_length(data)
    site_count = n * n
    remaining = 1 << site_count
    rng = random.Random(seed)
    solutions = []
    moved = {}
    # Sample label vectors without replacement using a sparse Fisher-Yates shuffle.
    for _ in range(min(count, remaining)):
        position = rng.randrange(remaining)
        mask = moved.get(position, position)
        remaining -= 1
        last = moved.pop(remaining, remaining)
        if position != remaining:
            moved[position] = last
        labels = [(mask >> i) & 1 for i in range(site_count)]
        solutions.append({'spin_labels': labels})
    return solutions
