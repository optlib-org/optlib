"""Planar sensor localization with a full PSD lift and one surplus per reading."""

import math
import random


parameter_schema = [
    {'name': 'num_sensors', 'type': 'integer', 'role': 'size', 'default': 320, 'minimum': 32, 'maximum': 7840, 'description': 'Number of unknown planar sensors.'},
    {'name': 'num_anchors', 'type': 'integer', 'role': 'size', 'default': 7, 'minimum': 3, 'maximum': 160, 'description': 'Number of known planar anchors.'},
    {'name': 'radio_range', 'type': 'number', 'role': 'difficulty', 'default': 0.1, 'minimum': 0.05, 'maximum': 0.2, 'description': 'Radio eligibility radius in length units.'},
    {'name': 'noise_factor', 'type': 'number', 'role': 'data', 'default': 0.1, 'minimum': 0.0, 'maximum': 0.2, 'description': 'Standard deviation of relative distance error.'},
    {'name': 'max_sensor_degree', 'type': 'integer', 'role': 'difficulty', 'default': 12, 'minimum': 5, 'maximum': 16, 'description': 'Total measurement capacity of each sensor.'},
    {'name': 'max_anchor_edges_per_sensor', 'type': 'integer', 'role': 'difficulty', 'default': 2, 'minimum': 1, 'maximum': 2, 'description': 'Anchor measurement capacity of each sensor.'}
]

DATA_FIELDS = {
    'num_sensors': 'Count n of unknown sensors with labels 1 through n.',
    'num_anchors': 'Count m of known anchors with separate labels 1 through m.',
    'anchor_positions': 'Known coordinates in length units, indexed by axis (0 for x, 1 for y) then anchor label minus one.',
    'true_sensor_positions': 'Generator-only true coordinates in length units, indexed by axis (0 for x, 1 for y) then sensor label minus one.',
    'sensor_pairs': 'Measured sensor links indexed by edge then endpoint, with increasing one-based sensor labels in each row.',
    'sensor_anchor_pairs': 'Measured anchor links indexed by edge then endpoint, with one-based sensor label first and one-based anchor label second.',
    'sensor_pair_squared_distances': 'Measured squared lengths in squared length units, indexed by sensor_pairs row.',
    'sensor_anchor_squared_distances': 'Measured squared lengths in squared length units, indexed by sensor_anchor_pairs row.',
    'radio_range': 'Generator-only strict upper threshold on true separation in length units.',
    'noise_factor': 'Generator-only dimensionless standard deviation of the multiplicative distance error.',
    'max_sensor_degree': 'Generator-only maximum count of retained measurements incident to each sensor across both link types.',
    'max_anchor_edges_per_sensor': 'Generator-only maximum count of retained anchor measurements incident to each sensor.'
}

SOLUTION_FIELDS = {
    'lifted_matrix': 'Z is the symmetric PSD lift of order n+2. Its leading block is Y in squared length units. Z[n+c][j-1] is coordinate c of sensor j in length units. The trailing block is the dimensionless planar identity.',
    'sensor_pair_surpluses': 'u_t is the nonnegative surplus in squared length units for zero-based row t of sensor_pairs.',
    'sensor_anchor_surpluses': 'v_t is the nonnegative surplus in squared length units for zero-based row t of sensor_anchor_pairs.'
}


def _squared_distance(left, i, right, j):
    dx = left[0][i] - right[0][j]
    dy = left[1][i] - right[1][j]
    return dx * dx + dy * dy


def _measure(pairs, sensors, other, noise, rng):
    """Apply the task's estimated Gaussian relative error to length before squaring."""
    readings = []
    for i, j in pairs:
        squared = _squared_distance(sensors, i - 1, other, j - 1)
        factor = 1.0 + noise * rng.gauss(0.0, 1.0)
        readings.append(squared * (factor * factor))
    return readings


