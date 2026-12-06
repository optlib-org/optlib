import itertools
import math
import random
import numpy as np


parameter_schema = [
    {'name': 'heavy_atom_electrons_outside_helium_core', 'type': 'integer', 'default': 1, 'minimum': 1, 'maximum': 11, 'role': 'size', 'description': 'Heavy-atom nuclear charge minus two, from LiH through AlH.'},
    {'name': 'include_lithium_p_shell', 'type': 'integer', 'default': 0, 'minimum': 0, 'maximum': 1, 'role': 'size', 'description': 'For LiH, retain the three lithium p columns of the orthogonalized STO-6G basis when set to 1. At 0 retain the Li 1s, Li 2s and H 1s columns. Other hydrides use their full basis.'}
]

DATA_FIELDS = {
    'molecular_geometry': 'Fixed nuclei in heavy-atom then hydrogen order, with element, charge in elementary charges, Cartesian xyz in bohr, bond length in bohr and distance provenance.',
    'basis_set': 'Unitless parent basis name STO-6G. Spatial indices follow atomic shell order with p components x,y,z after symmetric Lowdin orthogonalization. Six-spin-orbital LiH retains columns Li 1s, Li 2s and H 1s in that order.',
    'num_spin_orbitals': 'Count r of retained orthonormal spin orbitals.',
    'spin_orbitals': 'Entry i is [zero-based retained spatial index p, spin label], with alpha orbitals followed by beta orbitals in matching spatial order.',
    'num_electrons': 'Total electron count N of the hydride.',
    'num_alpha_electrons': 'Alpha electron count in the highest-weight spin sector.',
    'total_spin': 'Total electronic spin quantum number S in units of hbar.',
    'one_body_integrals': 'Entry [p][q] is the retained orthonormal spatial kinetic plus nuclear-attraction integral in hartree, common to both spins with an equal-spin delta.',
    'two_body_integrals': 'Records [p,q,s,t,value] give spatial Coulomb integrals (pq|st) in hartree, with p<=q, s<=t and (p,q)<=(s,t) lexicographically. Spin h2[i,j,k,l] uses (p_i p_k|p_j p_l) and equal spins on i,k and j,l.',
    'attraction_quadrature': 'Entry k is the dimensionless u node of stratum k in increasing order, shared by all nuclear-attraction integrals with weight 1/64.',
    'equality_tolerance': 'Dimensionless absolute tolerance on each physical residual in its stated normalization.'
}

SOLUTION_FIELDS = {
    'one_body_rdm': 'Dimensionless gamma[i,k] = <a_k^dagger a_i>. The leading y scalars store its upper triangles by column within decreasing spin sectors. Divide off-diagonals by sqrt(2), reflect by symmetry and set cross-sector entries to zero.',
    'two_body_rdm': 'Dimensionless Gamma[i,j;k,l] = <a_k^dagger a_l^dagger a_j a_i>. The remaining y scalars store compact increasing-pair blocks by decreasing spin sector, lexicographic pair order and upper-triangle column order. Divide off-diagonals by sqrt(2), reflect by symmetry and negate for each pair reversal. Repeated indices within a pair and cross-sector entries give zero.'
}

K_EXP = [23.10303149, 4.235915534, 1.185056519, 0.4070988982, 0.1580884150, 0.06510953954]
K_S = [0.00916359628, 0.04936149294, 0.1685383049, 0.3705627997, 0.4164915298, 0.1303340841]
L_LI_EXP = [6.597563981, 1.305830092, 0.4058510193, 0.1561455158, 0.06781410394, 0.03108416550]
L_S = [-0.01325278809, -0.04699171014, -0.03378537151, 0.2502417861, 0.5951172526, 0.2407061763]
L_P = [0.003759696623, 0.03767936984, 0.1738967435, 0.4180364347, 0.4258595477, 0.1017082955]
M_NA_EXP = [9.433006047, 2.526243756, 0.9473682506, 0.4240594435, 0.2098454079, 0.1081470943]
M_S = [-0.007943126362, -0.07100264172, -0.1785026925, 0.1510635058, 0.7354914767, 0.2760593123]
M_P = [-0.007139358907, -0.01829277070, 0.07621621428, 0.4145098597, 0.4889621471, 0.1058816521]
ELEMENTS = [['Li', 2.69, 0.80], ['Be', 3.68, 1.15], ['B', 4.68, 1.50], ['C', 5.67, 1.72], ['N', 6.67, 1.95], ['O', 7.66, 2.25], ['F', 8.65, 2.55], ['Ne', 9.64, 2.88], ['Na', 10.61, 3.48], ['Mg', 11.59, 3.90], ['Al', 12.56, 4.36]]


