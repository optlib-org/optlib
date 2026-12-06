import math
import random


parameter_schema = [
    {'name': 'num_pixels', 'type': 'integer', 'default': 768, 'minimum': 96, 'maximum': 6144, 'role': 'size', 'description': 'Number of equal-volume pixels. The coil count is the nearest integer to 16 times the cube root of num_pixels/768.'},
    {'name': 'sar_multiplier', 'type': 'number', 'default': 1.0, 'minimum': 0.5, 'maximum': 1.5, 'role': 'difficulty', 'description': 'Ratio of the whole-load SAR limit to the SAR of the reference phase ramp.'}
]

DATA_FIELDS = {
    'num_coils': 'Number of transmit RF coils, indexed counterclockwise starting at the positive x axis.',
    'num_pixels': 'Number of equal-volume head-slice pixels, indexed from the center outward.',
    'head_axes_cm': 'Ellipse semiaxes [x semiaxis, y semiaxis] in centimeters.',
    'coil_xy_cm': 'Coil centers indexed by coil, each given as [x, y] in centimeters.',
    'pixel_xy_cm': 'Pixel centers indexed by pixel, each given as [x, y] in centimeters.',
    'tissue': 'Tissue class at each pixel, in pixel order: brain, skull or scalp.',
    'conductivity': 'Effective tissue conductivity in S/m, indexed by pixel.',
    'mass_density': 'Effective tissue mass density in kg/m^3, indexed by pixel.',
    'coil_attributes': 'Per coil, [B1 gain, B1 phase offset, electric gain, electric phase offset, electric phase slope], in [dimensionless, rad, dimensionless, rad, rad/cm].',
    'field_responses': 'B1 responses indexed by pixel then coil, in normalized B1 units per unit transmit weight. Each [real, imaginary] pair is an entry of the ordinary response row a_i^T.',
    'electric_field': 'Axial electric responses indexed by pixel then coil, each a [real, imaginary] pair in normalized electric-field units per unit transmit weight.',
    'g': 'Hermitian whole-load SAR matrix indexed by row coil then column coil, with [real, imaginary] entries in normalized SAR units per squared transmit-weight unit.',
    'target_magnitude': 'Common target b in normalized B1 magnitude units, equal to the mean pixel magnitude under the reference phase ramp.',
    'sar_limit': 'Upper bound on whole-load average SAR in normalized SAR units.'
}

SOLUTION_FIELDS = {
    'transmit_matrix': 'Matrix Y of order 2n in squared transmit-weight units. For the Hermitian coil-by-coil matrix X = R + jS, its block rows are [R, -S] and [S, R].',
    'max_squared_field_error': 'Scalar t in squared normalized B1 units, equal at optimum to the largest absolute pixel deviation from b squared.'
}


def _phasor(angle):
    return complex(math.cos(angle), math.sin(angle))


def _pair(z):
    return [z.real, z.imag]


def _sar_matrix(electric, conductivity, density):
    n = len(electric[0])
    columns = [[complex(*row[k]) for row in electric] for k in range(n)]
    denominator = 2.0 * sum(density)
    g = [[None] * n for k in range(n)]
    for k in range(n):
        for l in range(k, n):
            z = sum(s * (u.conjugate() * v) for s, u, v in zip(conductivity, columns[k], columns[l])) / denominator
            g[k][l] = _pair(z)
            if k != l:
                g[l][k] = _pair(z.conjugate())
    return g


