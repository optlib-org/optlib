import math
import numpy as np


parameter_schema = [
    {'name': 'grid_subdivisions', 'type': 'integer', 'minimum': 6, 'maximum': 200, 'default': 25, 'role': 'size', 'description': 'Number of equal intervals along each independent feed-composition axis.'},
    {'name': 'example', 'type': 'integer', 'minimum': 1, 'maximum': 3, 'default': 3, 'role': 'data', 'description': 'Numbered example selecting the chemical system and estimated coordinates.'},
    {'name': 'criterion', 'type': 'string', 'default': 'A', 'role': 'other', 'description': 'A minimizes inverse trace loss and E maximizes the smallest information eigenvalue.'}
]
DATA_FIELDS = {
    'component_names': 'component_names[j] is the species name at zero-based component index j in source order.',
    'tau': 'tau[a][b] is the nominal dimensionless directional NRTL interaction from component a to component b.',
    'alpha': 'alpha[a][b] is the nominal dimensionless symmetric NRTL non-randomness parameter for components a and b.',
    'estimated_parameters': 'estimated_parameters[k] is [matrix name, a, b] for dimensionless coordinate k, with a symmetric alpha pair varied jointly.',
    'criterion': 'The dimensionless design criterion label, A or E.',
    'grid_step': 'Common dimensionless mole-fraction interval along the first and second feed axes.',
    'initial_mixtures': 'initial_mixtures[g][j] is the mole fraction of component j in feed g, ordered by increasing first and then second fraction.',
    'candidate_grid_indices': 'candidate_grid_indices[i] is the zero-based full-grid index of eligible two-phase experiment i, in increasing grid order.',
    'phase_compositions': 'phase_compositions[i][p][j] is the mole fraction of component j in equilibrium phase p of experiment i, water-richer phase first.',
    'sensitivities': 'sensitivities[i][p][j][k] is the fixed-feed derivative of measured mole fraction j in phase p of experiment i per unit of parameter k, for j equal to 0 or 1.',
    'elemental_information': 'elemental_information[i][p][j][k][l] is the dimensionless unit-weight Fisher information entry for coordinates k and l from measured fraction j in phase p of experiment i.'
}
SOLUTION_FIELDS = {'design_weights': 'design_weights[i] is scalar w_i, the dimensionless share of total effort allocated to eligible experiment i.'}


def _activity(x, tau, G):
    D = x @ G
    C = (x @ (tau * G)) / D
    A = G / D[..., None, :]
    P = A * (tau - C[..., None, :])
    cross = (A * x[..., None, :]) @ P.swapaxes(-1, -2)
    lng = C + (P @ x[..., None])[..., 0]
    return lng, P + P.swapaxes(-1, -2) - cross - cross.swapaxes(-1, -2)


def _bound(tau, G):
    return float(np.ptp(tau) * (1.0 + 2.0 * G.max() / G.min()) + 1.0)


def _section(w, h, tau, G):
    # Minimize the mixing Gibbs energy minus h*x[1] at fixed water fraction w.
    w = np.atleast_1d(w)
    rest = 1.0 - w
    if len(tau) == 2:
        x = np.column_stack((w, rest))
        lng, E = _activity(x, tau, G)
        curvature = 1.0 / (w * rest) + E[:, 0, 0] + E[:, 1, 1] - 2.0 * E[:, 0, 1]
    else:
        span = _bound(tau, G)
        q = np.full(w.shape, h, dtype=float)
        lo, hi = q - span, q + span
        for iteration in range(64):
            r = 1.0 / (1.0 + np.exp(-q))
            s = 1.0 / (1.0 + np.exp(q))
            x = np.column_stack((w, rest * r, rest * s))
            lng, E = _activity(x, tau, G)
            residual = q + lng[:, 1] - lng[:, 2] - h
            done = np.abs(residual) <= 4e-14 * (1.0 + abs(h))
            Ev = E[:, :, 1] - E[:, :, 2]
            scale = rest * r * s
            slope = 1.0 + scale * (Ev[:, 1] - Ev[:, 2])
            if np.all(done) or iteration == 63:
                break
            lo = np.where(residual < 0.0, q, lo)
            hi = np.where(residual > 0.0, q, hi)
            trial = q - residual / slope
            q = np.where(done, q, np.where((lo < trial) & (trial < hi), trial, (lo + hi) * 0.5))
        direction = np.column_stack((np.ones_like(w), -r, -s))
        curvature = 1.0 / (w * rest) + np.einsum('bi,bij,bj->b', direction, E, direction)
        curvature -= np.sum(direction * Ev, axis=1) ** 2 * scale / slope
    mu = np.log(x) + lng
    return x, mu[:, 0] - mu[:, -1], mu[:, -1], curvature


