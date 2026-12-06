"""Full lifted Potts SDP for synthetic diamond and texture images.

The task specifies the diamond prototype gaps and neighbour weights, and the
texture label count and weight. The scene geometry, absolute grey-level origin,
noise, and oriented texture channels are synthetic. Texture uses axial neighbours
and squared Euclidean mismatch across equally scaled channels.
"""
import math
import random


parameter_schema = [
    {'name': 'pixel_budget', 'type': 'integer', 'default': 169, 'minimum': 16, 'maximum': 1369, 'role': 'size', 'description': 'Target number of pixels before rounding to whole grid dimensions.'},
    {'name': 'texture', 'type': 'boolean', 'default': False, 'minimum': False, 'maximum': True, 'role': 'data', 'description': 'True selects a three-label striped texture. False selects a four-label grey diamond.'}
]

DATA_FIELDS = {
    'grid_height': 'H, the number of pixel rows. Row r runs from 0 at the top to H-1 at the bottom.',
    'grid_width': 'W, the number of pixel columns. Column s runs from 0 at the left to W-1 at the right. The grid contains H*W pixels.',
    'num_labels': 'K, the number of candidate labels per pixel. Label c indexes prototype row c, with c running from 0 through K-1.',
    'feature_dimension': 'D, the number of components per observation and per prototype. Diamond has one grey-level component and texture has three equally scaled energy components.',
    'pixel_features': 'pixel_features[r][s][k] is the measured value of component k at row r and column s, pixel p=r*W+s. Diamond stores a raw integer grey level at k=0. Texture stores synthetic filter energies at orientations 0, pi/3 and 2*pi/3 radians in that order.',
    'label_prototypes': 'label_prototypes[c][k] is the reference value of component k for label c in the observation units and channel order. Diamond labels have grey levels 40, 74, 139 and 201 in order. Texture label c has energy 1.5 in channel c and 0.5 elsewhere. Mismatch is the sum of squared component differences with no normalization.',
    'neighbor_pairs': 'neighbor_pairs[e] is the undirected edge [p,q], where p<q are zero-based row-major pixel indices r*W+s. Each edge occurs once. For increasing p, in-bounds row and column offsets are visited in order (0,1), (1,-1), (1,0), (1,1) for diamond and (0,1), (1,0) for texture. Boundaries are open.',
    'potts_weights': 'potts_weights[e] is the entire cost of assigning different labels across neighbor_pairs[e], charged once per undirected edge in squared grey-level or squared texture-energy units. Matching labels cost zero. Diamond axial edges cost 0.01 and diagonal edges cost 0.01/sqrt(2). Texture axial edges cost 0.06.',
    'scene_center': 'scene_center[0] and scene_center[1] are the synthetic diamond centre or curved-band reference point in dimensionless row and column coordinates measured from the top-left image boundary. Pixel (r,s) is centred at ((r+0.5)/H,(s+0.5)/W).'
}

SOLUTION_FIELDS = {
    'lifted_label_matrix': 'Symmetric PSD matrix Y of order 1+HWK. Index 0 is the constant coordinate. For i=1+pK+c and j=1+qK+d, Y[0,i] is the possibly fractional indicator for pixel p and label c, and Y[i,j] is the pair moment for (p,c) and (q,d).'
}