def generate_data(seed: int, profile: dict) -> dict:
    m = int(profile['num_pixels'])
    multiplier = float(profile['sar_multiplier'])
    n = round(16.0 * (m / 768.0) ** (1.0 / 3.0))
    angles = [math.tau * k / n for k in range(n)]
    ramp = [_phasor(angle) for angle in angles]
    rng = random.Random(seed)
    axes = [rng.uniform(8.0, 9.0), rng.uniform(9.5, 10.5)]
    coils = [_pair(12.0 * w) for w in ramp]
    attributes = [[rng.uniform(0.85, 1.15), rng.uniform(-0.2, 0.2),
                   rng.uniform(0.8, 1.2), rng.uniform(-0.4, 0.4),
                   rng.uniform(0.22, 0.42)] for k in range(n)]
    pixels, tissue, conductivity, density = [], [], [], []
    magnetic, electric = [], []
    magnitude_sum = 0.0
    power_sum = 0.0
    golden_angle = math.pi * (3.0 - math.sqrt(5.0))
    root_n = math.sqrt(n)
    for i in range(m):
        radius = 0.0 if i == 0 else math.sqrt((i + 0.5) / m)
        x = axes[0] * radius * math.cos(i * golden_angle)
        y = axes[1] * radius * math.sin(i * golden_angle)
        pixels.append([x, y])
        if radius <= 0.87:
            label, sigma, mass_density, kappa = 'brain', 0.60, 1040.0, 0.36
        elif radius <= 0.96:
            label, sigma, mass_density, kappa = 'skull', 0.10, 1800.0, 0.22
        else:
            label, sigma, mass_density, kappa = 'scalp', 0.45, 1100.0, 0.30
        tissue.append(label)
        conductivity.append(sigma)
        density.append(mass_density)
        a_row, e_row = [], []
        for k in range(n):
            d = math.hypot(x - coils[k][0], y - coils[k][1])
            decay = 12.0 / (d + 2.0)
            u, delta, v, epsilon, slope = attributes[k]
            a_phase = -angles[k] + delta + kappa * (d - 12.0)
            e_phase = -angles[k] + epsilon + (slope + kappa / 4.0) * (d - 12.0)
            a_row.append(_pair(u * decay / root_n * _phasor(a_phase)))
            e_row.append(_pair(v * decay ** 2 / root_n * _phasor(e_phase)))
        magnetic.append(a_row)
        electric.append(e_row)
        magnitude_sum += abs(sum(complex(*a) * w for a, w in zip(a_row, ramp)))
        power_sum += sigma * abs(sum(complex(*e) * w for e, w in zip(e_row, ramp))) ** 2
    return {
        'num_coils': n, 'num_pixels': m, 'head_axes_cm': axes,
        'coil_xy_cm': coils, 'pixel_xy_cm': pixels, 'tissue': tissue,
        'conductivity': conductivity, 'mass_density': density, 'coil_attributes': attributes,
        'field_responses': magnetic, 'electric_field': electric,
        'g': _sar_matrix(electric, conductivity, density),
        'target_magnitude': magnitude_sum / m,
        'sar_limit': multiplier * power_sum / (2.0 * sum(density))
    }


def _constraint(name, terms, lower, upper):
    return {'name': name, 'terms': terms, 'lower': lower, 'upper': upper}


def _trace_terms(layout, entry):
    terms = []
    for k, l, real_ref, cross_ref in layout:
        z = entry(k, l)
        if k == l:
            terms.append([real_ref, z.real])
        else:
            terms.append([real_ref, 2.0 * z.real])
            terms.append([cross_ref, -2.0 * z.imag])
    return terms


def build_model(data: dict) -> dict:
    n = data['num_coils']
    target_squared = data['target_magnitude'] ** 2
    rows, layout = [], []
    for k in range(n):
        rows.append(_constraint(f'imdiag_{k}', [[['Y', k, n + k], 1.0]], 0.0, 0.0))
        for l in range(k, n):
            real_ref = ['Y', k, l]
            cross_ref = ['Y', k, n + l]
            layout.append([k, l, real_ref, cross_ref])
            rows.append(_constraint(f'real_{k}_{l}', [[real_ref, 1.0], [['Y', n + k, n + l], -1.0]], 0.0, 0.0))
            if k < l:
                rows.append(_constraint(f'skew_{k}_{l}', [[cross_ref, 1.0], [['Y', l, n + k], 1.0]], 0.0, 0.0))
    for i in range(data['num_pixels']):
        a = [complex(*pair) for pair in data['field_responses'][i]]
        terms = _trace_terms(layout, lambda k, l: a[k].conjugate() * a[l])
        rows.append(_constraint(f'field_lo_{i}', terms + [['t', 1.0]], target_squared, None))
        rows.append(_constraint(f'field_hi_{i}', terms + [['t', -1.0]], None, target_squared))
    sar_terms = _trace_terms(layout, lambda k, l: complex(*data['g'][k][l]))
    rows.append(_constraint('sar', sar_terms, None, data['sar_limit']))
    return {
        'sense': 'minimize',
        'matrices': [{'name': 'Y', 'size': 2 * n}],
        'scalars': [{'name': 't', 'lower': 0.0, 'upper': None}],
        'objective': {'constant': 0.0, 'terms': [['t', 1.0]]},
        'constraints': rows
    }