def _basis(charge, bond):
    _, core, inner = ELEMENTS[charge - 3]
    orbitals = []

    def shell(exponents, scale, s_coeff, p_coeff, center):
        exps = np.array(exponents) * scale
        norm = (2.0 * exps / math.pi) ** 0.75
        orbitals.append((exps, norm * s_coeff, -1, center))
        if p_coeff is not None:
            weights = norm * np.sqrt(4.0 * exps) * p_coeff
            for axis in range(3):
                orbitals.append((exps, weights, axis, center))

    shell(K_EXP, core ** 2, K_S, None, 0.0)
    shell(L_LI_EXP, (inner / 0.80) ** 2, L_S, L_P, 0.0)
    if charge >= 11:
        scale = 1.0 if charge == 11 else 1.395448293 / 1.478740622
        shell(M_NA_EXP, scale, M_S, M_P, 0.0)
    shell(K_EXP, 1.24 ** 2, K_S, None, bond)
    return orbitals


def _moment_product(axis_a, axis_b, center, za, zb, variance, raised=-1):
    value = 1.0
    for axis in range(3):
        left = axis == axis_a
        degree = int(axis == axis_b) + 2 * int(axis == raised)
        if not left and degree == 0:
            continue
        da = center - za if axis == 2 else 0.0
        db = center - zb if axis == 2 else 0.0
        moments = [1.0, db, db * db + variance, db * (db * db + 3.0 * variance)]
        part = moments[degree]
        if left:
            part = da * part
            if degree:
                part = part + degree * variance * moments[degree - 1]
        value = value * part
    return value


def _primitive_pair(left, right, nuclei, tau2, quad_weights):
    a, wa, axis_a, za = left
    b, wb, axis_b, zb = right
    a = np.repeat(a, len(b))
    b = np.tile(b, len(wa))
    p = a + b
    center = (a * za + b * zb) / p
    weights = np.outer(wa, wb).ravel() * np.exp(-(a * b / p) * (za - zb) ** 2)
    variance = 0.5 / p
    prefactor = weights * (math.pi / p) ** 1.5
    poly = _moment_product(axis_a, axis_b, center, za, zb, variance)
    overlap = np.sum(prefactor * poly)
    raised = sum(_moment_product(axis_a, axis_b, center, za, zb, variance, axis) for axis in range(3))
    kinetic = b * (3 + 2 * int(axis_b >= 0)) * poly - 2.0 * b * b * raised
    h = np.sum(prefactor * kinetic)
    width = p[:, None] + tau2
    for nucleus in nuclei:
        zc = nucleus['xyz'][2]
        new_center = (p[:, None] * center[:, None] + tau2 * zc) / width
        damp = np.exp(-p[:, None] * tau2 / width * (center[:, None] - zc) ** 2)
        poly = _moment_product(axis_a, axis_b, new_center, za, zb, 0.5 / width)
        h -= nucleus['charge'] * np.sum(weights[:, None] * (math.pi / width) ** 1.5 * damp * poly * quad_weights)

    # Hermite derivative coefficients of the Cartesian Gaussian product.
    factors = []
    for axis in range(3):
        da = center - za if axis == 2 else 0.0
        db = center - zb if axis == 2 else 0.0
        if axis_a == axis_b == axis:
            factors.append([da * db + variance, (da + db) * variance, variance ** 2])
        elif axis == axis_a or axis == axis_b:
            factors.append([da if axis == axis_a else db, variance])
        else:
            factors.append([1.0])
    terms = []
    for powers in itertools.product(*(range(len(f)) for f in factors)):
        coeff = weights.copy()
        for axis in range(3):
            coeff *= factors[axis][powers[axis]]
        if np.any(coeff):
            terms.append((powers, coeff))
    return overlap, h, (p, center, terms)


