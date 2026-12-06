import math
import random


parameter_schema = [
    {'name': 'additional_points_target', 'type': 'integer', 'minimum': 0, 'maximum': 350, 'default': 40, 'role': 'size', 'description': 'Desired number of observations above 50, subject to equal ball populations.'},
    {'name': 'num_clusters', 'type': 'integer', 'minimum': 2, 'maximum': 6, 'default': 2, 'role': 'data', 'description': 'Number of generating balls and target clusters.'},
    {'name': 'dimension', 'type': 'integer', 'minimum': 2, 'maximum': 10, 'default': 6, 'role': 'data', 'description': 'Number of Euclidean coordinates per point.'},
    {'name': 'center_separation', 'type': 'number', 'minimum': 2.0, 'maximum': 4.0, 'default': 2.3, 'role': 'difficulty', 'description': 'Requested minimum distance between centers in length units.'}
]

DATA_FIELDS = {
    'num_points': 'Total count N of observed points, equal to num_clusters times points_per_ball.',
    'num_clusters': 'Count k of generating balls and target number of clusters.',
    'dimension': 'Count m of Euclidean coordinates per point or center.',
    'points': 'points[i][h] is coordinate h of observation i in length units, with zero-based indices and generating ball i // points_per_ball.',
    'squared_distances': 'squared_distances[i][j] is the squared Euclidean distance in squared length units between zero-based observations i and j.',
    'points_per_ball': 'Count n of independent observations drawn from each generating ball.',
    'ball_centers': 'ball_centers[a][h] is coordinate h of generating ball center a in length units, with zero-based indices.',
    'min_center_distance': 'Smallest Euclidean distance between distinct stored ball centers in length units.'
}

SOLUTION_FIELDS = {
    'clustering_matrix': 'X[i][j] is the dimensionless continuous clustering weight for zero-based points i and j. A partition gives reciprocal cluster size within a cluster and zero across clusters. The relaxation also admits fractional matrices.'
}


def _ball_centers(k, m, separation):
    centers = [[0.0] * m for _ in range(k)]
    if k == 2:
        centers[0][0] = -separation / 2.0
        centers[1][0] = separation / 2.0
    elif k <= m:
        for a in range(k):
            centers[a][a] = separation / math.sqrt(2.0)
    else:
        radius = separation / (2.0 * math.sin(math.pi / k))
        for a in range(k):
            angle = 2.0 * math.pi * a / k
            centers[a][0] = radius * math.cos(angle)
            centers[a][1] = radius * math.sin(angle)
    return centers


def _sample_point(rng, center):
    m = len(center)
    direction = [rng.gauss(0.0, 1.0) for _ in range(m)]
    norm = math.sqrt(sum(x * x for x in direction))
    if norm == 0.0:
        direction = [1.0] + [0.0] * (m - 1)
        norm = 1.0
    radius = rng.random() ** (1.0 / m)
    return [c + radius * (x / norm) for c, x in zip(center, direction)]


def _squared_distance(p, q):
    return sum((x - y) ** 2 for x, y in zip(p, q))


def generate_data(seed: int, profile: dict) -> dict:
    rng = random.Random(seed)
    k = int(profile['num_clusters'])
    m = int(profile['dimension'])
    target = 50 + int(profile['additional_points_target'])
    separation = float(profile['center_separation'])
    # Ascending counts make the smaller admissible total win a tie.
    counts = range((50 + k - 1) // k, 400 // k + 1)
    n = min(counts, key=lambda count: abs(k * count - target))
    total = k * n
    centers = _ball_centers(k, m, separation)
    min_distance = math.sqrt(min(_squared_distance(centers[a], centers[b])
                                 for a in range(k) for b in range(a + 1, k)))
    points = [_sample_point(rng, center) for center in centers for _ in range(n)]
    distances = [[0.0] * total for _ in range(total)]
    for i in range(total):
        for j in range(i + 1, total):
            distances[i][j] = distances[j][i] = _squared_distance(points[i], points[j])
    return {
        'num_points': total, 'num_clusters': k, 'dimension': m,
        'points': points, 'squared_distances': distances, 'points_per_ball': n,
        'ball_centers': centers, 'min_center_distance': min_distance
    }


def build_model(data: dict) -> dict:
    total = data['num_points']
    k = float(data['num_clusters'])
    distances = data['squared_distances']
    diagonal = [[['X', i, i], 1.0] for i in range(total)]
    constraints = [{'name': 'trace', 'terms': diagonal, 'lower': k, 'upper': k}]
    objective_terms = []
    for i in range(total):
        row = [[['X', min(i, j), max(i, j)], 1.0] for j in range(total)]
        constraints.append({'name': f'row_{i}', 'terms': row, 'lower': 1.0, 'upper': 1.0})
        for j in range(i, total):
            entry = ['X', i, j]
            constraints.append({'name': f'nonneg_{i}_{j}', 'terms': [[entry, 1.0]],
                                'lower': 0.0, 'upper': None})
            if i < j:
                objective_terms.append([entry, 2.0 * distances[i][j]])
    return {
        'sense': 'minimize', 'matrices': [{'name': 'X', 'size': total}], 'scalars': [],
        'objective': {'constant': 0.0, 'terms': objective_terms}, 'constraints': constraints
    }
