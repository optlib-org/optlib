import itertools
import math
import random
import numpy as np
import pyscipopt


parameter_schema = [{'name': 'additional_positions', 'type': 'integer', 'default': 16, 'minimum': 0, 'maximum': 128, 'role': 'size', 'description': 'Number of candidate scalp sites beyond the first 12 frontal reference sites.'}]

DATA_FIELDS = {
    'position_count': 'Number of candidate scalp positions, numbered from zero.',
    'scalp_positions': 'Scalp coordinates [position][right, anterior, superior] in mm relative to the head center.',
    'cortical_nodes': 'Outer gray-matter surface coordinates [node][right, anterior, superior] in mm in the scalp frame.',
    'roi_mask': 'Binary ROI membership by cortical-node index.',
    'roi_node_count': 'Number of cortical nodes inside the left-frontal ROI sphere.',
    'source_count': 'Required number of source devices.',
    'detector_count': 'Required number of detector devices.',
    'min_optode_distance': 'Minimum physical separation between optodes in mm.',
    'min_channel_distance': 'Minimum viable source-detector separation in mm.',
    'good_channel_distance': 'Largest channel separation with unit distance weight, in mm.',
    'max_channel_distance': 'Maximum viable source-detector separation in mm.',
    'channels': 'Viable ordered [source position, detector position] pairs in lexicographic channel order.',
    'same_type_conflicts': 'Unordered position pairs [p,q], p < q, below the minimum physical separation.',
    'source_detector_conflicts': 'Distinct ordered [source position, detector position] pairs outside the permitted channel distance interval.',
    'channel_sensitivity': 'Sparse weighted PMDF by channel, each entry [ROI ordinal, sensitivity in mm], with ROI ordinals in cortical-node order and omitted values zero.',
    'coverage_threshold': 'Minimum summed sensitivity in mm at one ROI node for coverage credit.',
    'coverage_weight': 'Dimensionless multiplier on the fraction of ROI nodes credited.',
    'sensitivity_normalizer': 'Maximum attainable total ROI sensitivity in mm for these devices, conflicts and channel sensitivities.',
    'head_model': 'Synthetic head geometry and optical inputs with units in keys: coarse position indices by panel, coarse parent indices by position ([] for coarse sites), RAS ROI center, volume by cortical node, radial layer thicknesses, fold phase, wavelength, absorption and reduced scattering by tissue, midpoint count per transport path, and fitted log-fluence slope.'
}

SOLUTION_FIELDS = {
    'source_at': 'Binary source placement by scalp position.',
    'detector_at': 'Binary detector placement by scalp position.',
    'pair_selected': 'Binary endpoint product by [source position][detector position], including the zero diagonal.',
    'node_sensitivity': 'Summed channel sensitivity in mm by ROI ordinal in cortical-node order.',
    'node_covered': 'Binary coverage credit by ROI ordinal in cortical-node order.'
}


def _frame(panel):
    az = math.pi * (0.75 + 0.5 * panel)
    lat = math.radians(18)
    c, s = math.cos(az), math.sin(az)
    h, v = math.cos(lat), math.sin(lat)
    return np.array([h*c, h*s, v]), np.array([-s, c, 0.0]), np.array([-v*c, -v*s, h])