def _bisect(fun, lo, hi):
    for _ in range(52):
        mid = (lo + hi) * 0.5
        below = fun(mid) < 0.0
        lo, hi = np.where(below, mid, lo), np.where(below, hi, mid)
    return (lo + hi) * 0.5


def _opposite_branches(w, h, tau, G):
    probes = w[0] + (w[1] - w[0]) * np.array([0.0, 0.2, 0.5, 0.8, 1.0])
    k = _section(probes, h, tau, G)[3]
    return k[0] > 0.0 and k[-1] > 0.0 and np.min(k[1:-1]) < 0.0


def _tie(h, tau, G, guess):
    # Coexisting endpoints share the slope and intercept of a supporting tangent.
    eps = 2.0 ** -42
    w = np.array([0.004, 0.999]) if guess is None else guess[:, 0].copy()
    for _ in range(18):
        x, slope, intercept, k = _section(w, h, tau, G)
        gap = w[1] - w[0]
        if gap < 0.0001 or np.min(k) <= 0.0:
            break
        ds, db = slope[1] - slope[0], intercept[1] - intercept[0]
        if max(abs(ds), abs(db)) <= 3e-13:
            if _opposite_branches(w, h, tau, G):
                return x
            break
        step = (db + w[::-1] * ds) / (gap * k)
        rate = 1.0
        for value, delta in zip(w, step):
            if delta > 0.0:
                rate = min(rate, 0.9 * (1.0 - eps - value) / delta)
            elif delta < 0.0:
                rate = min(rate, 0.9 * (eps - value) / delta)
        trial = w + rate * step
        if trial[0] >= trial[1] or np.array_equal(trial, w):
            break
        w = trial

    def curvature(v):
        return _section(v, h, tau, G)[3]

    mesh = eps + (1.0 - 2.0 * eps) * (1.0 - np.cos(np.linspace(0.0, math.pi, 65))) * 0.5
    k = curvature(mesh)
    center = mesh[int(np.argmin(k))]
    if np.min(k) >= 0.0:
        for i in range(1, len(mesh) - 1):
            if k[i] > min(k[i - 1], k[i + 1]):
                continue
            a, b = mesh[i - 1], mesh[i + 1]
            for _ in range(44):
                l, r = (2.0 * a + b) / 3.0, (a + 2.0 * b) / 3.0
                kl, kr = curvature([l, r])
                if kl < kr:
                    b = r
                else:
                    a = l
            center = (a + b) * 0.5
            if curvature(center)[0] < 0.0:
                break
        else:
            return None
    turns = _bisect(lambda v: curvature(v) * np.array([-1.0, 1.0]), np.array([eps, center]), np.array([center, 1.0 - eps]))
    left, right = np.array([eps, turns[1]]), np.array([turns[0], 1.0 - eps])
    low = max(_section(left, h, tau, G)[1])
    high = min(_section(right, h, tau, G)[1])
    for _ in range(50):
        common = (low + high) * 0.5
        roots = _bisect(lambda v: _section(v, h, tau, G)[1] - common, left, right)
        x, _, intercept, _ = _section(roots, h, tau, G)
        if intercept[1] > intercept[0]:
            low = common
        else:
            high = common
        if high - low < 4e-15 * (1.0 + abs(common)):
            break
    return x


def _fraction(z, pair):
    return (z[0] - pair[0, 0]) / (pair[1, 0] - pair[0, 0])


