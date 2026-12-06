import itertools
import math
import random

import numpy as np


OBJECTIVE_SENSE = 'minimize'

# DIMACS-style relative errors, as the library measures an SDP solution. Each scalar equality of the problem may miss
# its target by the data's equality_tolerance epsilon; what exceeds epsilon is a violation. The violations of each
# requirement (pair antisymmetry and symmetry, spin-sector zeros, contractions, traces, alpha counts, spin), ||v||_2 /
# (1 + ||b||_1), and each spin block's max(0, -smallest eigenvalue) / (1 + ||b||_1) must be at most TOLERANCE; b holds
# the stated targets N, N(N-1), N_alpha, N_alpha(N_alpha-1) and 3N - 4S(S+1).
TOLERANCE = 1e-5


def _orbitals(data):
    """Count r, spin s_i (+1/2 alpha, -1/2 beta) and spatial index of every spin orbital."""
    r = int(data['num_spin_orbitals'])
    labels = data['spin_orbitals']
    spin = np.array([0.5 if str(label) == 'alpha' else -0.5 for _, label in labels])
    space = np.array([int(p) for p, _ in labels])
    return r, spin, space


def _pairs(r):
    return np.array(list(itertools.combinations(range(r), 2)), dtype=int).reshape(-1, 2)


def _full_from_pairs(compact, r):
    """The antisymmetric four-index Gamma from its matrix on increasing pairs."""
    pairs = _pairs(r)
    tensor = np.zeros((r, r, r, r))
    i, j = pairs[:, 0], pairs[:, 1]
    for left_i, left_j, row_sign in ((i, j, 1.0), (j, i, -1.0)):
        for right_i, right_j, col_sign in ((i, j, 1.0), (j, i, -1.0)):
            tensor[left_i[:, None], left_j[:, None], right_i[None, :], right_j[None, :]] = row_sign * col_sign * compact
    return tensor


def _read(solution, r, issues):
    """gamma (r x r) and Gamma (the r^4 tensor, or its matrix on increasing pairs in lexicographic order)."""
    try:
        gamma = np.array(solution['one_body_rdm'], dtype=float)
        gamma_two = np.array(solution['two_body_rdm'], dtype=float)
    except (TypeError, ValueError):
        issues.append('one_body_rdm and two_body_rdm must be arrays of numbers.')
        return None, None, None
    count = r * (r - 1) // 2
    if gamma.shape != (r, r):
        issues.append(f'one_body_rdm must be a {r} x {r} matrix; found shape {gamma.shape}.')
    if gamma_two.shape not in ((r, r, r, r), (count, count)):
        issues.append(f'two_body_rdm must have shape ({r}, {r}, {r}, {r}) or, on increasing pairs, ({count}, {count}); '
                      f'found {gamma_two.shape}.')
    if issues:
        return None, None, None
    if not (np.all(np.isfinite(gamma)) and np.all(np.isfinite(gamma_two))):
        issues.append('The density matrices have entries that are not finite numbers.')
        return None, None, None
    if gamma_two.shape == (count, count):
        deviation = np.abs(gamma_two - gamma_two.T).ravel()
        gamma_two = _full_from_pairs((gamma_two + gamma_two.T) / 2.0, r)
    else:
        projected = (gamma_two - gamma_two.transpose(1, 0, 2, 3) - gamma_two.transpose(0, 1, 3, 2)
                     + gamma_two.transpose(1, 0, 3, 2)) / 4.0
        projected = (projected + projected.transpose(2, 3, 0, 1)) / 2.0
        deviation = np.abs(gamma_two - projected).ravel()
        gamma_two = projected
    deviation = np.concatenate([deviation, np.abs(gamma - gamma.T).ravel()])
    return (gamma + gamma.T) / 2.0, gamma_two, deviation


def _sectors(items, labels):
    groups = {}
    for item, label in zip(items, labels):
        groups.setdefault(int(round(2.0 * label)), []).append(item)
    return [np.array(groups[key], dtype=int) for key in sorted(groups, reverse=True)]


