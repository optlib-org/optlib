import math
import numpy as np


parameter_schema = [
    {'name': 'constraint_entry_budget', 'type': 'integer', 'default': 1900000, 'minimum': 468, 'maximum': 16040000, 'role': 'size', 'description': 'Upper bound on the total number of upper-triangular equality coefficients.'},
    {'name': 'dual_has_interior_flag', 'type': 'integer', 'default': 0, 'minimum': 0, 'maximum': 1, 'role': 'difficulty', 'description': 'One selects a positive definite second equality matrix. Zero selects an ordinary random second matrix.'}
]

DATA_FIELDS = {
    'n': 'Integer order of each SDP matrix, counted in rows or columns. Matrix row and column indices run from 0 through n-1.',
    'm': 'Integer number of scalar trace equalities. Equality indices run from 0 through m-1.',
    'constraint_matrices': 'A[i][j][k] is the dimensionless entry in row j, column k of the original symmetric equality matrix i. Both triangles store the actual matrix entries, before off-diagonal doubling or equality-row scaling.',
    'right_hand_sides': 'b[i] is the signed, dimensionless target of original equality i, equal to the full trace inner product of A[i] and X_star before row scaling. The first target is exactly zero by construction.',
    'cost_matrix': 'C[j][k] is the dimensionless row j, column k entry of the minimization cost matrix Z_star + sum_i y_star[i] A[i]. Both triangles store actual matrix entries. The objective is the signed full trace inner product of C and X.',
    'gap': 'Dimension of the common nullspace of a maximally complementary optimal pair, counted in basis directions.',
    'primal_rank': 'Number of positive eigenvalues of the planted primal optimum X_star, called NoP.',
    'dual_slack_rank': 'Number of positive eigenvalues of the planted optimal dual slack Z_star, called NoD.',
    'dual_has_interior_flag': 'Dimensionless binary selector for A[1], the second equality matrix. One selects (M M^T + I)/n and guarantees dual strict feasibility. Zero selects ordinary symmetric sampling.',
    'orthogonal_basis': 'Q[j][k] is coordinate j of dimensionless orthonormal basis column k. Consecutive column blocks P, G, D span the primal range, common nullspace and dual slack range, with widths primal_rank, gap and dual_slack_rank.',
    'planted_primal_matrix': 'X_star[j][k] is the dimensionless row j, column k entry of the planted primal optimum P diag(dx) P^T whose trace inner products give b.',
    'planted_dual_slack': 'Z_star[j][k] is the dimensionless row j, column k entry of the planted optimal PSD slack D diag(dz) D^T, equal in exact arithmetic to C - sum_i y_star[i] A[i].',
    'planted_dual_multipliers': 'y_star[i] is the signed, dimensionless optimal dual multiplier of original unscaled equality i in the convention Z_star = C - sum_i y_star[i] A[i]. The planted optimal value is sum_i b[i] y_star[i], including its sign.',
    'generation_draws': 'Dimensionless synthetic draws, all zero-based. R[j][k] is the basis input at row j, column k. dx[t] and dz[t] are positive eigenvalues in P-column and D-column order respectively. M[j][k] is the flag-1 factor at row j, column k, with M empty at flag 0. Each replaced record gives equality index i and its original symmetric draw A[j][k] before independence repair.'
}

SOLUTION_FIELDS = {
    'primal_matrix': 'X[j][k] is the dimensionless entry at row j and column k of the symmetric positive semidefinite decision matrix.'
}


def _mirror(a):
    return np.triu(a) + np.triu(a, 1).T


def _residual(vector, basis):
    # Packed coordinates preserve the Frobenius inner product.
    for _ in range(2):
        vector = vector - (basis @ vector) @ basis
    return vector


def _order_parameter(budget):
    r = 1
    while 4 * (r + 1) ** 2 * (4 * (r + 1) + 1) <= budget:
        r += 1
    return r