def _system(z, x, f, tau, G):
    # Independent mole fractions enforce each phase sum exactly in the equations.
    n = len(z)
    eye = np.eye(n - 1)
    basis = np.vstack((eye, -np.ones(n - 1)))
    lng, E = _activity(x, tau, G)
    mu = np.log(x) + lng
    derivative = (E + np.eye(n) / x[:, :, None]) @ basis
    balance = x[0] + f * (x[1] - x[0]) - z
    residual = np.r_[mu[0] - mu[1], balance[:-1]]
    J = np.block([[derivative[0], -derivative[1], np.zeros((n, 1))], [(1.0 - f) * eye, f * eye, (x[1, :-1] - x[0, :-1])[:, None]]])
    return residual, J, basis, mu


def _refine(z, guess, low, high, tau, G):
    x = guess.copy()
    f = _fraction(z, x)
    for _ in range(14):
        residual, J, basis, mu = _system(z, x, f, tau, G)
        if np.max(np.abs(residual)) < 4e-13:
            h = mu[0, 1] - mu[0, 2]
            if 0.0 <= f <= 1.0 and low - 1e-10 <= h <= high + 1e-10 and x[1, 0] - x[0, 0] > 0.0001 and _opposite_branches(x[:, 0], h, tau, G):
                return x
            break
        delta = np.linalg.lstsq(J, -residual, rcond=None)[0]
        dx = delta[:-1].reshape(2, len(z) - 1) @ basis.T
        rate = min(1.0, 0.9 / max(1e-30, float(np.max(-dx / x))))
        x = x + rate * dx
        f += rate * delta[-1]
        if x[1, 0] <= x[0, 0]:
            break
    return None


def _feed_pair(z, levels, ties, tau, G):
    lng = _activity(z, tau, G)[0]
    h0 = math.log(z[1] / z[2]) + lng[1] - lng[2]

    def side(h, pair):
        if pair is not None and pair[0, 0] <= z[0] <= pair[1, 0]:
            return pair[0, 1] + _fraction(z, pair) * (pair[1, 1] - pair[0, 1]) - z[1]
        return h - h0

    a, b = 0, len(levels) - 1
    while b - a > 1:
        i = (a + b) // 2
        if side(levels[i], ties[i]) < 0.0:
            a = i
        else:
            b = i
    low, high = levels[a], levels[b]
    first, last = ties[a], ties[b]
    if first is None and last is None:
        return None
    guess = last if first is None else first
    if first is not None and last is not None:
        guess = (first + last) * 0.5
    pair = _refine(z, guess, low, high, tau, G)
    if pair is not None:
        return pair
    best = _tie(h0, tau, G, guess)
    if best is None or not (best[0, 0] <= z[0] <= best[1, 0]):
        return None
    error = abs(side(h0, best))
    for _ in range(56):
        if error < 2e-14:
            break
        h = (low + high) * 0.5
        trial = _tie(h, tau, G, guess)
        value = side(h, trial)
        if trial is not None:
            guess = trial
            if trial[0, 0] <= z[0] <= trial[1, 0] and abs(value) < error:
                best, error = trial, abs(value)
        if value < 0.0:
            low = h
        else:
            high = h
    return best


def _parameter_mu(x, tau, G, dt, dG):
    # Forward derivatives of all chemical potentials at fixed phase composition.
    D = x @ G
    C = (x @ (tau * G)) / D
    P = G * (tau - C) / D
    dD = x @ dG
    dC = (x @ (dt * G + tau * dG) - C * dD) / D
    dP = (dG * (tau - C) + G * (dt - dC[:, None, :]) - P * dD[:, None, :]) / D
    return (dC + dP @ x).T


