"""The supplied SDP minimizes relaxed co-channel interference. The task supplies the fap09 counts, weight anchors and measured optimum of 10.7978. Three sectors per site follow the supplied GSM description. The planting, town grid, site occupancy, disk offsets, powers, exposure proxy, hard-pair priority and rank calibration are synthetic generation assumptions."""

import math
import random


parameter_schema = [
    {'name': 'num_transceivers', 'type': 'integer', 'default': 76, 'minimum': 12, 'maximum': 1392, 'role': 'size', 'description': 'Number of transceivers in the complete interference graph.'},
    {'name': 'num_channels', 'type': 'integer', 'default': 50, 'minimum': 2, 'maximum': 64, 'role': 'difficulty', 'description': 'Number of available channels.'}
]

DATA_FIELDS = {
    'num_transceivers': 'Number of transceivers, with IDs 1 through n in correlation-matrix order.',
    'num_channels': 'Number of available channels, with IDs 1 through k.',
    'sites': 'sites[h-1] gives one-based site h its x_km and y_km coordinates in kilometers and sector-zero azimuth_deg in degrees counterclockwise from positive x.',
    'transceivers': 'transceivers[i-1] gives radio i its one-based site_id, sector 0, 1 or 2 at site azimuth plus 120 degrees per sector index, dimensionless linear relative_power and one-based planted_channel.',
    'hard_pairs': 'Lexicographically ordered [i,j] records of one-based radio IDs i<j requiring distinct channels. Membership denotes the benchmark hard marker 1000.',
    'soft_interference_weights': 'Lexicographically ordered [i,j,w] records for all remaining one-based radio pairs i<j, with co-channel penalty w in benchmark weight units.'
}

SOLUTION_FIELDS = {
    'correlation_matrix': 'X[i-1][j-1] is the dimensionless correlation of radios i and j in the real symmetric PSD matrix.',
    'separation_slack': 's_i_j is the dimensionless excess of X[i-1][j-1] over -1/(k-1) for soft pair i<j.'
}


def _exposure(sites, a, b):
    sa = sites[a['site_id'] - 1]
    sb = sites[b['site_id'] - 1]
    dx = sb['x_km'] - sa['x_km']
    dy = sb['y_km'] - sa['y_km']
    pa, pb = a['relative_power'], b['relative_power']
    if dx == 0.0 and dy == 0.0:
        return (pa + pb) * (2.0 if a['sector'] == b['sector'] else 1.0)
    direction = math.atan2(dy, dx)
    axis_a = math.radians(sa['azimuth_deg'] + 120 * a['sector'])
    axis_b = math.radians(sb['azimuth_deg'] + 120 * b['sector'])
    gain_a = (1.0 + math.cos(direction - axis_a)) / 2.0
    gain_b = (1.0 + math.cos(direction + math.pi - axis_b)) / 2.0
    return (pa * gain_a + pb * gain_b + 0.1) / (1.0 + dx * dx + dy * dy)


def _weight(rank, count):
    low, median, high = 0.000146, 0.1335, 1.384
    left, right = (count - 1) // 2, count // 2
    if rank == 0:
        return low
    if rank == count - 1:
        return high
    if rank < left:
        return low * math.exp(math.log(median / low) * rank / left)
    if rank > right:
        return median * math.exp(math.log(high / median) * (rank - right) / (count - 1 - right))
    return median


