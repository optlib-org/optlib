import heapq
import math
import random


parameter_schema = [
    {'name': 'num_buses', 'type': 'integer', 'default': 52, 'minimum': 12, 'maximum': 416, 'role': 'size', 'description': 'Number of in-service buses.'},
    {'name': 'tight_terminal_rating', 'type': 'boolean', 'default': False, 'minimum': None, 'maximum': None, 'role': 'difficulty', 'description': 'Set the radial cable rating equal to its receiving-end apparent demand.'}
]

DATA_FIELDS = {
    'num_buses': 'Count of in-service buses in bus-row order.',
    'num_lines': 'Count of in-service branches in branch-row order, counting parallel circuits individually.',
    'num_generators': 'Count of in-service generators in generator-row order.',
    'base_mva': 'System apparent-power base in MVA.',
    'bus_location': 'Bus k has coordinates bus_location[k] = [east, north] in km.',
    'line_endpoints': 'Branch ell has zero-based bus indices [from_bus, to_bus], with the tap at the from bus.',
    'line_resistance': 'Series resistance in per unit on the system base, by branch.',
    'line_reactance': 'Series reactance in per unit on the system base, by branch.',
    'line_charging': 'Total charging susceptance in per unit, split equally between terminals of the series element, by branch.',
    'tap_ratio': 'From-end transformer tap magnitude, dimensionless, by branch. A case-file zero decodes to unity.',
    'phase_shift': 'From-end transformer phase shift in degrees, by branch.',
    'shunt_conductance': 'Bus shunt real consumption at unit voltage magnitude in MW, by bus.',
    'shunt_susceptance': 'Bus shunt reactive injection at unit voltage magnitude in MVAr, by bus.',
    'generator_bus': 'Zero-based host bus index, by generator.',
    'real_demand': 'Constant real demand excluding bus shunts in MW, by bus.',
    'reactive_demand': 'Constant reactive demand excluding bus shunts in MVAr, by bus.',
    'real_min': 'Effective minimum real output in MW after narrow-interval preprocessing, by generator.',
    'real_max': 'Effective maximum real output in MW after narrow-interval preprocessing, by generator.',
    'reactive_min': 'Minimum reactive output in MVAr, by generator.',
    'reactive_max': 'Maximum reactive output in MVAr, by generator.',
    'voltage_min': 'Minimum voltage magnitude in per unit, by bus.',
    'voltage_max': 'Maximum voltage magnitude in per unit, by bus.',
    'line_rating': 'Original shared apparent-power rating of both terminals in MVA, by branch. Zero denotes unlimited.',
    'limited_lines': 'List of zero-based branch indices with retained finite ratings after activity screening.',
    'fuel_price': 'Fuel price in dollars per MMBtu, by generator.',
    'heat_rate': 'Linear heat-input coefficient in MMBtu per MWh, by generator.',
    'heat_curvature': 'Quadratic heat-input coefficient in MMBtu per hour per MW squared, by generator.',
    'cost_quadratic': 'Quadratic fuel-cost coefficient in dollars per hour per MW squared, by generator.',
    'cost_linear': 'Linear fuel-cost coefficient in dollars per hour per MW, by generator.'
}

SOLUTION_FIELDS = {
    'voltage_product': 'Hermitian PSD X[i,j] = W[i,j] + 1j*W[n+i,j] in squared per-unit voltage, by ordered bus pair. Matrix indices use symmetry.',
    'real_output': 'Scalar p_g in MW, by generator index g.',
    'reactive_output': 'Scalar q_g in MVAr, by generator index g.',
    'fuel_cost_epigraph': 'Scalar t_g in dollars per hour for each generator index g with positive quadratic cost coefficient.'
}


def _polar(magnitude, angle):
    return magnitude * complex(math.cos(angle), math.sin(angle))