def generate_data(seed: int, profile: dict) -> dict:
    m = int(profile['grid_subdivisions'])
    example = int(profile['example'])
    criterion = profile['criterion']
    if example == 2:
        names = ['water', 'trichloroethylene', 'acetone']
        tau = [[0.0, 5.98775, 1.38800], [3.60977, 0.0, -0.19920], [0.75701, -0.20102, 0.0]]
        alpha13 = 0.3000
    else:
        names = ['water', 'toluene', 'aniline']
        tau = [[0.0, 7.77063, 4.81462], [4.93035, 0.0, 1.59806], [1.27932, 0.03509, 0.0]]
        alpha13 = 0.3412
    alpha = [[0.0, 0.2485, alpha13], [0.2485, 0.0, 0.3000], [alpha13, 0.3000, 0.0]]
    coords = [['tau', a, b] for a in range(3) for b in range(3) if a != b]
    if example == 3:
        coords.extend([['alpha', a, b] for a in range(3) for b in range(a + 1, 3)])
    feeds = [[a / m, b / m, (m - a - b) / m] for a in range(m + 1) for b in range(m + 1 - a)]
    ids, phases, sensitivities, information = [], [], [], []
    T, A = np.array(tau), np.array(alpha)
    G = np.exp(-A * T)
    dt = np.zeros((len(coords), 3, 3))
    da = np.zeros_like(dt)
    for k, (name, a, b) in enumerate(coords):
        if name == 'tau':
            dt[k, a, b] = 1.0
        else:
            da[k, a, b] = da[k, b, a] = 1.0
    dG = -G * (A * dt + T * da)
    edges = []
    for absent in range(3):
        active = [j for j in range(3) if j != absent]
        ix = np.ix_(active, active)
        edges.append(_tie(0.0, T[ix], G[ix], None))
    cap = _bound(T, G) + math.log(m) + 1.0
    levels = [-cap] + [i * 0.5 for i in range(-24, 25)] + [cap]
    ties = [None] * len(levels)
    previous = edges[2]
    for i in reversed(range(len(levels))):
        previous = _tie(levels[i], T, G, previous)
        ties[i] = previous
        if previous is None:
            break

    for g, feed in enumerate(feeds):
        active = [j for j in range(3) if feed[j] > 0.0]
        n = len(active)
        if n == 1:
            continue
        ix = np.ix_(active, active)
        t, factors = T[ix], G[ix]
        z = np.array(feed)[active]
        if n == 2:
            pair = edges[feed.index(0.0)]
            if pair is None or not (pair[0, 0] <= z[0] <= pair[1, 0]):
                continue
        else:
            pair = _feed_pair(z, levels, ties, t, factors)
            if pair is None:
                continue
        f = _fraction(z, pair)
        residual, J, basis, _ = _system(z, pair, f, t, factors)
        if not (0.0 <= f <= 1.0 and np.max(np.abs(residual)) < 2e-8):
            raise ArithmeticError('Equilibrium residual exceeds the material-balance or activity tolerance.')
        dt_face = dt[:, active][:, :, active]
        dg_face = dG[:, active][:, :, active]
        rhs = np.zeros((2 * n - 1, len(coords)))
        rhs[:n] = _parameter_mu(pair[1], t, factors, dt_face, dg_face) - _parameter_mu(pair[0], t, factors, dt_face, dg_face)
        dy = np.linalg.solve(J, rhs)[:-1].reshape(2, n - 1, len(coords))
        full = np.zeros((2, 3))
        deriv = np.zeros((2, 3, len(coords)))
        full[:, active] = pair[::-1]
        deriv[:, active, :] = basis @ dy[::-1]
        ids.append(g)
        phases.append(full.tolist())
        measured = deriv[:, :2, :]
        sensitivities.append(measured.tolist())
        information.append((measured[..., :, None] * measured[..., None, :]).tolist())
    return {'component_names': names, 'tau': tau, 'alpha': alpha, 'estimated_parameters': coords, 'criterion': criterion, 'grid_step': 1.0 / m, 'initial_mixtures': feeds, 'candidate_grid_indices': ids, 'phase_compositions': phases, 'sensitivities': sensitivities, 'elemental_information': information}


