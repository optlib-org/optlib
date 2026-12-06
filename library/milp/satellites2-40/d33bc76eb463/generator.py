import math
import random
from itertools import combinations

import numpy as np
from pyscipopt import Model, quicksum


parameter_schema = [
    {'name': 'mission_count', 'type': 'integer', 'default': 160, 'minimum': 4, 'maximum': 1280, 'role': 'size', 'description': 'Number of point-target requests.'},
    {'name': 'usage_fraction', 'type': 'number', 'default': 0.28, 'minimum': 0.05, 'maximum': 1.0, 'role': 'difficulty', 'description': 'Fraction of eligible imaging demand available on each resource, subject to room for its longest eligible observation.'}
]

DATA_FIELDS = {
    'num_missions': 'Number of point-target requests, indexed by i starting at zero.',
    'num_satellites': 'Number of spacecraft, indexed by s in HJ-1A, HJ-1B, HJ-1C order.',
    'num_resources': 'Number of independently scheduled instruments or modes, indexed by j starting at zero.',
    'missions': 'Unique request identifier for each mission i.',
    'satellite_instruments': 'Entry j is [zero-based host satellite index, instrument or operating mode name].',
    'mission_imaging_types': 'Requested imaging type for each mission i.',
    'resource_imaging_types': 'List of supported imaging types for each resource j.',
    'target_locations': 'Entry i is the target [latitude, longitude] in degrees north and east.',
    'scheduling_start': 'UTC epoch at elapsed time zero, in ISO 8601 format.',
    'scheduling_horizon': 'Length of the shared scheduling period in seconds.',
    'earliest_observation_times': 'Earliest observation start in elapsed seconds for each mission i.',
    'latest_observation_times': 'Latest observation completion in elapsed seconds for each mission i.',
    'observation_durations': 'Required uninterrupted imaging duration in seconds for each mission i.',
    'mission_weights': 'Positive unitless completion reward for each mission i.',
    'visible_time_windows': 'Entry [i][j][k] is [opening, closing] in elapsed seconds for chronological access k of mission i on resource j. An empty list denotes no access.',
    'maximum_usage_times': 'Total imaging time available over the horizon, in seconds for each resource j.',
    'maximum_swing_angles': 'Maximum absolute swing angle in radians for each resource j.',
    'swing_rates': 'Swing adjustment speed in radians per second for each resource j.',
    'rotation_rates': 'Rotation adjustment speed in radians per second for each resource j.',
    'stabilization_times': 'Settling time after a pointing adjustment, in seconds for each resource j.',
    'orbit_altitudes': 'Circular orbit altitude in kilometres above the spherical Earth for each satellite s.',
    'orbits_per_day': 'Orbital revolutions per 86400 seconds for each satellite s.',
    'orbit_elements': 'Entry s is [inclination, Earth-fixed ascending-node longitude at epoch, argument of latitude at epoch], all in radians.',
    'cluster_centers': 'Entry c is the sampled inland cluster center [latitude, longitude] in degrees north and east, in regional anchor order.'
}

SOLUTION_FIELDS = {
    'window_selected': 'Binary entry [i][j][k] selects raw visible window k on resource j for mission i. Ineligible entries are zero.',
    'observation_start_times': 'Map from the decimal index string of each selected mission to its continuous start in elapsed seconds.'
}


def _track(elements, revolutions, horizon):
    inclination, node0, argument0 = elements
    days = np.arange(0, horizon + 1, 60, dtype=float) / 86400.0
    node = node0 - math.tau * days
    argument = argument0 + math.tau * revolutions * days
    x = np.cos(argument)
    y = math.cos(inclination) * np.sin(argument)
    z = math.sin(inclination) * np.sin(argument)
    knots = np.column_stack((np.cos(node)*x - np.sin(node)*y, np.sin(node)*x + np.cos(node)*y, z))
    base, end = knots[:-1], knots[1:]
    cosine = np.clip(np.einsum('ij,ij->i', base, end), -1.0, 1.0)
    length = np.arccos(cosine)
    tangent = (end - cosine[:, None]*base) / np.sin(length)[:, None]
    return base, tangent, length


