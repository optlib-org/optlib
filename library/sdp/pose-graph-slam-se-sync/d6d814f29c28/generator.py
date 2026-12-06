import bisect
import math
import random
import numpy as np


parameter_schema = [
    {'name': 's', 'type': 'integer', 'default': 6, 'minimum': 3, 'maximum': 7, 'role': 'size', 'description': 'Number of poses along each lattice axis.'},
    {'name': 'p_LC', 'type': 'number', 'default': 0.1, 'minimum': 0.0, 'maximum': 1.0, 'role': 'difficulty', 'description': 'Observation probability for each nonsequential lattice neighbor pair.'},
    {'name': 'kappa', 'type': 'number', 'default': 16.67, 'minimum': 0.5, 'maximum': 64.0, 'role': 'difficulty', 'description': 'Dimensionless isotropic rotation concentration on each edge.'},
    {'name': 'tau', 'type': 'number', 'default': 75.0, 'minimum': 1.0, 'maximum': 300.0, 'role': 'difficulty', 'description': 'Translation precision on each edge in inverse square meters.'}
]

DATA_FIELDS = {
    'dimension': 'Spatial dimension of each pose, equal to three, dimensionless.',
    'pose_count': 'Number of pose vertices, numbered from 1 in traversal order.',
    'measurement_count': 'Number of observed relative transforms, one per oriented edge.',
    'measurement_edges': 'Row e contains the 1-based tail and head pose IDs of observation e, in that order.',
    'relative_rotations': 'Entry [e][a][b] is row a, column b of the dimensionless observed rotation from head coordinates to tail coordinates on edge e.',
    'relative_translations': 'Entry [e][a] is coordinate a of the observed tail-to-head displacement on edge e, in meters in the tail frame.',
    'rotation_concentrations': 'Entry [e] is the dimensionless positive isotropic Langevin concentration and rotation residual weight on edge e.',
    'translation_precisions': 'Entry [e] is the positive Gaussian precision and translation residual weight on edge e, in inverse square meters.',
    'latent_positions': 'Entry [i-1][a] is world coordinate a of the simulated position of pose i, in meters.',
    'latent_rotations': 'Entry [i-1][a][b] is world coordinate a of body axis b of simulated pose i, dimensionless.'
}

SOLUTION_FIELDS = {
    'rotation_gram_matrix': 'Z is the dimensionless symmetric rotation Gram matrix. Its block (i,j) represents the relaxed value of R_i transpose times R_j, with three consecutive body coordinates per pose in traversal order.'
}


def _angle_mass(left, right, kappa):
    def density(angle):
        u = math.sin(0.5 * angle) ** 2
        return u * math.exp(-4.0 * kappa * u)

    middle = 0.5 * (left + right)
    return (right - left) * (density(left) + 4.0 * density(middle) + density(right)) / 6.0


def _angle_table(kappa):
    step = math.pi / 2048
    mass = [0.0]
    for i in range(2048):
        mass.append(mass[-1] + _angle_mass(i * step, (i + 1) * step, kappa))
    return step, mass


def _rotation_noise(rng, kappa, step, mass):
    target = rng.random() * mass[-1]
    cell = bisect.bisect_left(mass, target, lo=1) - 1
    start = cell * step
    low, high = start, (cell + 1) * step
    local_mass = target - mass[cell]
    for _ in range(32):
        middle = 0.5 * (low + high)
        if _angle_mass(start, middle, kappa) < local_mass:
            low = middle
        else:
            high = middle
    angle = 0.5 * (low + high)
    z = rng.uniform(-1.0, 1.0)
    azimuth = math.tau * rng.random()
    radius = math.sqrt((1.0 - z) * (1.0 + z))
    x, y = radius * math.cos(azimuth), radius * math.sin(azimuth)
    skew = np.array([[0.0, -z, y], [z, 0.0, -x], [-y, x, 0.0]])
    return np.eye(3) + math.sin(angle) * skew + (2.0 * math.sin(angle / 2.0) ** 2) * (skew @ skew)