def _blocks(gamma, tensor, spin):
    """The spin blocks of gamma, I - gamma, P = Gamma, Q, G, T1 and T2 (equations (11), (13), (15), (17))."""
    r = len(spin)
    ids = np.arange(r)
    pairs = _pairs(r)
    ordered = np.array(list(itertools.product(range(r), repeat=2)), dtype=int)
    triples = np.array(list(itertools.combinations(range(r), 3)), dtype=int).reshape(-1, 3)
    mixed = np.array([(i, j, k) for i in range(r) for j, k in pairs], dtype=int).reshape(-1, 3)

    def eq(x, y):
        return (x[:, None] == y[None, :]).astype(float)

    blocks = []
    for rows in _sectors(ids, spin):
        block = gamma[np.ix_(rows, rows)]
        blocks.append(('gamma', block))
        blocks.append(('I - gamma', np.eye(len(rows)) - block))
    for rows in _sectors(pairs, spin[pairs[:, 0]] + spin[pairs[:, 1]]):
        i, j = rows[:, 0], rows[:, 1]
        p = tensor[i[:, None], j[:, None], i[None, :], j[None, :]]
        blocks.append(('P', p))
        q = (eq(i, i) * eq(j, j) + p - eq(i, i) * gamma[j[:, None], j[None, :]]
             - eq(j, j) * gamma[i[:, None], i[None, :]] + eq(i, j) * gamma[j[:, None], i[None, :]]
             + eq(j, i) * gamma[i[:, None], j[None, :]])
        blocks.append(('Q', q))
    for rows in _sectors(ordered, spin[ordered[:, 0]] - spin[ordered[:, 1]]):
        i, j = rows[:, 0], rows[:, 1]
        g = tensor[i[:, None], j[None, :], j[:, None], i[None, :]] + eq(i, i) * gamma[j[None, :], j[:, None]]
        blocks.append(('G', g))
    for rows in _sectors(triples, spin[triples].sum(axis=1)):
        t1 = eq(np.arange(len(rows)), np.arange(len(rows)))
        for m in range(3):
            a_m = rows[:, m]
            a_rest = rows[:, [x for x in range(3) if x != m]]
            for n in range(3):
                c_m = rows[:, n]
                c_rest = rows[:, [x for x in range(3) if x != n]]
                sign = -1.0 if (m + n) % 2 else 1.0
                same_rest = eq(a_rest[:, 0], c_rest[:, 0]) * eq(a_rest[:, 1], c_rest[:, 1])
                minor = tensor[a_rest[:, 0][:, None], a_rest[:, 1][:, None], c_rest[:, 0][None, :], c_rest[:, 1][None, :]]
                t1 += sign * (eq(a_m, c_m) * minor - same_rest * gamma[a_m[:, None], c_m[None, :]])
        blocks.append(('T1', t1))
    for rows in _sectors(mixed, spin[mixed[:, 0]] - spin[mixed[:, 1]] - spin[mixed[:, 2]]):
        i, j, k = rows[:, 0], rows[:, 1], rows[:, 2]
        I, J, K = i[:, None], j[:, None], k[:, None]
        U, V, W = i[None, :], j[None, :], k[None, :]
        t2 = (eq(j, j) * eq(k, k) * gamma[I, U] + eq(i, i) * tensor[V, W, J, K]
              - eq(j, j) * tensor[I, W, U, K] + eq(j, k) * tensor[I, V, U, K]
              + eq(k, j) * tensor[I, W, U, J] - eq(k, k) * tensor[I, V, U, J])
        blocks.append(('T2', t2))
    return blocks