def _access(track, target, threshold):
    base, tangent, length = track
    a = np.einsum('ij,j->i', base, target)
    b = np.einsum('ij,j->i', tangent, target)
    amplitude = np.hypot(a, b)
    windows = []
    # At arc angle u, the visibility test is a*cos(u) + b*sin(u) >= threshold.
    # Each arc and footprint radius is below pi/2, so only the principal phase can intersect.
    for index in np.flatnonzero(amplitude >= threshold):
        p = int(index)
        phase = math.atan2(b[p], a[p])
        half_width = math.acos(min(1.0, threshold / float(amplitude[p])))
        angle = float(length[p])
        left = max(0.0, phase - half_width)
        right = min(angle, phase + half_width)
        if left < right:
            opening = 60.0 * (p + left / angle)
            closing = 60.0 * (p + right / angle)
            if windows and opening <= windows[-1][1]:
                windows[-1][1] = closing
            else:
                windows.append([opening, closing])
    return windows


def _options(data):
    options = []
    horizon = data['scheduling_horizon']
    for i, raw in enumerate(data['visible_time_windows']):
        row = []
        for j, windows in enumerate(raw):
            choices = []
            if data['mission_imaging_types'][i] in data['resource_imaging_types'][j]:
                for k, (opening, closing) in enumerate(windows):
                    lower = max(0, data['earliest_observation_times'][i], opening)
                    upper = min(horizon, data['latest_observation_times'][i], closing) - data['observation_durations'][i]
                    if lower <= upper:
                        choices.append([k, lower, upper])
            row.append(choices)
        options.append(row)
    return options


def _empty_selection(data):
    return [[[0] * len(windows) for windows in row] for row in data['visible_time_windows']]


def generate_data(seed: int, profile: dict) -> dict:
    rng = random.Random(seed)
    n = int(profile['mission_count'])
    fraction = float(profile['usage_fraction'])
    horizon = 172800
    crossing = 600
    witness_start = crossing - 5
    anchors = [[39, -99], [-14, -52], [24, 13], [40, -4], [-24, 134], [46, 104], [-78, 90]]
    centers = [[v + rng.uniform(-0.15, 0.15) for v in anchor] for anchor in anchors]
    locations = []
    for i in range(n):
        center = centers[0] if i < 2 else rng.choice(centers)
        locations.append([v + rng.uniform(-0.12, 0.12) for v in center])
    types = ['visible', 'multispectral', 'infrared', 'SAR']
    requests = ['visible', 'visible'] + rng.choices(types, weights=[50, 15, 15, 20], k=n-2)
    instruments = [[0, 'CCD scanner'], [0, 'Hyperspectral imager'], [1, 'CCD scanner'], [1, 'Infrared scanner'], [2, 'S-band SAR mode 1'], [2, 'S-band SAR mode 2']]
    supported = [[types[p]] for p in [0, 1, 0, 2, 3, 3]]
    durations = [rng.randint(3, 10) for i in range(n)]
    weights = [rng.randint(1, 10) for i in range(n)]
    swings = [math.radians(rng.uniform(40, 48)) for j in instruments]
    swing_rates = [math.radians(rng.uniform(2, 4)) for j in instruments]
    rotation_rates = [math.radians(rng.uniform(4, 8)) for j in instruments]
    settling = [rng.uniform(2, 5) for j in instruments]
    altitudes = [650, 650, 500]
    revolutions = [14.737, 14.737, 15.22]
    inclination = math.radians(98)
    lat, lon = map(math.radians, centers[0])
    argument = math.asin(math.sin(lat) / math.sin(inclination))
    node = lon - math.atan2(math.cos(inclination)*math.sin(argument), math.cos(argument))
    advance = math.tau * crossing / 86400
    elements = [[inclination, (node + advance) % math.tau, (argument - advance*revolutions[0]) % math.tau]]
    for s in range(1, len(altitudes)):
        elements.append([inclination, rng.uniform(0, math.tau), rng.uniform(0, math.tau)])
    tracks = [_track(element, rate, horizon) for element, rate in zip(elements, revolutions)]
    thresholds = []
    for j, (s, _) in enumerate(instruments):
        radius = math.asin((1 + altitudes[s]/6371.0)*math.sin(swings[j])) - swings[j]
        thresholds.append(math.cos(radius))
    windows = []
    for i, location in enumerate(locations):
        lat, lon = map(math.radians, location)
        target = [math.cos(lat)*math.cos(lon), math.cos(lat)*math.sin(lon), math.sin(lat)]
        windows.append([_access(tracks[s], target, thresholds[j]) if requests[i] in supported[j] else [] for j, (s, _) in enumerate(instruments)])
    data = {
        'num_missions': n, 'num_satellites': len(altitudes), 'num_resources': len(instruments),
        'missions': [f'M{i}' for i in range(n)], 'satellite_instruments': instruments,
        'mission_imaging_types': requests, 'resource_imaging_types': supported,
        'target_locations': locations, 'cluster_centers': centers,
        'scheduling_start': '2016-06-01T06:00:00Z', 'scheduling_horizon': horizon,
        'earliest_observation_times': [0]*n, 'latest_observation_times': [horizon]*n,
        'observation_durations': durations, 'mission_weights': weights, 'visible_time_windows': windows,
        'maximum_swing_angles': swings, 'swing_rates': swing_rates, 'rotation_rates': rotation_rates,
        'stabilization_times': settling, 'orbit_altitudes': altitudes, 'orbits_per_day': revolutions,
        'orbit_elements': elements
    }
    options = _options(data)
    budgets = []
    for j in range(len(instruments)):
        demand = [durations[i] for i in range(n) if options[i][j]]
        budgets.append(max(max(demand, default=0), math.floor(fraction*sum(demand))))
    data['maximum_usage_times'] = budgets
    selected = _empty_selection(data)
    k = next(k for k, lower, upper in options[0][0] if lower <= witness_start <= upper)
    selected[0][0][k] = 1
    witness = {'window_selected': selected, 'observation_start_times': {'0': witness_start}}
    data['feasibility_witness'] = model_from_solution(data, witness)
    return data