def _information_coordinates(data):
    # Factor each stored H through its largest diagonal pivot. The arbitrary
    # sign of a rank-one factor cancels in every information entry.
    information = data['elemental_information']
    count = len(information)
    d = len(data['estimated_parameters'])
    factors = np.empty((count, 4, d))
    response = np.arange(4)
    for i, experiment in enumerate(information):
        H = np.asarray(experiment).reshape(4, d, d)
        pivot = H.diagonal(axis1=1, axis2=2).argmax(axis=1)
        diagonal = H[response, pivot, pivot]
        divisor = np.sqrt(np.where(diagonal > 0.0, diagonal, 1.0))
        factors[i] = H[response, pivot, :] / divisor[:, None]

    # R = V diag(1/a) makes R.T M R approximately I at uniform effort.
    # The floor only defines an invertible coordinate map on null directions.
    _, singular, vt = np.linalg.svd(factors.reshape(-1, d), full_matrices=False)
    scales = singular / math.sqrt(count)
    scales = np.maximum(scales, np.finfo(float).eps * max(1.0, float(scales[0])))
    return (factors @ vt.T) / scales, scales


def build_model(data: dict) -> dict:
    factors, scales = _information_coordinates(data)
    d = len(scales)
    weights = [f'w_{i}' for i in range(len(data['candidate_grid_indices']))]
    scalars = [{'name': w, 'lower': 0.0, 'upper': 1.0} for w in weights]
    blocks = [f'B_{p}_{j}' for p in range(2) for j in range(2)]
    matrices = [{'name': name, 'size': d} for name in blocks + ['M']]
    constraints = []

    def equal(name, terms, value=0.0):
        constraints.append({'name': name, 'terms': terms, 'lower': value, 'upper': value})

    equal('effort', [[w, 1.0] for w in weights], 1.0)
    is_a = data['criterion'] == 'A'
    unit = float(scales[-1])
    if is_a:
        # Q = c diag(R.T, diag(a) V.T) [[M,I],[I,X]] diag(R, V diag(a)).
        # Q22[k,k] / (c*a[k]^2) sums to the physical trace of X.
        c = max(1.0, 1.0 / unit)
        root_c = math.sqrt(c)
        matrices.append({'name': 'Q', 'size': 2 * d})
        objective = [[['Q', d + k, d + k], float(1.0 / (c * a * a))] for k, a in enumerate(scales)]
    else:
        # The physical eigenvalue bound is unit*u. Its metric in the new
        # basis is R.T R = diag(1/a^2), including on weak directions.
        matrices.append({'name': 'S', 'size': d})
        scalars.append({'name': 'u', 'lower': None, 'upper': None})
        objective = [['u', -unit]]

    for k in range(d):
        for l in range(k, d):
            diagonal = float(k == l)
            total = [[['M', k, l], 1.0]]
            for r, block in enumerate(blocks):
                # The block stores I + R.T B_pj R. Its physical information
                # is PSD by the nonnegative weighted outer-product equality.
                ref = [block, k, l]
                terms = [[ref, 1.0]]
                products = factors[:, r, k] * factors[:, r, l]
                for w, value in zip(weights, products):
                    if value != 0.0:
                        terms.append([w, -float(value)])
                equal(f'info_{r // 2}_{r % 2}_{k}_{l}', terms, diagonal)
                total.append([ref, -1.0])
            equal(f'sum_{k}_{l}', total, -4.0 * diagonal)
            if is_a:
                equal(f'block_{k}_{l}', [[['Q', k, l], 1.0 / root_c], [['M', k, l], -root_c]])
            elif k == l:
                metric = float(unit / (scales[k] * scales[k]))
                row_scale = 1.0 / math.sqrt(max(1.0, metric))
                equal(f'shift_{k}_{l}', [[['S', k, l], row_scale], [['M', k, l], -row_scale], ['u', metric * row_scale]])
            else:
                equal(f'shift_{k}_{l}', [[['S', k, l], 1.0], [['M', k, l], -1.0]])
        if is_a:
            for l in range(d):
                equal(f'identity_{k}_{l}', [[['Q', k, d + l], 1.0 / root_c]], root_c * float(k == l))
    return {'sense': 'minimize', 'matrices': matrices, 'scalars': scalars, 'objective': {'constant': 0.0, 'terms': objective}, 'constraints': constraints}
