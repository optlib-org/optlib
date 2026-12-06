import random

import numpy as np


OBJECTIVE_SENSE = 'maximize'

# DIMACS-style relative errors, as the library measures an SDP solution: the completeness violations (real and
# imaginary parts of sum_i Pi_i - I on and above the diagonal), ||v||_2 / (1 + ||b||_1), and each measurement
# operator's max(0, -smallest eigenvalue) / (1 + ||b||_1) must each be at most TOLERANCE; b is the identity's
# right-hand side, ||b||_1 = n.
TOLERANCE = 1e-5


def _complex_stack(value, count, size, name, issues):
    """A stack of count complex size x size matrices given as [real, imaginary] pairs, or None with an issue."""
    try:
        array = np.array(value, dtype=float)
    except (TypeError, ValueError):
        issues.append(f'{name} must hold {count} matrices of {size} x {size} [real, imaginary] pairs.')
        return None
    if array.shape != (count, size, size, 2):
        issues.append(f'{name} must have shape ({count}, {size}, {size}, 2) of [real, imaginary] pairs; found '
                      f'{array.shape}.')
        return None
    if not np.all(np.isfinite(array)):
        issues.append(f'{name} has entries that are not finite numbers.')
        return None
    return array[..., 0] + 1j * array[..., 1]


def check_solution(data, solution):
    n, m = int(data['n']), int(data['m'])
    if not isinstance(solution, dict) or 'measurement_operators' not in solution:
        return ['The solution must be a dict with the key measurement_operators.']
    issues = []
    operators = _complex_stack(solution['measurement_operators'], m, n, 'measurement_operators', issues)
    if operators is None:
        return issues
    scale = 1.0 + n
    hermitian = []
    for i in range(m):
        matrix = operators[i]
        magnitude = 1.0 + float(np.max(np.abs(matrix)))
        asymmetry = float(np.max(np.abs(matrix - matrix.conj().T)))
        if asymmetry > TOLERANCE * magnitude:
            issues.append(f'Measurement operator {i} must be Hermitian; its largest |Pi[a,b] - conj(Pi[b,a])| is '
                          f'{asymmetry:.3g}.')
        matrix = (matrix + matrix.conj().T) / 2.0
        hermitian.append(matrix)
        smallest = float(np.linalg.eigvalsh(matrix)[0])
        if max(0.0, -smallest) / scale > TOLERANCE:
            issues.append(f'Measurement operator {i} must be positive semidefinite; its smallest eigenvalue is '
                          f'{smallest:.6g} (relative error {max(0.0, -smallest) / scale:.3g} > {TOLERANCE:g}).')
    residual = sum(hermitian) - np.eye(n)
    upper = np.triu_indices(n)
    violations = np.concatenate([np.abs(residual[upper].real), np.abs(residual[upper].imag)])
    error = float(np.linalg.norm(violations)) / scale
    if error > TOLERANCE:
        issues.append(f'The measurement operators must sum to the identity; relative error {error:.3g}, largest '
                      f'entry deviation {float(np.max(np.abs(residual))):.3g}.')
    return issues


def solution_objective(data, solution):
    """P_correct = sum_i p_i Tr(rho_i Pi_i)."""
    raw = np.array(solution['measurement_operators'], dtype=float)
    operators = raw[..., 0] + 1j * raw[..., 1]
    densities = np.array(data['density_operators'], dtype=float)
    densities = densities[..., 0] + 1j * densities[..., 1]
    total = 0.0
    for prior, rho, operator in zip(data['prior_probabilities'], densities, operators):
        total += float(prior) * float(np.trace(rho @ operator).real)
    return total


def _pairs(matrix):
    return np.stack([matrix.real, matrix.imag], axis=-1).tolist()


def random_solutions(data, seed, count):
    """Projective measurements onto a random orthonormal basis, its vectors split among the outcomes, mixed with a
    trivial measurement p_i I (random probabilities p_i): Hermitian, positive semidefinite and summing to I."""
    n, m = int(data['n']), int(data['m'])
    rng = random.Random(seed)
    solutions = []
    for _ in range(max(0, int(count))):
        gauss = np.array([[complex(rng.gauss(0.0, 1.0), rng.gauss(0.0, 1.0)) for _ in range(n)] for _ in range(n)])
        basis, _ = np.linalg.qr(gauss)
        owner = [rng.randrange(m) for _ in range(n)]
        projective = [np.zeros((n, n), dtype=complex) for _ in range(m)]
        for k in range(n):
            vector = basis[:, k]
            projective[owner[k]] += np.outer(vector, vector.conj())
        shares = [rng.random() + 0.01 for _ in range(m)]
        total = sum(shares)
        mix = rng.random()
        operators = [(1.0 - mix) * projective[i] + mix * (shares[i] / total) * np.eye(n) for i in range(m)]
        correction = np.eye(n) - sum(operators)
        operators[-1] = operators[-1] + correction  # removes rounding; the exact correction is zero
        solutions.append({'measurement_operators': [_pairs((op + op.conj().T) / 2.0) for op in operators]})
    return solutions
