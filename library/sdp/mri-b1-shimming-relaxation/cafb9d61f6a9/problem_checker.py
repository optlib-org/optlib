import math
import random

import numpy as np


OBJECTIVE_SENSE = 'minimize'

# DIMACS-style relative errors, as the library measures an SDP solution: the violations of the linear requirements
# (the real-embedding structure of X, the two field bounds of every pixel and the SAR limit), ||v||_2 / (1 + ||b||_1),
# and the transmit matrix's max(0, -smallest eigenvalue) / (1 + ||b||_1) must each be at most TOLERANCE. b holds the
# right-hand sides the requirements state: b^2 twice per pixel and the SAR limit rho.
TOLERANCE = 1e-5


def _complex(value, shape, name):
    """A complex array from [real, imaginary] pairs of the given shape (data fields)."""
    array = np.array(value, dtype=float)
    if array.shape != tuple(shape) + (2,):
        raise ValueError(f'{name} must have shape {tuple(shape)} of [real, imaginary] pairs')
    return array[..., 0] + 1j * array[..., 1]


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


def _number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def _decode(embedding, n):
    """X = R + jS from the real embedding [[R, -S], [S, R]] (block averages)."""
    real = (embedding[:n, :n] + embedding[n:, n:]) / 2.0
    imag = (embedding[n:, :n] - embedding[:n, n:]) / 2.0
    return real + 1j * imag


def _fields(data, matrix):
    """The relaxed squared field a_i^T X conj(a_i) of every pixel."""
    n, m = int(data['num_coils']), int(data['num_pixels'])
    responses = _complex(data['field_responses'], (m, n), 'field_responses')
    return np.real(np.einsum('ik,kl,il->i', responses, matrix, responses.conj()))


def check_solution(data, solution):
    n, m = int(data['num_coils']), int(data['num_pixels'])
    if not isinstance(solution, dict) or 'transmit_matrix' not in solution or 'max_squared_field_error' not in solution:
        return ['The solution must be a dict with the keys transmit_matrix and max_squared_field_error.']
    issues = []
    embedding = _square(solution['transmit_matrix'], 2 * n, 'transmit_matrix', issues)
    t = solution['max_squared_field_error']
    if not _number(t):
        issues.append('max_squared_field_error must be a finite number.')
    if issues:
        return issues
    t = float(t)
    target = float(data['target_magnitude']) ** 2
    limit = float(data['sar_limit'])
    scale = 1.0 + 2.0 * m * abs(target) + abs(limit)

    magnitude = 1.0 + float(np.max(np.abs(embedding)))
    asymmetry = float(np.max(np.abs(embedding - embedding.T)))
    if asymmetry > TOLERANCE * magnitude:
        issues.append(f'transmit_matrix must be symmetric; its largest asymmetry is {asymmetry:.3g}.')
    embedding = (embedding + embedding.T) / 2.0
    structure = np.concatenate([
        np.abs(embedding[:n, :n] - embedding[n:, n:])[np.triu_indices(n)],
        np.abs(embedding[:n, n:] + embedding[n:, :n]).ravel()])
    error = float(np.linalg.norm(structure)) / scale
    if error > TOLERANCE:
        issues.append(f'transmit_matrix must be the real embedding [[R, -S], [S, R]] of a Hermitian X = R + jS; '
                      f'relative error {error:.3g}.')
    smallest = float(np.linalg.eigvalsh(embedding)[0])
    if max(0.0, -smallest) / scale > TOLERANCE:
        issues.append(f'X must be positive semidefinite; the smallest eigenvalue of its real embedding is '
                      f'{smallest:.6g} (relative error {max(0.0, -smallest) / scale:.3g} > {TOLERANCE:g}).')

    matrix = _decode(embedding, n)
    fields = _fields(data, matrix)
    below = np.maximum(0.0, (target - t) - fields)
    above = np.maximum(0.0, fields - (target + t))
    pixel = np.maximum(below, above)
    error_pixels = float(np.linalg.norm(np.concatenate([below, above]))) / scale
    if error_pixels > TOLERANCE:
        worst = int(np.argmax(pixel))
        issues.append(f'Every pixel\'s relaxed squared field must lie within b^2 - t and b^2 + t; relative error '
                      f'{error_pixels:.3g}, worst pixel {worst} with field {fields[worst]:.6g}, b^2 = {target:.6g}, '
                      f't = {t:.6g}.')
    sar_matrix = _complex(data['g'], (n, n), 'g')
    sar = float(np.real(np.trace(sar_matrix @ matrix)))
    error_sar = max(0.0, sar - limit) / scale
    if error_sar > TOLERANCE:
        issues.append(f'The relaxed average SAR Tr(GX) = {sar:.6g} exceeds the limit {limit:.6g} (relative error '
                      f'{error_sar:.3g}).')
    total = math.sqrt(float(np.sum(structure ** 2) + np.sum(below ** 2) + np.sum(above ** 2))
                      + max(0.0, sar - limit) ** 2) / scale
    if total > TOLERANCE and error <= TOLERANCE and error_pixels <= TOLERANCE and error_sar <= TOLERANCE:
        issues.append(f'The linear requirements together exceed the tolerance: relative error {total:.3g}.')
    return issues


def solution_objective(data, solution):
    """The bound t on every pixel's absolute squared-field error."""
    return float(solution['max_squared_field_error'])


def random_solutions(data, seed, count):
    """X = x x^H for a random complex weight vector x (or a multiple of the identity, or a mix of both) scaled to a
    random fraction of the SAR limit, with t the largest absolute pixel deviation it gives (the bound t is free)."""
    n = int(data['num_coils'])
    rng = random.Random(seed)
    sar_matrix = _complex(data['g'], (n, n), 'g')
    target = float(data['target_magnitude']) ** 2
    limit = float(data['sar_limit'])
    solutions = []
    for _ in range(max(0, int(count))):
        weights = np.array([complex(rng.gauss(0.0, 1.0), rng.gauss(0.0, 1.0)) for _ in range(n)])
        mix = rng.choice((0.0, rng.random(), 1.0))
        matrix = (1.0 - mix) * np.outer(weights, weights.conj()) + mix * np.eye(n)
        sar = float(np.real(np.trace(sar_matrix @ matrix)))
        if limit > 0.0 and sar > 0.0:
            matrix = matrix * (limit * rng.uniform(0.05, 1.0) / sar)
        else:
            matrix = np.zeros((n, n), dtype=complex)
        matrix = (matrix + matrix.conj().T) / 2.0
        fields = _fields(data, matrix)
        t = float(np.max(np.abs(fields - target))) * (1.0 + rng.uniform(0.0, 0.1))
        embedding = np.block([[matrix.real, -matrix.imag], [matrix.imag, matrix.real]])
        candidate = {'transmit_matrix': embedding.tolist(), 'max_squared_field_error': t}
        if not check_solution(data, candidate):
            solutions.append(candidate)
    return solutions
