import itertools

import numpy as np


OBJECTIVE_SENSE = 'maximize'

# DIMACS-style relative errors, as the library measures an SDP solution: the linear requirements' violations,
# ||v||_2 / (1 + ||b||_1), and each Gram matrix's max(0, -smallest eigenvalue) / (1 + ||b||_1), with b the right-hand
# sides the requirements state (here the nonconstant coefficients of the perturbed polynomial), must each be at most
# TOLERANCE.
TOLERANCE = 1e-5


def _monomial(key):
    """A monomial as the sorted tuple of its variable IDs, repeated by exponent, from a comma-separated key."""
    text = str(key).strip()
    return tuple(sorted(int(part) for part in text.split(',') if part.strip())) if text else ()


def _target(data):
    """Coefficients of obj_poly plus the linear perturbation sum_t p_t x_t, keyed by monomial."""
    target = {}
    for key, value in data['obj_poly'].items():
        monomial = _monomial(key)
        target[monomial] = target.get(monomial, 0.0) + float(value)
    for variable, value in zip(data['variables'], data['p']):
        monomial = (int(variable),)
        target[monomial] = target.get(monomial, 0.0) + float(value)
    return target


def _bases(data):
    """Each clique's basis monomials in the order of supports, and an issue when they are not exactly the monomials
    of degree at most relaxation_order in the clique's variables."""
    order = int(data['relaxation_order'])
    bases, issues = [], []
    for k, (clique, support) in enumerate(zip(data['cliques'], data['supports'])):
        clique = [int(v) for v in clique]
        basis = [tuple(sorted(v for v, power in zip(clique, row) for _ in range(int(power)))) for row in support]
        expected = {tuple(sorted(clique[h] for h in combination)) for degree in range(order + 1)
                    for combination in itertools.combinations_with_replacement(range(len(clique)), degree)}
        if len(basis) != len(expected) or set(basis) != expected:
            issues.append(f'supports[{k}] must list each monomial of degree at most {order} in clique {k + 1} once.')
        bases.append(basis)
    return bases, issues


def _matrices(value, sizes, issues):
    """The Gram matrices as float arrays, or None with an issue."""
    if not isinstance(value, (list, tuple)) or len(value) != len(sizes):
        issues.append(f'gram_matrices must hold one matrix per clique ({len(sizes)}).')
        return None
    arrays = []
    for k, (item, size) in enumerate(zip(value, sizes)):
        try:
            array = np.array(item, dtype=float)
        except (TypeError, ValueError):
            issues.append(f'gram_matrices[{k}] must be a {size} x {size} matrix of numbers.')
            return None
        if array.shape != (size, size):
            issues.append(f'gram_matrices[{k}] must be a {size} x {size} matrix; found shape {array.shape}.')
            return None
        if not np.all(np.isfinite(array)):
            issues.append(f'gram_matrices[{k}] has entries that are not finite numbers.')
            return None
        arrays.append(array)
    return arrays


def check_solution(data, solution):
    if not isinstance(solution, dict) or 'gram_matrices' not in solution:
        return ['The solution must be a dict with the key gram_matrices.']
    bases, issues = _bases(data)
    if issues:
        return issues
    arrays = _matrices(solution['gram_matrices'], [len(basis) for basis in bases], issues)
    if arrays is None:
        return issues
    target = _target(data)
    scale = 1.0 + sum(abs(value) for monomial, value in target.items() if monomial)  # 1 + ||b||_1

    worst_asymmetry, worst_eigen = (0.0, -1), (0.0, -1)
    for k, array in enumerate(arrays):
        magnitude = 1.0 + float(np.max(np.abs(array)))
        asymmetry = float(np.max(np.abs(array - array.T))) / magnitude
        if asymmetry > worst_asymmetry[0]:
            worst_asymmetry = (asymmetry, k)
        smallest = float(np.linalg.eigvalsh((array + array.T) / 2.0)[0])
        if -smallest > worst_eigen[0]:
            worst_eigen = (-smallest, k)
    if worst_asymmetry[0] > TOLERANCE:
        issues.append(f'Every Gram matrix must be symmetric; gram_matrices[{worst_asymmetry[1]}] has relative '
                      f'asymmetry {worst_asymmetry[0]:.3g}.')
    if worst_eigen[0] / scale > TOLERANCE:
        issues.append(f'Every Gram matrix must be positive semidefinite; gram_matrices[{worst_eigen[1]}] has smallest '
                      f'eigenvalue {-worst_eigen[0]:.6g} (relative error {worst_eigen[0] / scale:.3g} > '
                      f'{TOLERANCE:g}).')

    gram = {}
    for basis, array in zip(bases, arrays):
        for r, left in enumerate(basis):
            for s, right in enumerate(basis):
                monomial = tuple(sorted(left + right))
                if monomial:
                    gram[monomial] = gram.get(monomial, 0.0) + float(array[r, s])
    monomials = set(gram) | {monomial for monomial in target if monomial}
    mismatch = np.array([abs(gram.get(m, 0.0) - target.get(m, 0.0)) for m in monomials])
    error = float(np.linalg.norm(mismatch)) / scale if len(mismatch) else 0.0
    if error > TOLERANCE:
        worst = max(monomials, key=lambda m: abs(gram.get(m, 0.0) - target.get(m, 0.0)))
        issues.append('Every nonconstant coefficient of sum_k v_k(x)^T Q_k v_k(x) must equal that of the perturbed '
                      f'polynomial: relative error {error:.3g} > {TOLERANCE:g}, worst at monomial '
                      f'{",".join(map(str, worst))} ({gram.get(worst, 0.0):.6g} against {target.get(worst, 0.0):.6g}).')
    return issues


def solution_objective(data, solution):
    """The certified lower bound: the polynomial's constant coefficient (zero) less sum_k Q_k at the constant
    monomial."""
    bases, _ = _bases(data)
    constant = _target(data).get((), 0.0)
    total = 0.0
    for basis, item in zip(bases, solution['gram_matrices']):
        position = basis.index(())
        total += float(item[position][position])
    return constant - total


def random_solutions(data, seed, count):
    # A feasible point is a clique-wise SOS decomposition of the perturbed polynomial less a constant: whether one
    # exists, and finding one, is itself a semidefinite feasibility problem (the perturbation's linear terms must be
    # absorbed by the singular quadratic and quartic parts within the cliques), so no construction from the
    # coefficients alone yields one.
    return []