def generate_data(seed: int, profile: dict) -> dict:
    """Draw a synthetic uniform square deployment with the first m points as anchors."""
    rng = random.Random(seed)
    n = int(profile['num_sensors'])
    m = int(profile['num_anchors'])
    radius = float(profile['radio_range'])
    noise = float(profile['noise_factor'])
    degree = int(profile['max_sensor_degree'])
    anchor_cap = int(profile['max_anchor_edges_per_sensor'])
    points = [[rng.uniform(-0.5, 0.5) for _ in range(m + n)] for _ in range(2)]
    anchors = [axis[:m] for axis in points]
    sensors = [axis[m:] for axis in points]

    width = math.floor(1.0 / radius) + 1
    cells = [[] for _ in range(width * width)]
    radius_squared = radius * radius
    slots = [degree] * n
    candidates = []
    anchor_pairs = []
    for j in range(m + n):
        col = math.floor((points[0][j] + 0.5) / radius)
        row = math.floor((points[1][j] + 0.5) / radius)
        if j >= m:
            sensor = j - m
            nearby_anchors = []
            for y in range(max(0, row - 1), min(width, row + 2)):
                for x in range(max(0, col - 1), min(width, col + 2)):
                    for i in cells[y * width + x]:
                        if _squared_distance(points, i, points, j) < radius_squared:
                            if i < m:
                                nearby_anchors.append(i)
                            else:
                                candidates.append((i - m) * n + sensor)
            # The synthetic retention policy samples anchors first and keeps 80 percent in expectation.
            selected = rng.sample(nearby_anchors, min(anchor_cap, len(nearby_anchors)))
            for anchor in selected:
                if rng.random() < 0.8:
                    anchor_pairs.append([sensor + 1, anchor + 1])
                    slots[sensor] -= 1
        cells[row * width + col].append(j)

    # Random priority allocates the remaining slots among eligible sensor pairs.
    rng.shuffle(candidates)
    sensor_pairs = []
    for pair in candidates:
        i, j = divmod(pair, n)
        if slots[i] > 0 and slots[j] > 0:
            sensor_pairs.append([i + 1, j + 1])
            slots[i] -= 1
            slots[j] -= 1
    sensor_pairs.sort()
    anchor_pairs.sort()
    return {
        'num_sensors': n, 'num_anchors': m,
        'anchor_positions': anchors, 'true_sensor_positions': sensors,
        'sensor_pairs': sensor_pairs, 'sensor_anchor_pairs': anchor_pairs,
        'sensor_pair_squared_distances': _measure(sensor_pairs, sensors, sensors, noise, rng),
        'sensor_anchor_squared_distances': _measure(anchor_pairs, sensors, anchors, noise, rng),
        'radio_range': radius, 'noise_factor': noise,
        'max_sensor_degree': degree, 'max_anchor_edges_per_sensor': anchor_cap
    }


def _entry(i, j, coefficient):
    return [['Z', i, j], coefficient]


def _equality(name, terms, rhs):
    return {'name': name, 'terms': terms, 'lower': rhs, 'upper': rhs}


def build_model(data: dict) -> dict:
    """For feasibility, take X at the true positions and Y = X^T X + lambda I.

    Set lambda to the largest measured squared length, or zero for an empty graph.
    The lift increases true squared lengths by twice lambda on sensor pairs and
    by lambda on anchor links, admitting a nonnegative surplus on every reading.
    """
    n = data['num_sensors']
    anchors = data['anchor_positions']
    rows = []
    scalars = []
    objective = []
    for c in range(2):
        for d in range(c, 2):
            rows.append(_equality(f'id_{c}_{d}', [_entry(n + c, n + d, 1.0)], float(c == d)))

    def add_reading(name, surplus, terms, rhs):
        scalars.append({'name': surplus, 'lower': 0.0, 'upper': None})
        objective.append([surplus, 1.0])
        terms.append([surplus, -1.0])
        rows.append(_equality(name, terms, rhs))

    for t, (i, j) in enumerate(data['sensor_pairs']):
        p, q = i - 1, j - 1
        terms = [_entry(p, p, 1.0), _entry(q, q, 1.0), _entry(p, q, -2.0)]
        add_reading(f'ss_{t}_{i}_{j}', f'u_{t}', terms, float(data['sensor_pair_squared_distances'][t]))
    for t, (j, k) in enumerate(data['sensor_anchor_pairs']):
        q = j - 1
        ax, ay = anchors[0][k - 1], anchors[1][k - 1]
        terms = [_entry(q, q, 1.0), _entry(q, n, -2.0 * ax), _entry(q, n + 1, -2.0 * ay)]
        rhs = float(data['sensor_anchor_squared_distances'][t]) - (ax * ax + ay * ay)
        add_reading(f'sa_{t}_{j}_{k}', f'v_{t}', terms, rhs)
    return {
        'sense': 'minimize', 'matrices': [{'name': 'Z', 'size': n + 2}],
        'scalars': scalars, 'objective': {'constant': 0.0, 'terms': objective},
        'constraints': rows
    }