def _measures(data, gamma, tensor):
    """Signed residuals of the contraction, trace, alpha-count and spin equalities, by requirement."""
    r, spin, space = _orbitals(data)
    n = float(data['num_electrons'])
    n_alpha = float(data['num_alpha_electrons'])
    s = float(data['total_spin'])
    alpha = np.flatnonzero(spin > 0)
    beta = np.flatnonzero(spin < 0)
    contraction = np.einsum('ijkj->ik', tensor) - (n - 1.0) * gamma
    pair_diagonal = np.einsum('ijij->ij', tensor)
    traces = np.array([np.trace(gamma) - n, pair_diagonal.sum() - n * (n - 1.0)])
    counts = np.array([gamma[alpha, alpha].sum() - n_alpha,
                       pair_diagonal[np.ix_(alpha, alpha)].sum() - n_alpha * (n_alpha - 1.0)])
    beta_of = {int(space[b]): int(b) for b in beta}
    cross = 0.0
    for p in alpha:
        for q in alpha:
            cross += tensor[p, beta_of[int(space[q])], q, beta_of[int(space[p])]]
    value = (pair_diagonal[np.ix_(alpha, alpha)].sum() + pair_diagonal[np.ix_(beta, beta)].sum()
             - 2.0 * pair_diagonal[np.ix_(alpha, beta)].sum() - 4.0 * cross + 3.0 * n - 4.0 * s * (s + 1.0))
    return [('Every contraction sum_j Gamma[i,j;k,j] must equal (N-1) gamma[i,k]', contraction.ravel()),
            ('The traces of gamma and Gamma must equal N and N(N-1)', traces),
            ('The alpha traces of gamma and Gamma must equal N_alpha and N_alpha(N_alpha-1)', counts),
            ('The squared spin must equal S(S+1) (normalization of equation (21))', np.array([value]))]


def _scale(data):
    n = float(data['num_electrons'])
    n_alpha = float(data['num_alpha_electrons'])
    s = float(data['total_spin'])
    return 1.0 + abs(n) + abs(n * (n - 1.0)) + abs(n_alpha) + abs(n_alpha * (n_alpha - 1.0)) + abs(3.0 * n - 4.0 * s * (s + 1.0))


def check_solution(data, solution):
    if not isinstance(solution, dict) or 'one_body_rdm' not in solution or 'two_body_rdm' not in solution:
        return ['The solution must be a dict with the keys one_body_rdm and two_body_rdm.']
    r, spin, _ = _orbitals(data)
    issues = []
    gamma, tensor, deviation = _read(solution, r, issues)
    if gamma is None:
        return issues
    scale = _scale(data)
    epsilon = float(data['equality_tolerance'])
    groups = [('Gamma must be antisymmetric in each index pair and, like gamma, symmetric', deviation)]
    sector_one = spin[:, None] != spin[None, :]
    sum_spin = spin[:, None] + spin[None, :]
    sector_two = sum_spin[:, :, None, None] != sum_spin[None, None, :, :]
    groups.append(('Entries connecting different spin sectors must be 0',
                   np.concatenate([np.abs(gamma[sector_one]), np.abs(tensor[sector_two])])))
    for label, residual in _measures(data, gamma, tensor):
        groups.append((label + f' within epsilon = {epsilon:g}', np.maximum(0.0, np.abs(residual) - epsilon)))
    total = 0.0
    reported = False
    for label, violations in groups:
        norm = float(np.linalg.norm(violations)) if violations.size else 0.0
        total += norm * norm
        if norm / scale > TOLERANCE:
            issues.append(f'{label}; relative error {norm / scale:.3g}, largest violation {float(np.max(violations)):.3g}.')
            reported = True
    if not reported and math.sqrt(total) / scale > TOLERANCE:
        issues.append(f'The linear requirements together exceed the tolerance: relative error {math.sqrt(total) / scale:.3g}.')
    worst = {}
    for name, block in _blocks(gamma, tensor, spin):
        smallest = float(np.linalg.eigvalsh((block + block.T) / 2.0)[0]) if block.size else 0.0
        worst[name] = min(worst.get(name, smallest), smallest)
    for name, smallest in worst.items():
        if max(0.0, -smallest) / scale > TOLERANCE:
            issues.append(f'Every spin block of {name} must be positive semidefinite; the smallest eigenvalue is '
                          f'{smallest:.6g} (relative error {max(0.0, -smallest) / scale:.3g}).')
    return issues


