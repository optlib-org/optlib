import math
import random
import numpy as np


OBJECTIVE_SENSE = 'minimize'
ABS_TOL = 1e-6
REL_TOL = 1e-6


def _length(value):
    if isinstance(value, (list, tuple, np.ndarray)):
        try:
            return len(value)
        except TypeError:
            pass
    return -1


def _number(value):
    if not isinstance(value, (int, float, np.integer, np.floating)):
        return None
    try:
        result = float(value)
    except (ValueError, OverflowError):
        return None
    return result if math.isfinite(result) else None


def _vertex_count(data):
    value = data.get('num_vertices')
    if isinstance(value, (int, np.integer)) and value >= 2:
        return int(value)
    return None


def _part_size(data, n):
    value = data.get('part_size')
    if isinstance(value, (int, np.integer)) and 1 <= value < n:
        return int(value)
    return None


def _close(left, right):
    return abs(left - right) <= ABS_TOL + REL_TOL * max(abs(left), abs(right))


def check_solution(data, solution):
    n = _vertex_count(data)
    if n is None:
        return ['num_vertices must specify an integer vertex count of at least two.']
    m = _part_size(data, n)
    issues = []
    if m is None:
        issues.append('part_size must be an integer between 1 and num_vertices minus 1.')
    raw = solution.get('vertex_membership') if isinstance(solution, dict) else None
    if _length(raw) != n:
        issues.append(f'vertex_membership must contain exactly {n} entries in vertex order.')
        return issues
    values = [_number(value) for value in raw]
    for vertex, value in enumerate(values, 1):
        if value is None:
            issues.append(f'Membership of vertex {vertex} must be a finite real number.')
        elif value < 0.0 and not _close(value, 0.0):
            issues.append(f'Membership of vertex {vertex} is below zero.')
        elif value > 1.0 and not _close(value, 1.0):
            issues.append(f'Membership of vertex {vertex} exceeds one.')
    if m is not None and None not in values:
        try:
            total = math.fsum(values)
        except OverflowError:
            total = sum(value / n for value in values) * n
        if not math.isfinite(total) or not _close(total, m):
            issues.append(f'Memberships sum to {total}, but the prescribed part size is {m}.')
    return issues


def solution_objective(data, solution):
    n = data['num_vertices']
    x = solution['vertex_membership']
    weights = data['edge_weights']
    diagonal = data['diagonal_weights']
    if _length(x) != n or _length(diagonal) != n or _length(weights) != n:
        raise ValueError('The objective requires one membership, diagonal weight and matrix row per vertex.')
    x = [float(value) for value in x]
    terms = []
    for i, row in enumerate(weights):
        if _length(row) != n:
            raise ValueError(f'Edge-weight row {i + 1} must contain {n} entries.')
        complement = 1.0 - x[i]
        if complement != 0.0:
            terms.append(math.fsum((complement * x[j]) * float(row[j]) for j in range(n)))
            terms.append((complement * x[i]) * float(diagonal[i]))
    return math.fsum(terms)


def check_objects(data):
    n = _vertex_count(data)
    if n is None:
        return ['The weighted graph requires num_vertices to specify its vertex set.', 'The diagonal perturbation requires num_vertices to identify all vertex pairs.']
    issues = []
    matrix = data.get('edge_weights')
    diagonal = data.get('diagonal_weights')
    row_count = _length(matrix)
    diagonal_count = _length(diagonal)
    if row_count != n:
        issues.append(f'The weighted graph must have {n} edge-weight rows.')
    if diagonal_count != n:
        issues.append(f'The diagonal perturbation must contain {n} weights.')
    rows = []
    for i in range(n):
        row = matrix[i] if i < row_count else None
        width = _length(row)
        if i < row_count and width != n:
            issues.append(f'Weighted graph row {i + 1} must have {n} entries.')
        parsed = []
        for j in range(min(n, width)):
            weight = _number(row[j])
            parsed.append(weight)
            if weight is None:
                issues.append(f'Weighted graph entry ({i + 1}, {j + 1}) must be a finite real weight.')
            elif i == j and not _close(weight, 0.0):
                issues.append(f'Weighted graph diagonal entry ({i + 1}, {j + 1}) must be zero.')
            elif weight < 0.0 and not _close(weight, 0.0):
                issues.append(f'Weighted graph entry ({i + 1}, {j + 1}) is negative.')
        rows.append(parsed)
    d = []
    for i in range(n):
        value = _number(diagonal[i]) if i < diagonal_count else None
        d.append(value)
        if i < diagonal_count and value is None:
            issues.append(f'Diagonal perturbation weight at vertex {i + 1} must be a finite real number.')
    missing_pair_data = False
    for i in range(n):
        for j in range(i, n):
            forward = rows[i][j] if j < len(rows[i]) else None
            reverse = rows[j][i] if i < len(rows[j]) else None
            if forward is not None and reverse is not None and not _close(forward, reverse):
                issues.append(f'Weighted graph entries ({i + 1}, {j + 1}) and ({j + 1}, {i + 1}) violate symmetry.')
            if d[i] is None or d[j] is None or forward is None or reverse is None:
                missing_pair_data = True
            if d[i] is None or d[j] is None:
                continue
            # Halving both sides avoids overflow. The absolute tolerance halves as well.
            mean_diagonal = 0.5 * d[i] + 0.5 * d[j]
            for a, b, weight in ((i, j, forward), (j, i, reverse)):
                if weight is None:
                    continue
                tolerance = 0.5 * ABS_TOL + REL_TOL * max(abs(mean_diagonal), abs(weight))
                if weight - mean_diagonal > tolerance:
                    issues.append(f'Diagonal perturbation violates d_i + d_j >= 2 a_ij at vertices ({a + 1}, {b + 1}).')
                    break
    if missing_pair_data:
        issues.append('The diagonal perturbation pair condition requires a finite graph entry and both diagonal weights for every pair.')
    return issues


def random_solutions(data, seed, count):
    if count <= 0:
        return []
    n = _vertex_count(data)
    if n is None:
        raise ValueError('Invalid vertex count.')
    m = _part_size(data, n)
    if m is None:
        raise ValueError('Invalid prescribed part size.')
    rng = random.Random(seed)
    order = list(range(n))
    solutions = []
    seen = set()
    while len(solutions) < count:
        rng.shuffle(order)
        x = [0.0] * n
        for i in order[:m]:
            x[i] = 1.0
        binary = tuple(x)
        if len(solutions) % 3 != 0 or binary in seen:
            # Transfer equal mass between disjoint pairs on opposite sides of the cut.
            for k in range(min(m, n - m)):
                amount = rng.random()
                x[order[k]] = 1.0 - amount
                x[order[m + k]] = amount
            if len(solutions) % 3 == 2:
                # Mixing with the uniform feasible point also varies unpaired vertices.
                mixing = rng.random()
                x = [(1.0 - mixing) * value + mixing * (m / n) for value in x]
        key = tuple(x)
        if key not in seen:
            seen.add(key)
            solutions.append({'vertex_membership': x})
    return solutions