def _boys(x):
    small = x <= 1.0
    u = np.where(small, x, 0.0)
    tail = np.ones_like(u)
    for k in range(22, 0, -1):
        tail = 1.0 + (2.0 * u / (9 + 2 * k)) * tail
    decay = np.exp(-u)
    low = [None] * 5
    low[4] = decay * tail / 9.0
    for n in range(4, 0, -1):
        low[n - 1] = (2.0 * u * low[n] + decay) / (2 * n - 1)
    v = np.where(small, 1.0, x)
    root = np.sqrt(v)
    high = 0.5 * math.sqrt(math.pi) * np.vectorize(math.erf, otypes=[float])(root) / root
    decay = np.exp(-v)
    values = []
    for n in range(5):
        values.append(np.where(small, low[n], high))
        high = ((2 * n + 1) * high - decay) / (2.0 * v)
    return values


def _coulomb(left, right):
    p, zp, left_terms = left
    q, zq, right_terms = right
    p = p[:, None]
    q = q[None, :]
    rho = p * q / (p + q)
    dz = zp[:, None] - zq[None, :]
    radial = [f * (-2.0 * rho) ** n for n, f in enumerate(_boys(rho * dz ** 2))]
    cache = {}

    def derivative(order, n):
        if order == (0, 0, 0):
            return radial[n]
        key = (order, n)
        if key not in cache:
            axis = next(k for k in range(3) if order[k])
            count = order[axis]
            rest = list(order)
            rest[axis] -= 1
            value = dz * derivative(tuple(rest), n + 1) if axis == 2 else 0.0
            if count > 1:
                rest[axis] -= 1
                value = value + (count - 1) * derivative(tuple(rest), n + 1)
            cache[key] = value
        return cache[key]

    contracted = 0.0
    for a, ca in left_terms:
        for b, cb in right_terms:
            order = tuple(i + j for i, j in zip(a, b))
            if order[0] % 2 or order[1] % 2:
                continue
            sign = -1.0 if sum(b) % 2 else 1.0
            contracted = contracted + sign * ca[:, None] * cb[None, :] * derivative(order, 0)
    return float(np.sum(2.0 * math.pi ** 2.5 * contracted / (p * q * np.sqrt(p + q))))


def _integrals(basis, retained, nuclei, nodes):
    n = len(basis)
    pairs = list(itertools.combinations_with_replacement(range(n), 2))
    tau2 = np.tan(np.array(nodes) * (math.pi / 2.0)) ** 2
    quad_weights = math.sqrt(math.pi) * (1.0 + tau2) / len(nodes)
    overlap = np.empty((n, n))
    h = np.empty((n, n))
    products = []
    for i, j in pairs:
        sij, hij, product = _primitive_pair(basis[i], basis[j], nuclei, tau2, quad_weights)
        overlap[i, j] = overlap[j, i] = sij
        h[i, j] = h[j, i] = hij
        products.append(product)
    eig, vec = np.linalg.eigh(overlap)
    transform = ((vec / np.sqrt(eig)) @ vec.T)[:, retained]
    h = transform.T @ h @ transform
    raw = np.empty((n, n, n, n))
    for v, (k, l) in enumerate(pairs):
        for u in range(v + 1):
            i, j = pairs[u]
            value = _coulomb(products[u], products[v])
            for a, b in ((i, j), (j, i)):
                for c, d in ((k, l), (l, k)):
                    raw[a, b, c, d] = raw[c, d, a, b] = value
    eri = np.einsum('ai,bj,ck,dl,abcd->ijkl', transform, transform, transform, transform, raw, optimize=True)
    kept_pairs = list(itertools.combinations_with_replacement(range(len(retained)), 2))
    records = [[i, j, k, l, float(eri[i, j, k, l])] for v, (k, l) in enumerate(kept_pairs) for i, j in kept_pairs[:v + 1]]
    return ((h + h.T) * 0.5).tolist(), records


