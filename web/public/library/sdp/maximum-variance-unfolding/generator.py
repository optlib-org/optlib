import itertools
import math
import random
import numpy as np


parameter_schema = [
    {'name': 'num_points', 'type': 'integer', 'default': 400, 'minimum': 128, 'maximum': 3200, 'role': 'size', 'description': 'Number of points on the Swiss roll.'},
    {'name': 'num_neighbors', 'type': 'integer', 'default': 4, 'minimum': 4, 'maximum': 8, 'role': 'difficulty', 'description': 'Number of other points selected at each clique center.'}
]

DATA_FIELDS = {
    'num_points': 'Number of input points and order of the embedding Gram matrix, measured as a count.',
    'input_dimension': 'Number of Euclidean coordinates per input point, measured as a count.',
    'points': 'points[i][a] is centered coordinate a of point i in length units. Coordinates 0 through 2 are spatial and 3 through 7 are noise.',
    'num_neighbors': 'Number of nearest other points selected per center, measured as a count.',
    'edge_pairs': 'edge_pairs[e] is the zero-based pair [i,j] with i < j for edge e in the union of neighborhood cliques, ordered lexicographically.',
    'edge_squared_distances': 'edge_squared_distances[e] is the squared Euclidean distance between the endpoints of edge_pairs[e], in squared length units.'
}

SOLUTION_FIELDS = {
    'gram_matrix': 'K[i,j] is the inner product of embedded points i and j in squared length units. K is a real symmetric positive semidefinite matrix of order num_points.'
}


def _noise(rng):
    u = (rng.getrandbits(32) + 0.5) / 4294967296.0
    v = (rng.getrandbits(32) + 0.5) / 4294967296.0
    return 0.01 * math.sqrt(-2.0 * math.log(u)) * math.cos(math.tau * v)


def _spatial(t, height):
    return [t * math.cos(t), height, t * math.sin(t)]


def _center(rows):
    means = [math.fsum(column) / len(rows) for column in zip(*rows)]
    return [[value - mean for value, mean in zip(row, means)] for row in rows]


def _neighborhood(points, k):
    coords = np.asarray(points, dtype=float)
    upper = [set() for _ in points]
    for i, point in enumerate(coords):
        delta = coords - point
        squared = np.sum(delta * delta, axis=1)
        squared[i] = math.inf
        # Stable sorting retains increasing point index for equal distances.
        nearest = np.argsort(squared, kind='mergesort')[:k].tolist()
        for a, b in itertools.combinations(sorted([i] + nearest), 2):
            upper[a].add(b)
    pairs = [[i, j] for i, row in enumerate(upper) for j in sorted(row)]
    endpoints = np.asarray(pairs, dtype=int)
    delta = coords[endpoints[:, 0]] - coords[endpoints[:, 1]]
    distances = np.sum(delta * delta, axis=1).tolist()
    return pairs, distances


def _connected(n, pairs):
    adjacent = [[] for _ in range(n)]
    for i, j in pairs:
        adjacent[i].append(j)
        adjacent[j].append(i)
    seen = {0}
    stack = [0]
    while stack:
        for j in adjacent[stack.pop()]:
            if j not in seen:
                seen.add(j)
                stack.append(j)
    return len(seen) == n


def _arc(t):
    return 0.5 * (t * math.hypot(1.0, t) + math.asinh(t))


def _grid(raw, start, end):
    n = len(raw)
    origin = _arc(start)
    length = _arc(end) - origin
    rows = round(math.sqrt(22.0 * n / length))
    columns = (n + rows - 1) // rows
    angles = [start]
    for column in range(1, columns - 1):
        target = origin + length * column / (columns - 1)
        low, high = start, end
        for _ in range(54):
            mid = (low + high) * 0.5
            if _arc(mid) < target:
                low = mid
            else:
                high = mid
        angles.append((low + high) * 0.5)
    angles.append(end)
    points = []
    for i, point in enumerate(raw):
        row, column = divmod(i, columns)
        height = 22.0 * row / (rows - 1)
        points.append(_spatial(angles[column], height) + point[3:])
    return points


def generate_data(seed: int, profile: dict) -> dict:
    n = int(profile['num_points'])
    k = int(profile['num_neighbors'])
    rng = random.Random(seed)
    start, end = 1.5 * math.pi, 4.5 * math.pi
    raw = []
    for _ in range(n):
        t = rng.uniform(start, end)
        height = rng.uniform(0.0, 22.0)
        raw.append(_spatial(t, height) + [_noise(rng) for _ in range(5)])
    points = _center(raw)
    pairs, distances = _neighborhood(points, k)
    if not _connected(n, pairs):
        points = _center(_grid(raw, start, end))
        pairs, distances = _neighborhood(points, k)
    return {'num_points': n, 'input_dimension': 8, 'points': points,
            'num_neighbors': k, 'edge_pairs': pairs, 'edge_squared_distances': distances}


def build_model(data: dict) -> dict:
    n = data['num_points']
    pairs, distances = _neighborhood(data['points'], data['num_neighbors'])
    if pairs != data['edge_pairs'] or distances != data['edge_squared_distances']:
        raise ValueError('Stored neighborhood edges or distances disagree with the point cloud.')
    center = [[['K', i, j], 1.0 if i == j else 2.0]
              for i in range(n) for j in range(i, n)]
    constraints = [{'name': 'center', 'terms': center, 'lower': 0.0, 'upper': 0.0}]
    for (i, j), squared in zip(pairs, distances):
        terms = [[['K', i, i], 1.0], [['K', i, j], -2.0], [['K', j, j], 1.0]]
        constraints.append({'name': f'dist_{i}_{j}', 'terms': terms,
                            'lower': squared, 'upper': squared})
    trace = [[['K', i, i], 1.0] for i in range(n)]
    return {'sense': 'maximize', 'matrices': [{'name': 'K', 'size': n}], 'scalars': [],
            'objective': {'constant': 0.0, 'terms': trace}, 'constraints': constraints}
