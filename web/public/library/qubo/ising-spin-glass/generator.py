import math
import random
from pyscipopt import Model, quicksum
from pyscipopt.recipes.nonlinear import set_nonlinear_objective


parameter_schema = [
    {'name': 'num_sites', 'type': 'integer', 'default': 300, 'minimum': 12, 'maximum': 2400, 'role': 'size', 'description': 'Number of spin sites on the ring.'},
    {'name': 'steeper_decay', 'type': 'boolean', 'default': False, 'minimum': False, 'maximum': True, 'role': 'data', 'description': 'Select exponent 3.0 when true and 2.5 when false.'}
]

DATA_FIELDS = {
    'num_sites': 'Integer count of spin sites on the ring.',
    'sites': 'Site identifiers 1 through num_sites in cyclic order, with site i at angle 2*pi*(i-1)/num_sites radians.',
    'couplings': 'Records [i, j, w] in lexicographic endpoint order, one per nonzero interaction with i < j. The signed integer w is in scaled coupling units and omitted pairs have weight zero.',
    'sigma': 'Dimensionless exponent of the inverse power law for interaction strength.',
    'coupling_scale': 'Positive number of scaled coupling units per unit of physical coupling strength, with lengths measured in nearest-neighbor chords.',
    'disorder': 'Entry disorder[i-1][j-i-1] is the dimensionless standard Gaussian amplitude for sites i < j, including pairs with zero rounded weight.'
}

SOLUTION_FIELDS = {
    'x': 'Binary vector in cyclic order. Entry x[i-1] gives the spin at site i, with 0 denoting spin -1 and 1 denoting spin +1.'
}


def _chord_powers(n, sigma):
    unit = math.sin(math.pi / n)
    return [(math.sin(math.pi * d / n) / unit) ** sigma for d in range(n // 2 + 1)]


def _reference_scale():
    n = 300
    powers = _chord_powers(n, 2.5)
    thresholds = [p / (2.0 * math.sqrt(2.0)) for p in powers[1:]]
    # Each separation occurs n times except the diameter, which occurs n/2 times.
    counts = [n] * (n // 2 - 1) + [n // 2]
    low = 0.0
    high = 4.0 * powers[-1]
    for _ in range(64):
        scale = (low + high) / 2.0
        expected = math.fsum(count * math.erfc(t / scale) for count, t in zip(counts, thresholds))
        if expected < 34576:
            low = scale
        else:
            high = scale
    return (low + high) / 2.0


def _round_weight(value):
    magnitude = abs(value)
    whole = int(magnitude)
    rounded = whole + int(magnitude - whole >= 0.5)
    return -rounded if value < 0.0 else rounded


def generate_data(seed: int, profile: dict) -> dict:
    n = int(profile['num_sites'])
    sigma = 3.0 if profile['steeper_decay'] else 2.5
    sites = list(range(1, n + 1))
    witness = {f'x_{i}': 0 for i in sites}
    rng = random.Random(seed)
    scale = _reference_scale()
    powers = _chord_powers(n, sigma)
    disorder = []
    couplings = []
    for i in sites:
        row = [rng.gauss(0.0, 1.0) for _ in range(n - i)]
        disorder.append(row)
        for j, amplitude in enumerate(row, start=i + 1):
            gap = j - i
            distance_power = powers[min(gap, n - gap)]
            weight = _round_weight(scale * (amplitude / distance_power))
            if weight:
                couplings.append([i, j, weight])
    return {'num_sites': n, 'sites': sites, 'couplings': couplings, 'sigma': sigma,
            'coupling_scale': scale, 'disorder': disorder, 'feasibility_witness': witness}


def build_model(data: dict) -> Model:
    model = Model('IsingRing')
    x = {i: model.addVar(name=f'x_{i}', vtype='B', lb=0, ub=1) for i in data['sites']}
    linear_coefficients = [0] * data['num_sites']
    products = []
    for i, j, w in data['couplings']:
        linear_coefficients[i - 1] += w
        linear_coefficients[j - 1] += w
        products.append((-2 * w) * x[i] * x[j])
    linear = quicksum(linear_coefficients[i - 1] * x[i] for i in data['sites'])
    cut = linear + quicksum(products)
    set_nonlinear_objective(model, cut, 'maximize')
    return model


def solution_from_model(data, values) -> dict:
    return {'x': [int(round(values[f'x_{i}'])) for i in data['sites']]}


def model_from_solution(data, solution) -> dict:
    return {f'x_{i}': solution['x'][i - 1] for i in data['sites']}
