import bisect
import math
import random
import pyscipopt


parameter_schema = {
    'num_breaks': {'type': 'integer', 'minimum': 13, 'maximum': 6400, 'default': 800},
    'num_simulated_fires': {'type': 'integer', 'minimum': 50, 'maximum': 260000, 'default': 20000},
    'budget_tenths': {'type': 'integer', 'minimum': 1, 'maximum': 10, 'default': 3},
    'flame_case': {'type': 'integer', 'minimum': 0, 'maximum': 2, 'default': 1},
    'exclude_large': {'type': 'boolean', 'default': False},
    'use_wui': {'type': 'boolean', 'default': False}
}

DATA_FIELDS = {
    'num_breaks': 'Number of candidate treatment segments, indexed by i.',
    'num_simulated_fires': 'Number of simulated fires before filtering, indexed by k.',
    'num_fires': 'Number of fires in the selected sample, indexed by j.',
    'fuel_breaks': 'Segment i has two [east, north] endpoints in projected metres.',
    'fire_footprints': 'Fire k has a counterclockwise, implicitly closed exterior ring of [east, north] vertices in metres.',
    'ignition_points': 'Ignition point [east, north] in projected metres for each simulated fire k.',
    'fire_flame_lengths': 'For fire k, each decimal segment ID maps to the maximum flame length in feet over 270 m cells touching the encountered portion.',
    'fire_parameters': 'For fire k, [major semiaxis before tip scaling in metres, minor/major ratio, major-axis angle in radians, intensity in feet, wind angle in radians]. Angles increase counterclockwise from east.',
    'wui_area_grid': 'Nonzero 30 m raster runs [row, first column, last column, WUI hectares per cell], inclusive, with origin [0,0], rows north and columns east.',
    'settlement_centers': 'Synthetic WUI cluster centers as [east, north] in projected metres, ordered west, east, south, north.',
    'fire_sample_mode': 'Sample selection, either all_fires or no_large_fires.',
    'sample_fire_ids': 'Original simulated-fire index k for each modeled fire j, in increasing k order.',
    'escape_flame_length': 'Maximum qualifying boundary flame length in feet, with null denoting unlimited.',
    'ignition_polygons': 'For fire j, the ignition-containing piece as a counterclockwise, implicitly closed ring in projected metres, or null for an unsplit footprint.',
    'ignition_polygon_breaks': 'Sorted distinct segment IDs sharing positive cut-boundary length with the ignition piece of fire j, empty for an unsplit footprint.',
    'required_breaks': 'Sorted distinct treatment segment IDs required for containment of fire j, empty when ineligible.',
    'required_break_counts': 'Number of distinct required treatment segments for each fire j.',
    'treatment_costs': 'Treatment investment for segment i, in kilometres of segment length.',
    'budget_fraction': 'Dimensionless fraction of total network length available for treatment.',
    'treatment_budget': 'Available investment in kilometres of treated segments.',
    'objective_metric': 'Area metric for all fires, AFB for avoided footprint area or AWB for avoided WUI area.',
    'protected_values': 'Hectares of the selected metric outside the ignition piece but inside the footprint of fire j, zero when ineligible.'
}

SOLUTION_FIELDS = {
    'treat_break': 'Ordered binary vector by segment i, with one selecting treatment.',
    'contain_fire': 'Ordered binary vector by modeled fire j, with one claiming containment credit.'
}