def generate_data(seed: int, profile: dict) -> dict:
    rng = random.Random(seed)
    s = int(profile['s'])
    probability = float(profile['p_LC'])
    kappa = float(profile['kappa'])
    tau = float(profile['tau'])
    layer = [[x if y % 2 == 0 else s - 1 - x, y] for y in range(s) for x in range(s)]
    positions = [[x, y, z] for z in range(s) for x, y in (layer if z % 2 == 0 else reversed(layer))]
    n = len(positions)
    headings = np.diff(positions, axis=0).tolist()
    headings.append(headings[-1])
    frames = []
    site_ids = [0] * n
    for i, (position, heading) in enumerate(zip(positions, headings)):
        x, y, z = position
        site_ids[x + s * (y + s * z)] = i + 1
        up = [0, 1, 0] if heading[2] else [0, 0, 1]
        lateral = np.cross(up, heading)
        frames.append(np.column_stack((heading, lateral, np.cross(heading, lateral))).tolist())

    edges = []
    for i, position in enumerate(positions, 1):
        x, y, z = position
        site = x + s * (y + s * z)
        for coordinate, stride in zip(position, [1, s, s * s]):
            if coordinate + 1 < s:
                j = site_ids[site + stride]
                if abs(i - j) == 1 or rng.random() < probability:
                    edges.append([min(i, j), max(i, j)])

    step, mass = _angle_table(kappa)
    sigma = 1.0 / math.sqrt(tau)
    translations, rotations = [], []
    for tail, head in edges:
        i, j = tail - 1, head - 1
        world_to_tail = np.asarray(frames[i]).T
        displacement = np.subtract(positions[j], positions[i])
        noise = [rng.gauss(0.0, sigma) for _ in range(3)]
        translations.append((world_to_tail @ displacement + noise).tolist())
        true_rotation = world_to_tail @ frames[j]
        rotations.append((true_rotation @ _rotation_noise(rng, kappa, step, mass)).tolist())
    m = len(edges)
    return {'dimension': 3, 'pose_count': n, 'measurement_count': m,
            'measurement_edges': edges, 'relative_rotations': rotations,
            'relative_translations': translations, 'rotation_concentrations': [kappa] * m,
            'translation_precisions': [tau] * m, 'latent_positions': positions, 'latent_rotations': frames}


def build_model(data: dict) -> dict:
    d, n = data['dimension'], data['pose_count']
    order = d * n
    identity = np.eye(d)
    Q = np.zeros((order, order))
    has_cycles = data['measurement_count'] > n - 1
    if has_cycles:
        H = np.zeros((n, n))
        B = np.zeros((n, order))
    for e, (tail, head) in enumerate(data['measurement_edges']):
        i, j = tail - 1, head - 1
        si = slice(d * i, d * (i + 1))
        sj = slice(d * j, d * (j + 1))
        kappa = data['rotation_concentrations'][e]
        weighted_rotation = kappa * np.asarray(data['relative_rotations'][e])
        Q[si, si] += kappa * identity
        Q[sj, sj] += kappa * identity
        Q[si, sj] -= weighted_rotation
        Q[sj, si] -= weighted_rotation.T
        if has_cycles:
            tau = data['translation_precisions'][e]
            t = np.asarray(data['relative_translations'][e])
            H[i, i] += tau
            H[j, j] += tau
            H[i, j] -= tau
            H[j, i] -= tau
            B[i, si] += tau * t
            B[j, si] -= tau * t
            Q[si, si] += tau * np.outer(t, t)
    if has_cycles:
        reduced_B = B[:-1]
        Q -= reduced_B.T @ np.linalg.solve(H[:-1, :-1], reduced_B)
    Q = 0.5 * (Q + Q.T)
    terms = []
    for a in range(order):
        for b in range(a, order):
            value = float(Q[a, b])
            if value != 0.0:
                terms.append([['Z', a, b], value if a == b else 2.0 * value])

    constraints = []
    for i in range(n):
        for a in range(d):
            for b in range(a, d):
                value = float(a == b)
                constraints.append({'name': f'id_{i + 1}_{a}_{b}',
                                    'terms': [[['Z', d * i + a, d * i + b], 1.0]],
                                    'lower': value, 'upper': value})
    return {'sense': 'minimize', 'matrices': [{'name': 'Z', 'size': order}], 'scalars': [],
            'objective': {'constant': 0.0, 'terms': terms}, 'constraints': constraints}