def generate_data(seed: int, profile: dict) -> dict:
    z = 2 + int(profile['heavy_atom_electrons_outside_helium_core'])
    include_p = int(profile['include_lithium_p_shell'])
    parent_count = 6 if z <= 10 else 10
    retained = [0, 1, 5] if z == 3 and include_p == 0 else list(range(parent_count))
    spatial_count = len(retained)
    n = z + 1 - int(z == 10)
    unpaired = 2 if z == 7 else n % 2
    alpha_count = (n + unpaired) // 2
    occupied = list(range(alpha_count)) + list(range(spatial_count, spatial_count + n - alpha_count))
    if z == 13:
        distance = 1.648
        provenance = 'Specified AlH estimate of 1.648 angstrom.'
    elif z <= 10:
        distance = 1.60 * math.sqrt(3.0 / z)
        provenance = 'Period-two hydride distance estimate from the supplied scaling rule.'
    else:
        distance = 1.89 * (11.0 / z) ** 0.8
        provenance = 'Period-three hydride distance estimate from the supplied scaling rule.'
    bond = distance / 0.529177210903
    nuclei = [{'element': ELEMENTS[z - 3][0], 'charge': z, 'xyz': [0.0, 0.0, 0.0]}, {'element': 'H', 'charge': 1, 'xyz': [0.0, 0.0, bond]}]
    rng = random.Random(seed)
    nodes = [(k + rng.uniform(0.25, 0.75)) / 64.0 for k in range(64)]
    h, eri = _integrals(_basis(z, bond), retained, nuclei, nodes)
    return {
        'molecular_geometry': {'nuclei': nuclei, 'bond_length_bohr': bond, 'provenance': provenance},
        'basis_set': 'STO-6G', 'num_spin_orbitals': 2 * spatial_count,
        'spin_orbitals': [[p, spin] for spin in ['alpha', 'beta'] for p in range(spatial_count)],
        'num_electrons': len(occupied), 'num_alpha_electrons': alpha_count, 'total_spin': unpaired / 2.0,
        'one_body_integrals': h, 'two_body_integrals': eri, 'attraction_quadrature': nodes,
        'equality_tolerance': 1e-7, 'feasibility_witness': {'occupied_spin_orbitals': occupied}
    }


def _blocks(indices, spin, signs):
    sectors = {}
    for item in indices:
        sector = sum(weight * spin[i] for i, weight in zip(item, signs))
        sectors.setdefault(sector, []).append(item)
    return [sectors[key] for key in sorted(sectors, reverse=True)]


def _orientations(item):
    if len(item) == 1:
        return [(item, 1.0)]
    return [(item, 1.0), (item[::-1], -1.0)]


def _image(family, a, b, add):
    expr = {}
    constant = 0.0

    def put(weight, *indices):
        add(expr, indices, weight)

    if family in ('D', 'H'):
        constant = float(family == 'H' and a == b)
        put(1.0 if family == 'D' else -1.0, a[0], b[0])
    elif family in ('P', 'Q'):
        i, j = a
        u, v = b
        put(1.0, i, j, u, v)
        if family == 'Q':
            constant = float(a == b)
            if i == u:
                put(-1.0, j, v)
            if j == v:
                put(-1.0, i, u)
            if i == v:
                put(1.0, j, u)
            if j == u:
                put(1.0, i, v)
    elif family == 'G':
        i, j = a
        u, v = b
        put(1.0, i, v, j, u)
        if i == u:
            put(1.0, v, j)
    elif family == 'T1':
        # On increasing triples, the two alternators reduce to signed minors.
        constant = float(a == b)
        for m, i in enumerate(a):
            left = a[:m] + a[m + 1:]
            for n, u in enumerate(b):
                right = b[:n] + b[n + 1:]
                sign = -1.0 if (m + n) % 2 else 1.0
                if left == right:
                    put(-sign, i, u)
                if i == u:
                    put(sign, *left, *right)
    else:
        i, j, k = a
        u, v, w = b
        if j == v and k == w:
            put(1.0, i, u)
        if i == u:
            put(1.0, v, w, j, k)
        for first, other, left_sign in ((j, k, 1.0), (k, j, -1.0)):
            for match, last, right_sign in ((v, w, 1.0), (w, v, -1.0)):
                if first == match:
                    put(-left_sign * right_sign, i, last, u, other)
    return constant, expr