def build_model(data: dict) -> Model:
    model = Model('satellites')
    options = _options(data)
    horizon = data['scheduling_horizon']
    durations = data['observation_durations']
    assigned = [[] for j in range(data['num_resources'])]
    starts = []
    reward = []
    for i, row in enumerate(options):
        start = model.addVar(name=f't_{i}', vtype='C', lb=0, ub=horizon if any(row) else 0)
        starts.append(start)
        choices, openings, closings = [], [], []
        for j, eligible in enumerate(row):
            local = []
            for k, lower, upper in eligible:
                x = model.addVar(name=f'x_{i}_{j}_{k}', vtype='B', lb=0, ub=1)
                local.append(x)
                openings.append(lower*x)
                closings.append(upper*x)
                reward.append(data['mission_weights'][i]*x)
            if local:
                assigned[j].append((i, quicksum(local)))
                choices.extend(local)
        if choices:
            model.addCons(quicksum(choices) <= 1, name=f'selection_{i}')
            model.addCons(start >= quicksum(openings), name=f'opening_{i}')
            model.addCons(start <= quicksum(closings), name=f'closing_{i}')
    for j, users in enumerate(assigned):
        usage = [durations[i]*a for i, a in users]
        if usage:
            model.addCons(quicksum(usage) <= data['maximum_usage_times'][j], name=f'usage_{j}')
        gap = 2*data['maximum_swing_angles'][j]/data['swing_rates'][j] + math.pi/data['rotation_rates'][j] + data['stabilization_times'][j]
        for (i, ai), (h, ah) in combinations(users, 2):
            suffix = f'{i}_{h}_{j}'
            y = model.addVar(name=f'y_{suffix}', vtype='B', lb=0, ub=1)
            forward = durations[i] + gap
            reverse = durations[h] + gap
            model.addCons(starts[h] - starts[i] >= forward - (horizon + forward)*(3 - ai - ah - y), name=f'forward_{suffix}')
            model.addCons(starts[i] - starts[h] >= reverse - (horizon + reverse)*(2 - ai - ah + y), name=f'reverse_{suffix}')
    model.setObjective(quicksum(reward), 'maximize')
    return model


def solution_from_model(data, values) -> dict:
    selected = _empty_selection(data)
    starts = {}
    for i, row in enumerate(_options(data)):
        for j, eligible in enumerate(row):
            for k, _, _ in eligible:
                if values[f'x_{i}_{j}_{k}'] > 0.5:
                    selected[i][j][k] = 1
                    starts[str(i)] = float(values[f't_{i}'])
    return {'window_selected': selected, 'observation_start_times': starts}


def model_from_solution(data, solution) -> dict:
    selected = solution['window_selected']
    starts = solution['observation_start_times']
    options = _options(data)
    users = [[] for j in range(data['num_resources'])]
    host_resource = [-1]*len(options)
    values = {}
    for i, row in enumerate(options):
        values[f't_{i}'] = float(starts.get(str(i), 0))
        for j, eligible in enumerate(row):
            if eligible:
                users[j].append(i)
            for k, _, _ in eligible:
                bit = int(selected[i][j][k])
                values[f'x_{i}_{j}_{k}'] = bit
                if bit:
                    host_resource[i] = j
    for j, candidates in enumerate(users):
        for i, h in combinations(candidates, 2):
            jointly_assigned = host_resource[i] == j == host_resource[h]
            values[f'y_{i}_{h}_{j}'] = int(jointly_assigned and starts[str(i)] < starts[str(h)])
    return values