def _layout(rng, n, h, m):
    width = math.isqrt(h - 1) + 1
    locations = [[30.0 * (k % width), 30.0 * (k // width)] for k in range(h)]
    edges = []
    for k in range(h, n):
        plant = (k - h) % h
        displacement = _polar(math.sqrt(rng.uniform(4.0, 100.0)), rng.uniform(0.0, math.tau))
        east, north = locations[plant]
        locations.append([east + displacement.real, north + displacement.imag])
        edges.append([plant, k])
    # Each new plant has a 30 km parent edge, the shortest possible plant separation.
    for k in range(1, h):
        parent = k - 1 if k % width else k - width
        edges.append([parent, k])
    used = {i * n + j for i, j in edges}
    candidates = ([i, j] for i in range(n) if i != h for j in range(i + 1, n)
                  if j != h and i * n + j not in used)

    def order(edge):
        i, j = edge
        return [math.dist(locations[i], locations[j]), i, j]

    edges.extend(heapq.nsmallest(m - len(edges), candidates, key=order))
    return locations, edges


def _network(data):
    base = data['base_mva']
    bus_rows = [{str(k): complex(g, b) / base} for k, (g, b) in enumerate(
        zip(data['shunt_conductance'], data['shunt_susceptance']))]
    terminals = []
    for ell, (f, t) in enumerate(data['line_endpoints']):
        y = 1.0 / complex(data['line_resistance'][ell], data['line_reactance'][ell])
        z = y + 0.5j * data['line_charging'][ell]
        tap = _polar(data['tap_ratio'][ell] or 1.0, math.radians(data['phase_shift'][ell]))
        ends = [{str(f): z / abs(tap)**2, str(t): -y / tap.conjugate()},
                {str(f): -y / tap, str(t): z}]
        terminals.append(ends)
        for u, row in zip([f, t], ends):
            for col, admittance in row.items():
                bus_rows[u][col] = bus_rows[u].get(col, 0j) + admittance
    return bus_rows, terminals


def generate_data(seed: int, profile: dict) -> dict:
    rng = random.Random(seed)
    n = int(profile['num_buses'])
    tight = profile['tight_terminal_rating']
    h = round(54 * n / 118)
    m = round(186 * n / 118)
    base = 100.0
    v = [_polar(1.01, 0.015)]
    for g in range(1, h):
        v.append(_polar(rng.uniform(1.008, 1.018), rng.uniform(0.008, 0.020)))
    v.extend([1.0 + 0j] * (n - h))
    locations, edges = _layout(rng, n, h, m)
    lengths = [math.dist(locations[f], locations[t]) for f, t in edges]
    reactance = [0.10] + [0.025 + 0.002 * length for length in lengths[1:]]
    charging = [0.10] + [0.0004 * length for length in lengths[1:]]
    resistance = [max(0.0001, 0.01 if ell == 0 else 0.1 * x) for ell, x in enumerate(reactance)]
    data = {
        'num_buses': n, 'num_generators': h, 'num_lines': m, 'base_mva': base,
        'bus_location': locations, 'line_endpoints': edges, 'line_reactance': reactance,
        'line_resistance': resistance, 'line_charging': charging, 'tap_ratio': [1.0] * m,
        'phase_shift': [0.0] * m, 'shunt_conductance': [0.0] * n, 'shunt_susceptance': [0.0] * n,
        'generator_bus': list(range(h)), 'voltage_min': [0.94] * n, 'voltage_max': [1.06] * n
    }
    bus_rows, _ = _network(data)
    injections = []
    for k, row in enumerate(bus_rows):
        current = sum(a * v[int(col)] for col, a in row.items())
        injections.append(base * v[k] * current.conjugate())
    pd = [15.0 + max(0.0, -s.real) if k < h else -s.real for k, s in enumerate(injections)]
    qd = [5.0 if k < h else -s.imag for k, s in enumerate(injections)]
    p = [pd[g] + injections[g].real for g in range(h)]
    q = [qd[g] + injections[g].imag for g in range(h)]
    pmin = [0.0] * h
    pmax = [1.7 * pg + 10.0 for pg in p]
    for g in range(h):
        if (pmax[g] - pmin[g]) / base < 0.001:
            pmin[g] = pmax[g] = (pmin[g] + pmax[g]) / 2.0
    reserve = [15.0 + 0.4 * pg for pg in p]
    prices = [rng.uniform(2.0, 5.0) for g in range(h)]
    rates = [rng.uniform(7.0, 11.0) for g in range(h)]
    curves = [rng.uniform(0.001, 0.008) for g in range(h)]
    f, t = edges[0]
    demand = math.hypot(pd[t], qd[t])
    vmax = data['voltage_max']
    sending_bound = vmax[f] * (demand / data['voltage_min'][t]
                               + base * charging[0] * (vmax[f] + vmax[t]) / 2.0)
    rating = demand if tight else 1.1 * max(demand, sending_bound)
    data.update({
        'real_demand': pd, 'reactive_demand': qd, 'real_min': pmin, 'real_max': pmax,
        'reactive_min': [q[g] - reserve[g] for g in range(h)],
        'reactive_max': [q[g] + reserve[g] for g in range(h)],
        'fuel_price': prices, 'heat_rate': rates, 'heat_curvature': curves,
        'cost_linear': [prices[g] * rates[g] for g in range(h)],
        'cost_quadratic': [prices[g] * curves[g] for g in range(h)],
        'line_rating': [rating] + [0.0] * (m - 1),
        'limited_lines': [0] if rating == demand else [],
        'feasibility_witness': {'voltage': [[vk.real, vk.imag] for vk in v], 'real_output': p, 'reactive_output': q}
    })
    return data


def _power_terms(n, base, u, row):
    # Each current-row column contributes base*conj(a)*X[u,i] exactly once.
    real_terms, reactive_terms = [], []
    for col, a in row.items():
        i = int(col)
        weight = base * a.conjugate()
        entries = [[['W', min(u, i), max(u, i)], weight]]
        if i != u:
            entries.append([['W', i, n + u], 1j * weight])
        for ref, coefficient in entries:
            if coefficient.real:
                real_terms.append([ref, coefficient.real])
            if coefficient.imag:
                reactive_terms.append([ref, coefficient.imag])
    return real_terms, reactive_terms


def build_model(data: dict) -> dict:
    n = data['num_buses']
    base = data['base_mva']
    bus_rows, terminals = _network(data)
    matrices = [{'name': 'W', 'size': 2 * n}]
    scalars, rows, objective = [], [], []

    def row(name, terms, lower, upper):
        rows.append({'name': name, 'terms': terms, 'lower': lower, 'upper': upper})

    def equal(name, terms, value):
        row(name, terms, value, value)

    def scalar(name, lower, upper):
        scalars.append({'name': name, 'lower': lower, 'upper': upper})

    for i in range(n):
        equal(f'imdiag_{i}', [[['W', i, n+i], 1.0]], 0.0)
        for j in range(i, n):
            equal(f'copy_{i}_{j}', [[['W', i, j], 1.0], [['W', n+i, n+j], -1.0]], 0.0)
            if i < j:
                equal(f'skew_{i}_{j}', [[['W', i, n+j], 1.0], [['W', j, n+i], 1.0]], 0.0)

    at_bus = [[] for k in range(n)]
    for g in range(data['num_generators']):
        at_bus[data['generator_bus'][g]].append(g)
        p, q, t = f'p_{g}', f'q_{g}', f't_{g}'
        scalar(p, float(data['real_min'][g]), float(data['real_max'][g]))
        scalar(q, float(data['reactive_min'][g]), float(data['reactive_max'][g]))
        alpha = float(data['cost_quadratic'][g])
        beta = float(data['cost_linear'][g])
        if alpha == 0.0:
            objective.append([p, beta])
            continue
        scalar(t, None, None)
        objective.append([t, 1.0])
        c = f'C_{g}'
        matrices.append({'name': c, 'size': 2})
        equal(f'cost_{g}_0_0', [[[c, 0, 0], 1.0]], 1.0)
        equal(f'cost_{g}_0_1', [[[c, 0, 1], 1.0], [p, -math.sqrt(2.0 * alpha)]], 0.0)
        equal(f'cost_{g}_1_1', [[[c, 1, 1], 1.0], [t, -2.0], [p, 2.0 * beta]], 0.0)

    for k, admittance in enumerate(bus_rows):
        real, reactive = _power_terms(n, base, k, admittance)
        real.extend([[f'p_{g}', -1.0] for g in at_bus[k]])
        reactive.extend([[f'q_{g}', -1.0] for g in at_bus[k]])
        equal(f'active_{k}', real, -float(data['real_demand'][k]))
        equal(f'reactive_{k}', reactive, -float(data['reactive_demand'][k]))
        row(f'voltage_{k}', [[['W', k, k], 1.0]], data['voltage_min'][k]**2.0, data['voltage_max'][k]**2.0)

    for ell in data['limited_lines']:
        rating = float(data['line_rating'][ell])
        for end, u in enumerate(data['line_endpoints'][ell]):
            real, reactive = _power_terms(n, base, u, terminals[ell][end])
            block = f'L_{ell}_{end}'
            matrices.append({'name': block, 'size': 2})
            prefix = f'flow_{ell}_{end}'
            equal(prefix + '_0_0', [[[block, 0, 0], 1.0]] + [[r, -a] for r, a in real], rating)
            equal(prefix + '_0_1', [[[block, 0, 1], 1.0]] + [[r, -a] for r, a in reactive], 0.0)
            equal(prefix + '_1_1', [[[block, 1, 1], 1.0]] + real, rating)

    return {'sense': 'minimize', 'matrices': matrices, 'scalars': scalars,
            'objective': {'constant': 0.0, 'terms': objective}, 'constraints': rows}
