import math
import random


parameter_schema = [
    {'name': 'pixel_budget', 'type': 'integer', 'default': 1024, 'minimum': 64, 'maximum': 10000, 'role': 'size', 'description': 'Target pixel count at the reference aspect ratio.'},
    {'name': 'image_kind', 'type': 'string', 'default': 'arrow_bar', 'enum': ['arrow_bar', 'iceland', 'checkerboard'], 'role': 'data', 'description': 'Synthetic image and corruption protocol.'},
    {'name': 'noise_multiplier', 'type': 'number', 'default': 1.0, 'minimum': 0.5, 'maximum': 1.4, 'role': 'difficulty', 'description': 'Multiplier on the baseline fraction of corrupted pixels.'}
]

DATA_FIELDS = {
    'height': 'Number of pixel rows in the image.',
    'width': 'Number of pixel columns in the image.',
    'noisy_grey_values': 'Dimensionless observed intensity in [-1,1] at each zero-based [row][column], from top left.',
    'grid_edges': 'Lexicographically ordered list of side-adjacent pixel pairs [i,j] with i < j, numbered from 1 in row-major order.',
    'smoothness_weight': 'Smoothness weight in normalized intensity units. Each disagreeing binary pair costs twice this value.',
    'image_kind': 'Scene and noise protocol identifier. The arrow_bar scene uses uniform replacement, and iceland and checkerboard use binary flips.',
    'clean_grey_values': 'Clean 8-bit integer grey level at each zero-based [row][column], from top left, before corruption.',
    'corrupted_pixels': 'Increasing list of one-based row-major pixel indices selected for corruption, including replacements equal to the clean level.'
}

SOLUTION_FIELDS = {
    'lifted_matrix': 'X is the dimensionless symmetric PSD matrix of order height*width+1. Index 0 is the homogenizing node. X[0,i] relaxes pixel i\'s signed label and X[i,j] relaxes the product of two labels, with pixels numbered from 1 in row-major order.'
}

# Reference height, width, smoothness weight and baseline corruption percentage.
SCENES = {
    'arrow_bar': [93, 98, 3.0, 70],
    'iceland': [78, 104, 2.0, 20],
    'checkerboard': [63, 63, 1.5, 20]
}


def _clean_level(kind, r, c, h, w):
    if kind == 'checkerboard':
        return 255 * ((r // 8 + c // 8) % 2)

    # The normalized pixel center in thousandths is (u/w, v/h).
    u = 500 * (2 * c + 1)
    v = 500 * (2 * r + 1)
    if kind == 'arrow_bar':
        offset = abs(v - 380 * h)
        shaft = 100 * w <= u <= 550 * w and offset <= 70 * h
        head = (550 * w <= u <= 900 * w and
                5 * w * offset <= 3 * h * (900 * w - u))
        bar = 180 * w <= u <= 820 * w and 720 * h <= v <= 840 * h
        return 220 if shaft or head or bar else 0

    for cx, cy, rx, ry in [(540, 550, 360, 260), (280, 340, 140, 140), (210, 520, 150, 35)]:
        dx = u - cx * w
        dy = v - cy * h
        a = rx * w
        b = ry * h
        if (dx * b) ** 2 + (dy * a) ** 2 <= (a * b) ** 2:
            return 255
    return 0


def generate_data(seed: int, profile: dict) -> dict:
    budget = int(profile['pixel_budget'])
    kind = profile['image_kind']
    multiplier = float(profile['noise_multiplier'])
    ref_h, ref_w, weight, percent = SCENES[kind]
    h = math.floor(math.sqrt(budget * ref_h / ref_w) + 0.5)
    w = budget // h
    n = h * w
    clean = [[_clean_level(kind, r, c, h, w) for c in range(w)] for r in range(h)]

    # Round the decimal noise count to the nearest pixel, with exact half counts rounded up.
    whole, _, fraction = str(multiplier).partition('.')
    denominator = 100 * 10 ** len(fraction)
    numerator = n * percent * int(whole + fraction)
    count = (2 * numerator + denominator) // (2 * denominator)
    rng = random.Random(seed)
    corrupted = sorted(rng.sample(range(1, n + 1), count))
    observed = [[2.0 * level / 255.0 - 1.0 for level in row] for row in clean]
    for i in corrupted:
        r, c = divmod(i - 1, w)
        level = rng.randint(35, 255) if kind == 'arrow_bar' else 255 - clean[r][c]
        observed[r][c] = 2.0 * level / 255.0 - 1.0

    edges = []
    for r in range(h):
        for c in range(w):
            i = 1 + r * w + c
            if c + 1 < w:
                edges.append([i, i + 1])
            if r + 1 < h:
                edges.append([i, i + w])
    return {'height': h, 'width': w, 'noisy_grey_values': observed,
            'grid_edges': edges, 'smoothness_weight': weight, 'image_kind': kind,
            'clean_grey_values': clean, 'corrupted_pixels': corrupted}


def build_model(data: dict) -> dict:
    w = data['width']
    n = data['height'] * w
    observed = data['noisy_grey_values']
    edges = data['grid_edges']
    weight = float(data['smoothness_weight'])
    constant = n + math.fsum(g * g for row in observed for g in row) + weight * len(edges)
    terms = [[['X', 0, 1 + r * w + c], -2.0 * g]
             for r, row in enumerate(observed) for c, g in enumerate(row) if g != 0.0]
    if weight != 0.0:
        terms.extend([[['X', i, j], -weight] for i, j in edges])
    constraints = [
        {'name': f'diag_{k}', 'terms': [[['X', k, k], 1.0]], 'lower': 1.0, 'upper': 1.0}
        for k in range(n + 1)
    ]
    return {'sense': 'minimize', 'matrices': [{'name': 'X', 'size': n + 1}],
            'scalars': [], 'objective': {'constant': constant, 'terms': terms},
            'constraints': constraints}