def _interference_pairs(sites, radios):
    n = len(radios)
    scores = []
    eligible = [[], []]
    for i, a in enumerate(radios):
        for j in range(i + 1, n):
            b = radios[j]
            edge = len(scores)
            scores.append(_exposure(sites, a, b))
            if a['planted_channel'] != b['planted_channel']:
                priority = 0 if a['site_id'] == b['site_id'] else 1
                eligible[priority].append(edge)

    hard_count = (1026 * len(scores) + 15051 // 2) // 15051
    hard_edges = set()
    for group in eligible:
        remaining = hard_count - len(hard_edges)
        if remaining == 0:
            break
        group.sort(key=lambda edge: scores[edge], reverse=True)
        hard_edges.update(group[:remaining])

    soft_order = [edge for edge in range(len(scores)) if edge not in hard_edges]
    soft_order.sort(key=lambda edge: scores[edge])
    for rank, edge in enumerate(soft_order):
        scores[edge] = _weight(rank, len(soft_order))

    hard, soft = [], []
    edge = 0
    for i in range(1, n + 1):
        for j in range(i + 1, n + 1):
            if edge in hard_edges:
                hard.append([i, j])
            else:
                soft.append([i, j, scores[edge]])
            edge += 1
    return hard, soft


def _witness(planted, k, soft):
    # These are Gram entries of the unit vectors of a regular simplex.
    distinct = -1.0 / (k - 1)
    matrix = [[1.0 if a == b else distinct for b in planted] for a in planted]
    slacks = {f's_{i}_{j}': matrix[i - 1][j - 1] - distinct for i, j, _ in soft}
    return {'matrices': {'X': matrix}, 'scalars': slacks}


def generate_data(seed: int, profile: dict) -> dict:
    n = int(profile['num_transceivers'])
    k = int(profile['num_channels'])
    rng = random.Random(seed)
    q = 2 if k == 2 else k - 1
    channels = list(range(1, q + 1))
    rng.shuffle(channels)
    planted = [channels[i % q] for i in range(n)]
    site_count = (n + 5) // 6
    town_count = (site_count + 11) // 12
    width = math.ceil(math.sqrt(town_count))
    sites = []
    for h in range(site_count):
        town = h // 12
        radius = 2.0 * math.sqrt(rng.random())
        angle = math.tau * rng.random()
        sites.append({'x_km': 6.0 * (town % width) + radius * math.cos(angle),
                      'y_km': 6.0 * (town // width) + radius * math.sin(angle),
                      'azimuth_deg': 360.0 * rng.random()})
    radios = [{'site_id': i // 6 + 1, 'sector': i % 3,
               'relative_power': rng.uniform(0.8, 1.2), 'planted_channel': planted[i]}
              for i in range(n)]
    hard, soft = _interference_pairs(sites, radios)
    return {'num_transceivers': n, 'num_channels': k, 'sites': sites,
            'transceivers': radios, 'hard_pairs': hard, 'soft_interference_weights': soft,
            'feasibility_witness': _witness(planted, k, soft)}


def _equality(name, terms, value):
    return {'name': name, 'terms': terms, 'lower': value, 'upper': value}


def _x_term(i, j, coefficient):
    # Each occurrence owns its reference, as it does after a JSON roundtrip.
    return [['X', i - 1, j - 1], coefficient]


def build_model(data: dict) -> dict:
    n, k = data['num_transceivers'], data['num_channels']
    distinct = -1.0 / (k - 1)
    rows = [_equality(f'diag_{i}', [_x_term(i, i, 1.0)], 1.0) for i in range(1, n + 1)]
    for i, j in data['hard_pairs']:
        rows.append(_equality(f'hard_{i}_{j}', [_x_term(i, j, 1.0)], distinct))

    scalars, terms = [], []
    incident = [0.0] * n
    for i, j, weight in data['soft_interference_weights']:
        slack = f's_{i}_{j}'
        scalars.append({'name': slack, 'lower': 0.0, 'upper': None})
        rows.append(_equality(f'soft_{i}_{j}', [_x_term(i, j, 1.0), [slack, -1.0]], distinct))
        incident[i - 1] += weight
        incident[j - 1] += weight
        terms.append(_x_term(i, j, (k - 1) * weight / k))
    for i, total in enumerate(incident, 1):
        if total:
            terms.append(_x_term(i, i, total / (2 * k)))
    return {'sense': 'minimize', 'matrices': [{'name': 'X', 'size': n}],
            'scalars': scalars, 'objective': {'constant': 0.0, 'terms': terms},
            'constraints': rows}