def generate_data(seed: int, profile: dict) -> dict:
    rng = random.Random(seed)
    budget = int(profile['pixel_budget'])
    texture = profile['texture']
    if texture:
        height = math.isqrt((2 * budget) // 3)
        width = budget // height
        prototypes = [[1.5 if k == c else 0.5 for k in range(3)] for c in range(3)]
    else:
        height = width = math.isqrt(budget)
        prototypes = [[40]]
        for gap in [34, 65, 62]:
            prototypes.append([prototypes[-1][0] + gap])

    center = [rng.uniform(0.45, 0.55) for _ in range(2)]
    ys = [(r + 0.5) / height for r in range(height)]
    zs = [(s + 0.5) / width for s in range(width)]
    labels = []
    for y in ys:
        if texture:
            bend = 0.10 * math.sin(2 * math.pi * (y - center[0]))
            labels.append([math.floor(6 * (z - center[1] + bend)) % 3 for z in zs])
        else:
            distances = [abs(y - center[0]) + abs(z - center[1]) for z in zs]
            labels.append([sum(t > threshold for threshold in [0.21, 0.43, 0.65]) for t in distances])

    features = []
    for r, y in enumerate(ys):
        row = []
        for s, z in enumerate(zs):
            c = labels[r][s]
            if texture:
                theta = c * math.pi / 3
                phase = 8 * math.pi * (z * math.cos(theta) + y * math.sin(theta))
                modulation = 0.20 * math.cos(phase)
                row.append([rng.uniform(u + modulation - 0.25, u + modulation + 0.25) for u in prototypes[c]])
            else:
                u = prototypes[c][0]
                row.append([rng.randint(u - 32, u + 32)])
        features.append(row)

    if texture:
        stencil = [[0, 1, 0.06], [1, 0, 0.06]]
    else:
        diagonal = 0.01 / math.sqrt(2)
        stencil = [[0, 1, 0.01], [1, -1, diagonal], [1, 0, 0.01], [1, 1, diagonal]]
    pairs = []
    weights = []
    for r in range(height):
        for s in range(width):
            p = r * width + s
            for dr, ds, weight in stencil:
                nr, ns = r + dr, s + ds
                if 0 <= nr < height and 0 <= ns < width:
                    pairs.append([p, nr * width + ns])
                    weights.append(weight)

    return {'grid_height': height, 'grid_width': width, 'num_labels': len(prototypes),
            'feature_dimension': len(prototypes[0]), 'pixel_features': features,
            'label_prototypes': prototypes, 'neighbor_pairs': pairs,
            'potts_weights': weights, 'scene_center': center}


def _term(i, j, coefficient):
    return [['Y', i, j], float(coefficient)]


def _equality(name, terms, value=0.0):
    return {'name': name, 'terms': terms, 'lower': value, 'upper': value}


def build_model(data: dict) -> dict:
    width = data['grid_width']
    pixels = data['grid_height'] * width
    labels = data['num_labels']
    dimension = data['feature_dimension']
    prototypes = data['label_prototypes']
    weights = data['potts_weights']
    objective = [_term(0, 0, math.fsum(weights))]
    constraints = [_equality('norm_0', [_term(0, 0, 1.0)], 1.0)]
    one_label = [_term(0, 0, pixels)]

    for p in range(pixels):
        r, s = divmod(p, width)
        g = data['pixel_features'][r][s]
        first = 1 + p * labels
        last = first + labels - 1
        for c in range(labels):
            i = first + c
            cost = sum((g[k] - prototypes[c][k]) ** 2 for k in range(dimension))
            if cost:
                objective.append(_term(0, i, cost))
            constraints.append(_equality(f'bin_{p}_{c}', [_term(i, i, 1), _term(0, i, -1)]))
            one_label.extend([_term(0, i, -2), _term(i, i, 1)])
            for j in range(i + 1, last + 1):
                one_label.append(_term(i, j, 2))

        # On the exposed face, the last label's Gram vector is v0 minus
        # the sum of the other label vectors. Its first moment gives mass.
        mass = [_term(0, i, 1) for i in range(first, last + 1)]
        constraints.append(_equality(f'mass_{p}', mass, 1.0))
        # Substituting that vector into its binary equation and applying
        # the other binary equations leaves twice this sum of pair moments.
        pairs = [_term(i, j, 1) for i in range(first, last) for j in range(i + 1, last)]
        constraints.append(_equality(f'complement_{p}', pairs))

    constraints.append(_equality('one_label', one_label))
    for e, (p, q) in enumerate(data['neighbor_pairs']):
        first_p, first_q = 1 + p * labels, 1 + q * labels
        last_p, last_q = first_p + labels - 1, first_q + labels - 1
        for c in range(labels):
            objective.append(_term(first_p + c, first_q + c, -weights[e]))
        # The sum over the other labels at either endpoint has Gram vector
        # v0 minus that endpoint's last label vector. Expand their product.
        terms = [_term(0, 0, 1), _term(0, last_p, -1),
                 _term(0, last_q, -1), _term(last_p, last_q, 1)]
        terms.extend(_term(i, j, -1) for i in range(first_p, last_p)
                     for j in range(first_q, last_q))
        constraints.append(_equality(f'edge_complement_{e}_{p}_{q}', terms))

    return {'sense': 'minimize', 'matrices': [{'name': 'Y', 'size': 1 + pixels * labels}],
            'scalars': [], 'objective': {'constant': 0.0, 'terms': objective},
            'constraints': constraints}