def build_model(data: dict) -> dict:
    '''Minimize electronic energy in the shared svec coordinates of both RDMs.'''
    orbitals = data['spin_orbitals']
    ids = range(data['num_spin_orbitals'])
    space = [p for p, label in orbitals]
    spin = [1 if label == 'alpha' else -1 for p, label in orbitals]
    pairs = list(itertools.combinations(ids, 2))
    singles = _blocks(((i,) for i in ids), spin, (1,))
    doubles = _blocks(pairs, spin, (1, 1))
    families = [
        ('D', singles), ('H', singles), ('P', doubles), ('Q', doubles),
        ('G', _blocks(itertools.product(ids, repeat=2), spin, (1, -1))),
        ('T1', _blocks(itertools.combinations(ids, 3), spin, (1, 1, 1))),
        ('T2', _blocks(((i, j, k) for i in ids for j, k in pairs), spin, (1, -1, -1)))
    ]
    eri = {(i, j, k, l): x for i, j, k, l, x in data['two_body_integrals']}

    def integral(i, j, k, l):
        if spin[i] != spin[k] or spin[j] != spin[l]:
            return 0.0
        a = tuple(sorted((space[i], space[k])))
        b = tuple(sorted((space[j], space[l])))
        return eri[min(a, b) + max(a, b)]

    coordinates = {}
    scalars = []
    objective = []
    for block in singles + doubles:
        for col, b in enumerate(block):
            for row in range(col + 1):
                a = block[row]
                name = f'y_{len(scalars)}'
                scalars.append({'name': name, 'lower': None, 'upper': None})
                scale = 1.0 if row == col else math.sqrt(2.0)
                for left, sa in _orientations(a):
                    for right, sb in _orientations(b):
                        coord = (name, sa * sb / scale)
                        coordinates[left + right] = coordinates[right + left] = coord
                if len(a) == 1:
                    coeff = data['one_body_integrals'][space[a[0]]][space[b[0]]]
                else:
                    i, j = a
                    k, l = b
                    coeff = integral(i, j, k, l) - integral(i, j, l, k)
                if coeff:
                    objective.append([name, float(scale * coeff)])

    def add(expr, indices, weight):
        coord = coordinates.get(indices)
        if coord is not None:
            name, factor = coord
            expr[name] = expr.get(name, 0.0) + weight * factor

    matrices = []
    rows = []

    def link(label, ref, constant, expr, sign):
        # Each row identifies one entry with constant + sign * expr(y).
        terms = [[ref, 1.0]]
        terms.extend([name, -sign * coeff] for name, coeff in expr.items() if coeff)
        rows.append({'name': label, 'terms': terms, 'lower': constant, 'upper': constant})

    for family, blocks in families:
        for sector, block in enumerate(blocks):
            name = f'{family}_{sector}'
            matrices.append({'name': name, 'size': len(block)})
            for col, b in enumerate(block):
                for row in range(col + 1):
                    constant, expr = _image(family, block[row], b, add)
                    link(f'link_{name}_{row}_{col}', [name, row, col], constant, expr, 1.0)

    eps = data['equality_tolerance']
    n = data['num_electrons']
    na = data['num_alpha_electrons']
    total_spin = data['total_spin']

    def residual(label, expr, target):
        for side, sign in [('plus', 1.0), ('minus', -1.0)]:
            name = f'z_{label}_{side}'
            scalars.append({'name': name, 'lower': 0.0, 'upper': None})
            link(f'slack_{label}_{side}', name, eps - sign * target, expr, sign)

    for block in singles:
        for col, (k,) in enumerate(block):
            for (i,) in block[:col + 1]:
                expr = {}
                add(expr, (i, k), 1.0 - n)
                for j in ids:
                    add(expr, (i, j, k, j), 1.0)
                residual(f'contract_{i}_{k}', expr, 0.0)

    trace, pair_trace, alpha_trace, alpha_pairs, spin_expr = {}, {}, {}, {}, {}
    for i in ids:
        add(trace, (i, i), 1.0)
        if spin[i] == 1:
            add(alpha_trace, (i, i), 1.0)
    for i, j in pairs:
        idx = (i, j, i, j)
        add(pair_trace, idx, 2.0)
        if spin[i] == spin[j] == 1:
            add(alpha_pairs, idx, 2.0)
        add(spin_expr, idx, 2.0 if spin[i] == spin[j] else -2.0)
    alpha = {space[i]: i for i in ids if spin[i] == 1}
    beta = {space[i]: i for i in ids if spin[i] == -1}
    for p, i in alpha.items():
        for q, j in alpha.items():
            add(spin_expr, (i, beta[q], j, beta[p]), -4.0)
    residual('number', trace, n)
    residual('pairs', pair_trace, n * (n - 1))
    residual('alpha', alpha_trace, na)
    residual('alpha_pairs', alpha_pairs, na * (na - 1))
    residual('spin', spin_expr, 4.0 * total_spin * (total_spin + 1.0) - 3.0 * n)
    return {'sense': 'minimize', 'matrices': matrices, 'scalars': scalars, 'objective': {'constant': 0.0, 'terms': objective}, 'constraints': rows}