def _scalp(radius, count):
    sites, parents, coarse = [], [], []
    for panel in range((count + 34) // 35):
        normal, east, north = _frame(panel)
        start = len(sites)
        coarse.append([])
        for dy in [-17, 0, 17]:
            for dx in [-25.5, -8.5, 8.5, 25.5]:
                if len(sites) == count:
                    return sites, parents, coarse
                point = radius * normal + dx * east + dy * north
                coarse[-1].append(len(sites))
                sites.append((radius * point / np.linalg.norm(point)).tolist())
                parents.append([])
        for row in range(3):
            for col in range(4):
                p = start + 4 * row + col
                neighbors = []
                if col < 3:
                    neighbors.append(p + 1)
                if row < 2:
                    neighbors.append(p + 4)
                    if col < 3:
                        neighbors.append(p + 5)
                for q in neighbors:
                    if len(sites) == count:
                        return sites, parents, coarse
                    direction = np.array(sites[p]) + np.array(sites[q])
                    sites.append((radius * direction / np.linalg.norm(direction)).tolist())
                    parents.append([p, q])
    return sites, parents, coarse


def _gray_radius(radius, wave, latitude):
    return radius - 15.0 - 4.0 * np.sin(wave) * np.cos(12.0 * latitude)


def _cortex(head):
    n = 12038
    normal, east, north = _frame(0)
    index = np.arange(n)
    height = 1.0 - 2.0 * index / (n - 1)
    angle = math.pi * (3.0 - math.sqrt(5.0)) * index
    width = np.sqrt(1.0 - height * height)
    unit = (height[:, None] * normal + (width * np.cos(angle))[:, None] * east
            + (width * np.sin(angle))[:, None] * north)
    u = np.arctan2(unit[:, 1], unit[:, 0])
    t = np.arctan2(unit[:, 2], np.hypot(unit[:, 0], unit[:, 1]))
    wave = 18.0 * u + head['fold_phase_rad']
    r = _gray_radius(head['scalp_radius_mm'], wave, t)
    du = -72.0 * np.cos(wave) * np.cos(12.0 * t)
    dt = 48.0 * np.sin(wave) * np.sin(12.0 * t)
    area = (4.0 * math.pi / n) * r**2 * np.sqrt(1.0 + (du / (r * np.cos(t)))**2 + (dt / r)**2)
    return unit * r[:, None], area * head['cortical_thickness_mm']


def _transport_coefficients(head):
    diffusion, attenuation = [], []
    for tissue in ['scalp', 'skull', 'cerebrospinal_fluid', 'gray_matter', 'white_matter']:
        props = head['tissue_optics'][tissue]
        absorption = props['absorption_per_mm']
        d = 1.0 / (3.0 * (absorption + props['reduced_scattering_per_mm']))
        diffusion.append(d)
        attenuation.append(math.sqrt(absorption / d))
    return np.array(diffusion), np.array(attenuation)


def _fluence(head, start, end, diffusion, attenuation):
    # Equal-length chord segments approximate the tissue integrals in a reciprocal diffusion kernel.
    delta = end - start
    distance = np.linalg.norm(delta, axis=1)
    count = head['path_midpoint_count']
    radius = head['scalp_radius_mm']
    skull_outer = radius - head['scalp_thickness_mm']
    fluid_outer = skull_outer - head['skull_thickness_mm']
    sum_mu = np.zeros_like(distance)
    sum_d = np.zeros_like(distance)
    for k in range(count):
        point = start + ((k + 0.5) / count) * delta
        x, y, z = point.T
        xy = np.hypot(x, y)
        r = np.hypot(xy, z)
        t = np.arctan2(z, xy)
        wave = 18.0 * np.arctan2(y, x) + head['fold_phase_rad']
        gray = _gray_radius(radius, wave, t)
        tissue = np.select([r >= skull_outer, r >= fluid_outer, r >= gray,
                            r >= gray - head['cortical_thickness_mm']], [0, 1, 2, 3], default=4)
        sum_mu += attenuation[tissue]
        sum_d += diffusion[tissue]
    return np.exp(-distance * sum_mu / count) / (4.0 * math.pi * distance * (sum_d / count))


def _optics(data, nodes, volume):
    head = data['head_model']
    positions = np.array(data['scalp_positions'])
    channels = np.array(data['channels'], dtype=int)
    source, detector = channels.T
    good = data['good_channel_distance']
    distance = np.linalg.norm(positions[source] - positions[detector], axis=1)
    diffusion, attenuation = _transport_coefficients(head)
    reciprocal = _fluence(head, positions[source], positions[detector], diffusion, attenuation)
    # Both orientations are present in lexicographic order. Use the larger endpoint fluence in each PMDF.
    reverse_order = np.lexsort((source, detector))
    denominator = np.maximum(reciprocal, reciprocal[reverse_order])
    long = distance > good
    long_distance = distance[long]
    log_f = np.log(denominator[long])
    centered = long_distance - long_distance.mean()
    slope = float(np.sum(centered * (log_f - log_f.mean())) / np.sum(centered**2))
    fluences = [_fluence(head, p, nodes, diffusion, attenuation) for p in positions]
    roi = np.flatnonzero(data['roi_mask'])
    rows = []
    for i, (p, q) in enumerate(data['channels']):
        pm = fluences[p] * fluences[q] * volume / denominator[i]
        local = pm[roi]
        support = np.flatnonzero(local >= 1e-6 * pm.max())
        weight = math.exp(slope * max(0.0, float(distance[i]) - good))
        rows.append([[int(v), float(local[v]) * weight] for v in support])
    return rows, slope


def _detector_best(ranked, allowed, need, score, best):
    for i in range(len(ranked) - need + 1):
        if score + sum(w for w, q in ranked[i:i + need]) <= best:
            break
        weight, q = ranked[i]
        if need == 1:
            return score + weight
        tail = [(w, j) for w, j in ranked[i + 1:] if allowed[q] & (1 << j)]
        best = _detector_best(tail, allowed, need - 1, score + weight, best)
    return best


def _normalizer(data):
    # Binary floating-point coefficients have a common power-of-two denominator.
    rows = data['channel_sensitivity']
    scale = max(a.as_integer_ratio()[1] for row in rows for _, a in row)
    n = data['position_count']
    ns, nd = data['source_count'], data['detector_count']
    best = 0
    for start in range(0, n, 35):
        size = min(35, n - start)
        if size < ns + nd:
            continue
        full = (1 << size) - 1
        same = [full ^ (1 << i) for i in range(size)]
        cross = [0] * size
        totals = [[0] * size for i in range(size)]
        for p, q in data['same_type_conflicts']:
            i, j = p - start, q - start
            if 0 <= i < size and 0 <= j < size:
                same[i] &= ~(1 << j)
                same[j] &= ~(1 << i)
        for (p, q), row in zip(data['channels'], rows):
            i, j = p - start, q - start
            if 0 <= i < size and 0 <= j < size:
                cross[i] |= 1 << j
                totals[i][j] = sum(int(a * scale) for _, a in row)
        if ns * nd * max(max(row) for row in totals) <= best:
            continue
        for sources in itertools.combinations(range(size), ns):
            used, candidates = 0, full
            for i in sources:
                if used & ~same[i]:
                    break
                used |= 1 << i
                candidates &= cross[i]
            else:
                if candidates.bit_count() < nd:
                    continue
                ranked = [(sum(totals[i][j] for i in sources), j) for j in range(size) if candidates & (1 << j)]
                ranked.sort(reverse=True)
                best = _detector_best(ranked, same, nd, 0, best)
    return best / scale


def _placement_solution(data, x, y, credits=None):
    pairs = [[a * b for b in y] for a in x]
    signal = [0.0] * data['roi_node_count']
    for (p, q), row in zip(data['channels'], data['channel_sensitivity']):
        if pairs[p][q]:
            for v, a in row:
                signal[v] += a
    if credits is None:
        credits = [int(s >= data['coverage_threshold']) for s in signal]
    return {'source_at': x, 'detector_at': y, 'pair_selected': pairs, 'node_sensitivity': signal, 'node_covered': credits}


def generate_data(seed: int, profile: dict) -> dict:
    count = 12 + int(profile['additional_positions'])
    x = [int(p in (0, 2, 5, 7)) for p in range(count)]
    y = [int(p in (1, 3, 4, 6)) for p in range(count)]
    rng = random.Random(seed)
    radius = rng.uniform(94.0, 97.0)
    phase = rng.uniform(0.0, 2.0 * math.pi)
    sites, parents, coarse = _scalp(radius, count)
    head = {
        'scalp_radius_mm': radius, 'fold_phase_rad': phase, 'roi_radius_mm': 20.0,
        'coarse_sites_by_panel': coarse, 'midpoint_parents': parents, 'cortical_thickness_mm': 2.5,
        'scalp_thickness_mm': 3.0, 'skull_thickness_mm': 5.0, 'wavelength_nm': 800,
        'path_midpoint_count': 32,
        'tissue_optics': {
            'scalp': {'absorption_per_mm': 0.010, 'reduced_scattering_per_mm': 0.95},
            'skull': {'absorption_per_mm': 0.014, 'reduced_scattering_per_mm': 0.90},
            'cerebrospinal_fluid': {'absorption_per_mm': 0.004, 'reduced_scattering_per_mm': 0.15},
            'gray_matter': {'absorption_per_mm': 0.018, 'reduced_scattering_per_mm': 0.85},
            'white_matter': {'absorption_per_mm': 0.015, 'reduced_scattering_per_mm': 1.30}
        }
    }
    nodes, volume = _cortex(head)
    head['nodal_volume_mm3'] = volume.tolist()
    head['roi_center_mm'] = nodes[0].tolist()
    mask = (np.linalg.norm(nodes - nodes[0], axis=1) <= head['roi_radius_mm']).astype(int).tolist()
    data = {'position_count': count, 'scalp_positions': sites, 'cortical_nodes': nodes.tolist(),
            'roi_mask': mask, 'roi_node_count': sum(mask), 'head_model': head,
            'source_count': sum(x), 'detector_count': sum(y), 'coverage_weight': 3,
            'coverage_threshold': 0.1528, 'min_optode_distance': 10.0, 'min_channel_distance': 15.0,
            'good_channel_distance': 30.0, 'max_channel_distance': 60.0,
            'channels': [], 'same_type_conflicts': [], 'source_detector_conflicts': []}
    for p in range(count):
        for q in range(count):
            if p == q:
                continue
            d = math.dist(sites[p], sites[q])
            if p < q and d < data['min_optode_distance']:
                data['same_type_conflicts'].append([p, q])
            if data['min_channel_distance'] <= d <= data['max_channel_distance']:
                data['channels'].append([p, q])
            else:
                data['source_detector_conflicts'].append([p, q])
    assert all(x[p] + y[p] <= 1 for p in range(count))
    assert all(x[p] + x[q] <= 1 and y[p] + y[q] <= 1 for p, q in data['same_type_conflicts'])
    assert all(x[p] + y[q] <= 1 for p, q in data['source_detector_conflicts'])
    rows, slope = _optics(data, nodes, volume)
    assert slope < 0.0
    data['channel_sensitivity'] = rows
    head['distance_slope_per_mm'] = slope
    data['sensitivity_normalizer'] = _normalizer(data)
    assert data['sensitivity_normalizer'] > 0.0
    data['feasibility_witness'] = model_from_solution(data, _placement_solution(data, x, y))
    return data


def build_model(data: dict) -> pyscipopt.Model:
    model = pyscipopt.Model('roi2')
    qs = pyscipopt.quicksum
    sites = range(data['position_count'])
    roi = range(data['roi_node_count'])
    ns, nd = data['source_count'], data['detector_count']
    x = [model.addVar(name=f'x_{p}', vtype='B', lb=0, ub=1) for p in sites]
    y = [model.addVar(name=f'y_{p}', vtype='B', lb=0, ub=1) for p in sites]
    z = [[None if p == q else model.addVar(name=f'z_{p}_{q}', vtype='B', lb=0, ub=1) for q in sites] for p in sites]
    model.addCons(qs(x) == ns, name='sources')
    model.addCons(qs(y) == nd, name='detectors')
    for p in sites:
        model.addCons(x[p] + y[p] <= 1, name=f'occupancy_{p}')
        model.addCons(qs(z[p][q] for q in sites if q != p) == nd * x[p], name=f'sourcepartners_{p}')
        model.addCons(qs(z[q][p] for q in sites if q != p) == ns * y[p], name=f'detectorpartners_{p}')
    for p, q in data['same_type_conflicts']:
        model.addCons(x[p] + x[q] <= 1, name=f'sourcespacing_{p}_{q}')
        model.addCons(y[p] + y[q] <= 1, name=f'detectorspacing_{p}_{q}')
    for p, q in data['source_detector_conflicts']:
        model.addCons(x[p] + y[q] <= 1, name=f'crossspacing_{p}_{q}')
    by_node = [[] for v in roi]
    for (p, q), row in zip(data['channels'], data['channel_sensitivity']):
        for v, a in row:
            by_node[v].append([a, z[p][q]])
    signals, credits = [], []
    for v in roi:
        entries = by_node[v]
        bound = math.fsum(sorted((a for a, var in entries), reverse=True)[:ns * nd])
        s = model.addVar(name=f's_{v}', vtype='C', lb=0.0, ub=bound)
        c = model.addVar(name=f'c_{v}', vtype='B', lb=0, ub=1)
        terms = [a * var for a, var in entries]
        if terms:
            model.addCons(s == qs(terms), name=f'signal_{v}')
        else:
            model.addCons(s == 0.0, name=f'signal_{v}')
        model.addCons(s >= data['coverage_threshold'] * c, name=f'coverage_{v}')
        signals.append(s)
        credits.append(c)
    model.setObjective((1.0 / data['sensitivity_normalizer']) * qs(signals)
                       + (data['coverage_weight'] / data['roi_node_count']) * qs(credits), 'maximize')
    return model


def solution_from_model(data, values) -> dict:
    sites = range(data['position_count'])
    x = [int(values[f'x_{p}'] > 0.5) for p in sites]
    y = [int(values[f'y_{p}'] > 0.5) for p in sites]
    credits = [int(values[f'c_{v}'] > 0.5) for v in range(data['roi_node_count'])]
    return _placement_solution(data, x, y, credits)


def model_from_solution(data, solution) -> dict:
    x, y = solution['source_at'], solution['detector_at']
    sites = range(data['position_count'])
    values = {f'x_{p}': int(x[p]) for p in sites}
    values.update({f'y_{p}': int(y[p]) for p in sites})
    values.update({f'z_{p}_{q}': int(x[p]) * int(y[q]) for p in sites for q in sites if p != q})
    values.update({f'c_{v}': int(c) for v, c in enumerate(solution['node_covered'])})
    return values