def _integrals(data):
    """Spin-orbital h1[i,k] and h2[i,j,k,l] = (p_i p_k | p_j p_l) with equal spins on i,k and on j,l."""
    r, spin, space = _orbitals(data)
    m = len(data['one_body_integrals'])
    eri = np.zeros((m, m, m, m))
    for p, q, s, t, value in data['two_body_integrals']:
        p, q, s, t = int(p), int(q), int(s), int(t)
        for a, b in ((p, q), (q, p)):
            for c, d in ((s, t), (t, s)):
                eri[a, b, c, d] = value
                eri[c, d, a, b] = value
    same = (spin[:, None] == spin[None, :]).astype(float)
    one = np.array(data['one_body_integrals'], dtype=float)[np.ix_(space, space)] * same
    two = eri[np.ix_(space, space, space, space)].transpose(0, 2, 1, 3) * same[:, None, :, None] * same[None, :, None, :]
    return one, two


def solution_objective(data, solution):
    """sum_{i,k} h1[i,k] gamma[k,i] + (1/2) sum_{i,j,k,l} h2[i,j,k,l] Gamma[k,l;i,j]."""
    r, _, _ = _orbitals(data)
    issues = []
    gamma, tensor, _ = _read(solution, r, issues)
    if gamma is None:
        raise ValueError('; '.join(issues))
    one, two = _integrals(data)
    return float(np.einsum('ik,ki->', one, gamma) + 0.5 * np.einsum('ijkl,klij->', two, tensor))


def random_solutions(data, seed, count):
    """Ensembles of one to three high-spin determinants built on randomly rotated spatial orbitals: the first N_beta
    rotated orbitals doubly occupied and the next N_alpha - N_beta singly occupied with alpha spin, an S = (N_alpha -
    N_beta)/2 spin eigenstate. A determinant's gamma = C C^T and Gamma[i,j;k,l] = gamma[i,k] gamma[j,l] - gamma[i,l]
    gamma[j,k] are N-representable, so every positivity condition holds; mixtures keep every linear condition."""
    r, spin, space = _orbitals(data)
    n = int(data['num_electrons'])
    n_alpha = int(data['num_alpha_electrons'])
    n_beta = n - n_alpha
    m = len(data['one_body_integrals'])
    if not (0 <= n_beta <= n_alpha <= m):
        return []
    rng = random.Random(seed)
    alpha = {int(space[i]): i for i in range(r) if spin[i] > 0}
    beta = {int(space[i]): i for i in range(r) if spin[i] < 0}
    solutions = []
    for _ in range(max(0, int(count)) * 3):
        if len(solutions) >= count:
            break
        weights = [rng.random() + 0.05 for _ in range(rng.randint(1, 3))]
        total = sum(weights)
        gamma = np.zeros((r, r))
        tensor = np.zeros((r, r, r, r))
        for weight in weights:
            rotation, _ = np.linalg.qr(np.array([[rng.gauss(0.0, 1.0) for _ in range(m)] for _ in range(m)]))
            columns = []
            for orbital, occupied in ((alpha, n_alpha), (beta, n_beta)):
                for o in range(occupied):
                    column = np.zeros(r)
                    for p in range(m):
                        column[orbital[p]] = rotation[p, o]
                    columns.append(column)
            coefficients = np.array(columns).T.reshape(r, len(columns))
            one = coefficients @ coefficients.T
            two = np.einsum('ik,jl->ijkl', one, one) - np.einsum('il,jk->ijkl', one, one)
            gamma += (weight / total) * one
            tensor += (weight / total) * two
        candidate = {'one_body_rdm': gamma.tolist(), 'two_body_rdm': tensor.tolist()}
        if not check_solution(data, candidate):
            solutions.append(candidate)
    return solutions
