import math


parameter_schema = [
    {'name': 'free_joint_budget', 'type': 'integer', 'default': 48,
     'minimum': 48, 'maximum': 1024, 'role': 'size',
     'description': 'Target number of joints outside the clamped column, rounded down to complete columns after choosing the row count.'}
]

DATA_FIELDS = {
    'node_coordinates': 'node_coordinates[p][s] gives joint p in length units along x (s=0) or y (s=1). Zero-based nodes run bottom to top within columns and columns run left to right.',
    'bar_endpoints': 'bar_endpoints[i] gives the two zero-based joint indices of candidate bar i, smaller first. Pairs are in lexicographic order.',
    'fixed_dofs': 'fixed_dofs[k] gives a [node, axis] pair with zero prescribed displacement in length units, ordered by node then axis (0 for x, 1 for y).',
    'load_vector': 'load_vector[j] gives the applied force in force units at free coordinate j, in node order with x before y and fixed coordinates omitted.',
    'young_modulus': 'Common Young modulus of every candidate bar in force per unit area.',
    'compliance_bound': 'Maximum permitted load times equilibrium displacement in force times length.'
}

SOLUTION_FIELDS = {
    'bar_volumes': 'bar_volumes[i] is scalar t_i, the nonnegative material volume of candidate bar i in cubic length units, in bar_endpoints order. Zero volume omits the bar.'
}


def generate_data(seed: int, profile: dict) -> dict:
    """Reconstruct the prescribed cantilever deterministically for every seed.

    The task fixes the domain, supports, tip load magnitude, modulus and bound.
    Reconstruction choices are the budget-to-grid rule, six-decimal coordinates,
    node and bar ordering, and a downward load. Omitting vertical bars wholly
    inside the clamp gives the prescribed bar count.
    """
    budget = int(profile['free_joint_budget'])
    target_rows = (1.0 + math.sqrt(1.0 + budget / 2.0)) / 2.0
    rows = 2 * math.floor(target_rows / 2.0) + 1
    bays = budget // rows
    coordinates = [[round(8.0 * c / bays, 6), round(r / (rows - 1), 6)]
                   for c in range(bays + 1) for r in range(rows)]
    bars = []
    for c in range(bays):
        for r in range(rows):
            left = c * rows + r
            right = left + rows
            bars.append([left, right])
            if r + 1 < rows:
                bars.append([right, right + 1])
                bars.append([left, right + 1])
                bars.append([left + 1, right])
    bars.sort()
    fixed = [[r, axis] for r in range(rows) for axis in range(2)]
    load = [0.0] * (2 * bays * rows)
    tip_node = bays * rows + rows // 2
    load[2 * (tip_node - rows) + 1] = -1.0
    # Each free joint has two independent bar directions to the preceding column.
    # Positive volumes thus give positive definite reduced stiffness. Uniformly
    # increasing those volumes reduces compliance to any positive bound.
    return {'node_coordinates': coordinates, 'bar_endpoints': bars,
            'fixed_dofs': fixed, 'load_vector': load,
            'young_modulus': 1.0, 'compliance_bound': 0.5}


def _entry_row(name, i, j, value):
    return {'name': f'{name}_{i}_{j}', 'terms': [[['S', i, j], 1.0]],
            'lower': value, 'upper': value}


def build_model(data: dict) -> dict:
    coordinates = data['node_coordinates']
    load = data['load_vector']
    order = len(load) + 1
    fixed = {2 * p + axis for p, axis in data['fixed_dofs']}
    # Index zero is the compliance coordinate. Free displacement indices start at one.
    free_index = {dof: i for i, dof in enumerate(
        (k for k in range(2 * len(coordinates)) if k not in fixed), start=1)}
    stiffness = [{} for _ in range(order)]
    scalars = []
    objective = []
    for bar, (p, q) in enumerate(data['bar_endpoints']):
        name = f't_{bar}'
        scalars.append({'name': name, 'lower': 0.0, 'upper': None})
        objective.append([name, 1.0])
        dx = coordinates[q][0] - coordinates[p][0]
        dy = coordinates[q][1] - coordinates[p][1]
        length = math.hypot(dx, dy)
        direction = [dx / length, dy / length]
        scale = data['young_modulus'] / (length * length)
        components = []
        for node, sign in ((p, -1.0), (q, 1.0)):
            for axis, cosine in enumerate(direction):
                index = free_index.get(2 * node + axis)
                if index is not None and cosine != 0.0:
                    components.append([index, sign * cosine])
        # Endpoint and axis order place the retained components in increasing index order.
        for offset, (i, gi) in enumerate(components):
            for j, gj in components[offset:]:
                stiffness[i].setdefault(j, []).append([name, -scale * gi * gj])

    constraints = [_entry_row('bound', 0, 0, data['compliance_bound'])]
    for j, force in enumerate(load, start=1):
        constraints.append(_entry_row('load', 0, j, force))
    for i in range(1, order):
        for j in range(i, order):
            row = _entry_row('stiff', i, j, 0.0)
            if j in stiffness[i]:
                row['terms'].extend(stiffness[i][j])
            constraints.append(row)
    return {'sense': 'minimize', 'matrices': [{'name': 'S', 'size': order}],
            'scalars': scalars, 'objective': {'constant': 0.0, 'terms': objective},
            'constraints': constraints}