def generate_data(seed: int, profile: dict) -> dict:
    """Generate the specified synthetic instance in the original equality units.

    The seed fixes the basis input, spectra, equality draws and multipliers.
    The supplied specification fixes the SVD convention, YY completion and
    deterministic independence repair. In exact arithmetic the signed value
    sum_i b[i] y[i] equals the primal objective at the planted matrix.
    """
    r = _order_parameter(int(profile['constraint_entry_budget']))
    flag = int(profile['dual_has_interior_flag'])
    n, m = 4 * r, 2 * r
    rng = np.random.default_rng(seed)
    raw = rng.random((n, n))
    q = np.linalg.svd(raw, full_matrices=True)[0]
    pivots = np.argmax(np.abs(q), axis=0)
    q *= np.sign(q[pivots, np.arange(n)])
    primal, common, dual = q[:, :r], q[:, r:3*r], q[:, 3*r:]
    dx = 100.0 * rng.random(r) + 0.1
    dz = 100.0 * rng.random(r) + 0.1
    x = _mirror((primal * dx) @ primal.T)
    z = _mirror((dual * dz) @ dual.T)
    # The specified YY completion couples the first primal and dual directions.
    cross = np.outer(primal[:, 0], dual[:, 0])
    first = _mirror(common @ common.T + cross + cross.T)
    matrices = [first.tolist()]
    targets = [0.0]
    draws = {'R': raw.tolist(), 'dx': dx.tolist(), 'dz': dz.tolist(), 'M': [], 'replaced': []}

    upper = np.triu_indices(n)
    small = np.triu_indices(r)
    weights = np.where(small[0] == small[1], 1.0, np.sqrt(2.0))
    directions = np.empty((m - 1, len(weights)))
    x_wide = x.astype(np.longdouble)
    for i in range(1, m):
        special = flag == 1 and i == 1
        if special:
            factor = rng.random((n, n))
            draws['M'] = factor.tolist()
            a = _mirror((factor @ factor.T + np.eye(n)) / n)
        else:
            a = np.empty((n, n))
            a[upper] = rng.uniform(-10000.0, 10000.0, len(upper[0]))
            a[upper[1], upper[0]] = a[upper]

        basis = directions[:i-1]
        packed = (primal.T @ a @ primal)[small] * weights
        residual = _residual(packed, basis)
        tolerance = n * np.finfo(float).eps * np.linalg.norm(a)
        if not special and np.linalg.norm(residual) <= tolerance:
            draws['replaced'].append({'i': i, 'A': a.tolist()})
            coordinate = int(np.argmin(np.einsum('ij,ij->j', basis, basis)))
            unit = np.zeros(len(weights))
            unit[coordinate] = 1.0
            repair = _residual(unit, basis)
            repair /= np.linalg.norm(repair)
            h = np.zeros((r, r))
            h[small] = repair / weights
            a = _mirror(10000.0 * (primal @ _mirror(h) @ primal.T))
            residual = _residual((primal.T @ a @ primal)[small] * weights, basis)
        directions[i-1] = residual / np.linalg.norm(residual)
        matrices.append(a.tolist())
        targets.append(float(np.sum(a * x_wide)))

    y = rng.uniform(-10000.0, 10000.0, m)
    cost = z.astype(np.longdouble)
    for i in range(m):
        cost += y[i] * np.asarray(matrices[i], dtype=np.longdouble)
    return {
        'n': n, 'm': m, 'constraint_matrices': matrices, 'right_hand_sides': targets,
        'cost_matrix': _mirror(cost.astype(float)).tolist(), 'gap': 2 * r,
        'primal_rank': r, 'dual_slack_rank': r, 'dual_has_interior_flag': flag,
        'orthogonal_basis': q.tolist(), 'planted_primal_matrix': x.tolist(),
        'planted_dual_slack': z.tolist(), 'planted_dual_multipliers': y.tolist(),
        'generation_draws': draws
    }


def _trace_terms(matrix, refs):
    terms = []
    for ref in refs:
        _, j, k = ref
        value = matrix[j][k]
        if value != 0.0:
            terms.append([ref, float(value if j == k else 2.0 * value)])
    return terms


def build_model(data: dict) -> dict:
    n = data['n']
    refs = [['X', j, k] for j in range(n) for k in range(j, n)]
    targets = data['right_hand_sides']
    reference_exp = math.frexp(max(abs(b) for b in targets))[1]
    rows = []
    for i in range(data['m']):
        target = float(targets[i])
        terms = _trace_terms(data['constraint_matrices'][i], refs)
        if i > 0:
            # Lift smaller augmented rows to comparable magnitudes using exact binary scaling.
            peak = max(abs(target), max(abs(term[1]) for term in terms))
            shift = reference_exp - math.frexp(peak)[1]
            if shift > 0:
                scale = math.ldexp(1.0, shift)
                for term in terms:
                    term[1] *= scale
                target *= scale
        rows.append({'name': 'eq_' + str(i), 'terms': terms, 'lower': target, 'upper': target})
    return {
        'sense': 'minimize', 'matrices': [{'name': 'X', 'size': n}], 'scalars': [],
        'objective': {'constant': 0.0, 'terms': _trace_terms(data['cost_matrix'], refs)},
        'constraints': rows
    }