def _mesh(rng, n, mean_length):
    q = (math.isqrt(2*n - 1) - 1) // 2
    spacings = [[rng.uniform(0.8, 1.2) for _ in range(q)] for _ in range(2)]
    total = (q + 1) * sum(map(sum, spacings)) + spacings[0][-1]
    scale = mean_length * n / total
    axes = []
    for widths in spacings:
        lines = [12000.0]
        for width in widths:
            lines.append(lines[-1] + scale * width)
        axes.append(lines)
    xs, ys = axes
    edges = [[[x, ys[r]], [x, ys[r+1]]] for x in xs for r in range(q)]
    edges.extend([[[xs[c], y], [xs[c+1], y]] for y in ys for c in range(q)])
    while len(edges) < n - 1:
        i = max(range(len(edges)), key=lambda h: math.dist(*edges[h]))
        start, end = edges[i]
        mid = [(a + b) / 2 for a, b in zip(start, end)]
        edges[i] = [start, mid]
        edges.append([mid, end])
    spur_y = ys[q // 2]
    edges.append([[xs[-1], spur_y], [xs[-1] + (xs[-1] - xs[-2]), spur_y]])
    groups = [[[] for _ in lines] for lines in axes]
    for i, (a, b) in enumerate(edges):
        d = 0 if a[0] == b[0] else 1
        groups[d][bisect.bisect_left(axes[d], a[d])].append(i)
    return axes, edges, groups


def _span(poly, d, level):
    # A convex ring intersects an axis line in at most one closed interval.
    hits = []
    a = poly[-1]
    for b in poly:
        if b[d] == level:
            hits.append(b[1-d])
        if a[d] < level < b[d] or b[d] < level < a[d]:
            t = (level - a[d]) / (b[d] - a[d])
            hits.append(a[1-d] + t * (b[1-d] - a[1-d]))
        a = b
    return [min(hits), max(hits)] if hits else None


def _clip(poly, d, level, sign):
    out = []
    a = poly[-1]
    for b in poly:
        u = sign * (a[d] - level)
        v = sign * (b[d] - level)
        if u < 0 < v or v < 0 < u:
            point = list(a)
            point[d] = level
            point[1-d] = a[1-d] + u / (u-v) * (b[1-d] - a[1-d])
            out.append(point)
        if v >= 0:
            out.append(b)
        a = b
    return out


def _area(poly):
    x, y = poly[0]
    return 0.5 * sum((a[0]-x)*(b[1]-y) - (a[1]-y)*(b[0]-x)
                     for a, b in zip(poly[1:-1], poly[2:]))


def _settlements(rng, axes):
    xs, ys = axes
    centers = [[x, rng.uniform(ys[0], ys[-1])] for x in (xs[0], xs[-1])]
    centers.extend([[rng.uniform(xs[0], xs[-1]), y] for y in (ys[0], ys[-1])])
    cells = []
    for x, y in centers:
        for r in range(math.ceil((y-900)/30 - 0.5), math.floor((y+900)/30 - 0.5) + 1):
            for c in range(math.ceil((x-900)/30 - 0.5), math.floor((x+900)/30 - 0.5) + 1):
                radius = math.hypot(30*c + 15 - x, 30*r + 15 - y)
                if radius <= 900:
                    value = 7 if radius <= 300 else 4 if radius <= 600 else 1
                    cells.append([r, c, -value])
    runs = []
    for r, c, neg in sorted(cells):
        value = -neg / 100
        if runs and runs[-1][0] == r:
            last = runs[-1]
            if c == last[2]:
                continue
            if c == last[2] + 1 and value == last[3]:
                last[2] = c
                continue
        runs.append([r, c, c, value])
    return centers, runs


def _wui_hundredths(poly, runs, rows):
    bottom = math.ceil(min(p[1] for p in poly)/30 - 0.5)
    top = math.floor(max(p[1] for p in poly)/30 - 0.5)
    west = math.ceil(min(p[0] for p in poly)/30 - 0.5)
    east = math.floor(max(p[0] for p in poly)/30 - 0.5)
    total = 0
    last_row = None
    for h in range(bisect.bisect_left(rows, bottom), bisect.bisect_right(rows, top)):
        row, first, last, value = runs[h]
        if last < west or first > east:
            continue
        if row != last_row:
            interval = _span(poly, 1, 30*row + 15)
            last_row = row
        if interval is not None:
            lo = max(first, math.ceil(interval[0]/30 - 0.5))
            hi = min(last, math.floor(interval[1]/30 - 0.5))
            total += max(0, hi-lo+1) * round(100*value)
    return total


def _location(rng, kind, axes, spur, major, ratio):
    xs, ys = axes
    base, tip = spur
    if kind == 0:
        return [tip[0] + major + rng.uniform(100, 10000), rng.uniform(ys[0], ys[-1])], None, major
    if kind == 1:
        major = min(major, (tip[0]-base[0])/3.3)
        minor = major * ratio
        return [tip[0] + minor*rng.uniform(-0.04, 0.04), tip[1] + minor*rng.choice([-1, 1])*rng.uniform(0.02, 0.08)], None, major
    d = rng.randrange(2)
    q = len(xs) - 1
    seam = rng.randrange(1, q)
    direction = rng.choice([-1, 1])
    cell = [0, 0]
    cell[d] = seam - int(direction < 0)
    cell[1-d] = rng.randrange(q)
    bounds = [[lines[i], lines[i+1]] for lines, i in zip(axes, cell)]
    point = [0.0, 0.0]
    width = bounds[d][1] - bounds[d][0]
    point[d] = axes[d][seam] + direction*rng.uniform(0.01, 0.09)*min(width, major*ratio)
    lo, hi = bounds[1-d]
    point[1-d] = lo + rng.uniform(0.4, 0.6)*(hi-lo)
    return point, bounds, major


def _flame_max(low, high, center, wind, proj_min, proj_max, intensity):
    # The cells touching an axis-aligned segment form an index rectangle.
    # The flame field is monotone in the projection, whose maximum is at a corner.
    projection = 0.0
    for d in range(2):
        first = math.ceil(low[d]/270) - 1
        last = math.floor(high[d]/270)
        index = last if wind[d] >= 0 else first
        projection += wind[d] * (270*index + 135 - center[d])
    fraction = min(1.0, max(0.0, (projection-proj_min)/(proj_max-proj_min)))
    return intensity * (0.8 + 0.5*fraction)


def _encounters(poly, center, bounds, axes, edges, groups, intensity, angle):
    flames = {}
    boundary = []
    wind = [math.cos(angle), math.sin(angle)]
    projections = [(x-center[0])*wind[0] + (y-center[1])*wind[1] for x, y in poly]
    proj_min, proj_max = min(projections), max(projections)
    for d, lines in enumerate(axes):
        first = bisect.bisect_left(lines, min(p[d] for p in poly))
        stop = bisect.bisect_right(lines, max(p[d] for p in poly))
        for h in range(first, stop):
            level = lines[h]
            interval = _span(poly, d, level)
            if interval is None:
                continue
            for i in groups[d][h]:
                a, b = edges[i]
                lo = max(interval[0], a[1-d])
                hi = min(interval[1], b[1-d])
                if lo > hi:
                    continue
                low, high = list(a), list(b)
                low[1-d], high[1-d] = lo, hi
                flames[str(i)] = _flame_max(low, high, center, wind, proj_min, proj_max, intensity)
                if bounds is not None and level in bounds[d]:
                    if max(lo, bounds[1-d][0]) < min(hi, bounds[1-d][1]):
                        boundary.append(i)
    return flames, sorted(boundary)


def generate_data(seed: int, profile: dict) -> dict:
    rng = random.Random(seed)
    n = int(profile['num_breaks'])
    count = int(profile['num_simulated_fires'])
    fraction = int(profile['budget_tenths']) / 10
    threshold = [4, 8, None][int(profile['flame_case'])]
    exclude = bool(profile['exclude_large'])
    use_wui = bool(profile['use_wui'])
    mean_length = 1000 * 5021 / 2341
    axes, edges, groups = _mesh(rng, n, mean_length)
    costs = [math.dist(a, b)/1000 for a, b in edges]
    centers, runs = _settlements(rng, axes)
    rows = [run[0] for run in runs]
    near = round(count * 53906 / 259654)
    interior = round(0.88 * near)
    kinds = [2]*interior + [1]*(near-interior) + [0]*(count-near)
    rng.shuffle(kinds)
    circle = [[math.cos(math.tau*h/24), math.sin(math.tau*h/24)] for h in range(24)]
    footprints, points, parameters, flame_maps = [], [], [], []
    parcels, boundaries, areas, ids = [], [], [], []
    for k, kind in enumerate(kinds):
        major = 0.25*mean_length * (1-rng.random()*(1-20**(-1.5)))**(-2/3)
        ratio = rng.uniform(0.4, 0.9)
        angle = rng.uniform(0, math.tau)
        intensity = rng.uniform(1, 7)
        wind_angle = rng.uniform(0, math.tau)
        parameters.append([major, ratio, angle, intensity, wind_angle])
        point, bounds, a = _location(rng, kind, axes, edges[-1], major, ratio)
        b = a*ratio
        c, s = math.cos(angle), math.sin(angle)
        poly = [[point[0] + a*c*u - b*s*v, point[1] + a*s*u + b*c*v] for u, v in circle]
        # Outlying footprints lie strictly east of the easternmost endpoint.
        flames, boundary = {}, []
        if kind != 0:
            flames, boundary = _encounters(poly, point, bounds, axes, edges, groups, intensity, wind_angle)
        if flames:
            ids.append(k)
        footprints.append(poly)
        points.append(point)
        parcels.append(bounds)
        boundaries.append(boundary)
        flame_maps.append(flames)
        areas.append(_area(poly) if flames else 0.0)
    if exclude:
        ids.sort(key=lambda k: (areas[k], k))
        ids = sorted(ids[:4*len(ids)//5])
    pieces, defining, required, values = [], [], [], []
    for k in ids:
        bounds = parcels[k]
        piece = None
        boundary = boundaries[k]
        if bounds is not None and boundary:
            piece = footprints[k]
            for d, (lo, hi) in enumerate(bounds):
                piece = _clip(_clip(piece, d, lo, 1), d, hi, -1)
        qualifies = bool(boundary) and (threshold is None or max(flame_maps[k][str(i)] for i in boundary) <= threshold)
        value = 0.0
        if qualifies:
            if use_wui:
                value = (_wui_hundredths(footprints[k], runs, rows) - _wui_hundredths(piece, runs, rows))/100
            else:
                value = (areas[k] - _area(piece))/10000
        pieces.append(piece)
        defining.append(boundary)
        required.append(list(boundary) if qualifies else [])
        values.append(value)
    witness = {f'x_{i}': 0 for i in range(n)}
    witness.update({f'y_{j}': 0 for j in range(len(ids))})
    return {
        'num_breaks': n, 'num_simulated_fires': count, 'num_fires': len(ids),
        'fuel_breaks': edges, 'fire_footprints': footprints, 'ignition_points': points,
        'fire_flame_lengths': flame_maps, 'fire_parameters': parameters,
        'wui_area_grid': runs, 'settlement_centers': centers,
        'fire_sample_mode': 'no_large_fires' if exclude else 'all_fires',
        'sample_fire_ids': ids, 'escape_flame_length': threshold,
        'ignition_polygons': pieces, 'ignition_polygon_breaks': defining,
        'required_breaks': required, 'required_break_counts': [len(s) for s in required],
        'treatment_costs': costs, 'budget_fraction': fraction, 'treatment_budget': fraction*sum(costs),
        'objective_metric': 'AWB' if use_wui else 'AFB', 'protected_values': values,
        'feasibility_witness': witness
    }


def build_model(data: dict) -> pyscipopt.Model:
    model = pyscipopt.Model('fuelbreaks')
    x = [model.addVar(name=f'x_{i}', vtype='B', lb=0, ub=1) for i in range(data['num_breaks'])]
    y = [model.addVar(name=f'y_{j}', vtype='B', lb=0, ub=int(m > 0))
         for j, m in enumerate(data['required_break_counts'])]
    spend = [cost*var for cost, var in zip(data['treatment_costs'], x)]
    if spend:
        model.addCons(pyscipopt.quicksum(spend) <= data['treatment_budget'], name='budget')
    for j, segments in enumerate(data['required_breaks']):
        terms = [x[i] for i in segments]
        if terms:
            model.addCons(data['required_break_counts'][j]*y[j] <= pyscipopt.quicksum(terms), name=f'containment_{j}')
    model.setObjective(pyscipopt.quicksum(v*var for v, var in zip(data['protected_values'], y)), 'maximize')
    return model


def solution_from_model(data, values) -> dict:
    return {
        'treat_break': [int(round(values[f'x_{i}'])) for i in range(data['num_breaks'])],
        'contain_fire': [int(round(values[f'y_{j}'])) for j in range(data['num_fires'])]
    }


def model_from_solution(data, solution) -> dict:
    values = {f'x_{i}': int(solution['treat_break'][i]) for i in range(data['num_breaks'])}
    values.update({f'y_{j}': int(solution['contain_fire'][j]) for j in range(data['num_fires'])})
    return values
