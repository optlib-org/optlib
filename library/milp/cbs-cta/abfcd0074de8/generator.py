import bisect
import random
import pyscipopt


parameter_schema = [
    {'name': 'target_cells', 'type': 'integer', 'default': 11000, 'minimum': 128, 'maximum': 88000, 'role': 'size', 'description': 'Approximate number of distinct cells, including marginals.'},
    {'name': 'mean_rows', 'type': 'integer', 'default': 40, 'minimum': 4, 'maximum': 320, 'role': 'data', 'description': 'Expected number of geographic detail rows per subtable.'},
    {'name': 'tree_depth', 'type': 'integer', 'default': 4, 'minimum': 1, 'maximum': 8, 'role': 'data', 'description': 'Attained depth in parent-to-child subtable links.'},
    {'name': 'min_expanded', 'type': 'integer', 'default': 1, 'minimum': 1, 'maximum': 2, 'role': 'data', 'description': 'Minimum number of expanded rows in each subtable below the depth limit.'},
    {'name': 'max_expanded', 'type': 'integer', 'default': 2, 'minimum': 2, 'maximum': 3, 'role': 'data', 'description': 'Maximum number of expanded rows in each subtable below the depth limit.'},
    {'name': 'sensitivity_probability', 'type': 'number', 'default': 0.22, 'minimum': 0.05, 'maximum': 0.45, 'role': 'difficulty', 'description': 'Marginal probability of protection for each cell.'}
]

DATA_FIELDS = {
    'cells': 'cells[i] is the identifier [geography_path, industry_id] at cell position i. Paths contain zero-based local row positions from the territory root []. TOTAL denotes all industries.',
    'original_values': 'original_values[i] is the original turnover at cell i in table units.',
    'relations': 'relations[j] lists [cell_position, signed_coefficient] entries of table equation j. Generated rows have dimensionless coefficient +1 for each contributor and -1 for its marginal.',
    'relation_rhs': 'relation_rhs[j] is the right-hand side of table equation j in table units.',
    'lower_bounds': 'lower_bounds[i] is the lowest permitted released turnover at cell i in table units.',
    'upper_bounds': 'upper_bounds[i] is the highest permitted released turnover at cell i in table units.',
    'sensitive_cells': 'sensitive_cells[k] is the identifier [geography_path, industry_id] of the cell at sensitive position k.',
    'lower_protection_levels': 'lower_protection_levels[k] is the minimum decrease in table units for sensitive position k when downward protection is chosen.',
    'upper_protection_levels': 'upper_protection_levels[k] is the minimum increase in table units for sensitive position k when upward protection is chosen.',
    'cell_weights': 'cell_weights[i] is the information-loss cost per table unit of absolute change at cell i.',
    'subtable_column_ids': 'subtable_column_ids[t][c] is the categorical industry identifier at column c of breadth-first subtable t, excluding TOTAL.',
    'subtable_row_counts': 'subtable_row_counts[t] counts the geographic detail rows directly inside breadth-first subtable t.',
    'hierarchical_rows_per_subtable': 'hierarchical_rows_per_subtable[t] counts the rows of breadth-first subtable t expanded into child subtables.',
    'leaf_geography_ranks': 'leaf_geography_ranks[l] is the unitless market-size rank of leaf geography l, ordered by first appearance of leaf paths in cells.',
    'industry_ranks': 'industry_ranks[c] is the unitless turnover-scale rank of the industry at categorical column position c.'
}

SOLUTION_FIELDS = {
    'released_values': 'released_values[i] is published real turnover in table units at cell position i.',
    'protection_directions': 'protection_directions[k] is the binary choice for sensitive position k, with 0 for a decrease and 1 for an increase.'
}


def _hierarchy(rng, mean, depth, minimum, maximum):
    paths = [[]]
    children = [[]]
    row_counts = []
    expansion_counts = []
    tables = [0]
    for level in range(depth + 1):
        next_tables = []
        for parent in tables:
            count = rng.randint(mean - 1, mean + 1)
            first = len(paths)
            rows = list(range(first, first + count))
            children[parent] = rows
            for local_row in range(count):
                paths.append(paths[parent] + [local_row])
                children.append([])
            expanded_count = 0
            if level < depth:
                order = rows.copy()
                rng.shuffle(order)
                expanded_count = rng.randint(minimum, maximum)
                # A fixed block of positions in a uniform permutation gives a uniform subset.
                # The range width shifts the block when an expansion limit changes.
                start = maximum - minimum
                expanded = [order[(start + j) % count] for j in range(expanded_count)]
                next_tables.extend(sorted(expanded))
            row_counts.append(count)
            expansion_counts.append(expanded_count)
        tables = next_tables
    return paths, children, row_counts, expansion_counts


def generate_data(seed: int, profile: dict) -> dict:
    rng = random.Random(seed)
    target = int(profile['target_cells'])
    paths, children, row_counts, expansion_counts = _hierarchy(
        rng, int(profile['mean_rows']), int(profile['tree_depth']),
        int(profile['min_expanded']), int(profile['max_expanded'])
    )
    probability = float(profile['sensitivity_probability'])
    column_count = max(2, round(target / len(paths)) - 1)
    industries = [f'I{c}' for c in range(column_count)]
    labels = industries + ['TOTAL']
    width = len(labels)
    cells = [[path, label] for path in paths for label in labels]
    original = [0] * len(cells)
    leaves = [g for g, rows in enumerate(children) if not rows]
    leaf_ranks = [rng.random() for g in leaves]
    industry_ranks = [rng.random() for c in industries]
    thresholds = [0.06, 0.11, 0.25, 0.50, 0.59, 0.82, 0.95, 0.995]
    magnitudes = [1, 3, 8, 30, 59, 97, 123, 194, 213]
    for g, rank in zip(leaves, leaf_ranks):
        for c, industry_rank in enumerate(industry_ranks):
            t = rank + industry_rank
            percentile = t * t / 2 if t <= 1 else 1 - (2 - t) ** 2 / 2
            original[g * width + c] = magnitudes[bisect.bisect_right(thresholds, percentile)]

    relations = []
    for g in reversed(range(len(paths))):
        base = g * width
        rows = children[g]
        if rows:
            for c in range(width):
                contributors = [child * width + c for child in rows]
                original[base + c] = sum(original[i] for i in contributors)
                relations.append([[i, 1] for i in contributors] + [[base + c, -1]])
        total = base + column_count
        original[total] = sum(original[base:total])
        relations.append([[i, 1] for i in range(base, total)] + [[total, -1]])

    n = len(cells)
    expected = n * probability
    count = int(expected) + int(rng.random() < expected - int(expected))
    sensitive = sorted(rng.sample(range(n), count))
    release = [1.25 * a for a in original]
    levels = [0.16104 * min(original[i], 213) for i in sensitive]
    data = {
        'cells': cells,
        'original_values': original,
        'relations': relations,
        'relation_rhs': [0] * len(relations),
        'lower_bounds': [0] * n,
        'upper_bounds': [max(161040, r) for r in release],
        'sensitive_cells': [cells[i] for i in sensitive],
        'lower_protection_levels': levels,
        'upper_protection_levels': levels.copy(),
        'cell_weights': [1.0 / a for a in original],
        'subtable_column_ids': [industries.copy() for count_in_table in row_counts],
        'subtable_row_counts': row_counts,
        'hierarchical_rows_per_subtable': expansion_counts,
        'leaf_geography_ranks': leaf_ranks,
        'industry_ranks': industry_ranks
    }
    # Scaling the original table preserves its homogeneous equations. Every planted
    # increase is a/4, which exceeds the required 0.16104 * min(a, 213).
    data['feasibility_witness'] = model_from_solution(data, {
        'released_values': release, 'protection_directions': [1] * len(sensitive)
    })
    return data


def build_model(data: dict) -> pyscipopt.Model:
    model = pyscipopt.Model('cta')
    a = data['original_values']
    up = [u - v for u, v in zip(data['upper_bounds'], a)]
    down = [v - lower for v, lower in zip(a, data['lower_bounds'])]
    p = [model.addVar(name=f'p_{i}', vtype='C', lb=0, ub=cap) for i, cap in enumerate(up)]
    q = [model.addVar(name=f'q_{i}', vtype='C', lb=0, ub=cap) for i, cap in enumerate(down)]
    for j, row in enumerate(data['relations']):
        terms = [coef * (p[i] - q[i]) for i, coef in row]
        if terms:
            rhs = data['relation_rhs'][j] - sum(coef * a[i] for i, coef in row)
            model.addCons(pyscipopt.quicksum(terms) == rhs, name=f'balance_{j}')
    positions = {str(cell): i for i, cell in enumerate(data['cells'])}
    for k, cell in enumerate(data['sensitive_cells']):
        i = positions[str(cell)]
        y = model.addVar(name=f'y_{k}', vtype='B', lb=0, ub=1)
        model.addCons(p[i] >= data['upper_protection_levels'][k] * y, name=f'upperprotection_{k}')
        model.addCons(p[i] <= up[i] * y, name=f'uppercapacity_{k}')
        model.addCons(q[i] >= data['lower_protection_levels'][k] * (1 - y), name=f'lowerprotection_{k}')
        model.addCons(q[i] <= down[i] * (1 - y), name=f'lowercapacity_{k}')
    cost = pyscipopt.quicksum(w * (p[i] + q[i]) for i, w in enumerate(data['cell_weights']))
    model.setObjective(cost, 'minimize')
    return model


def solution_from_model(data, values) -> dict:
    return {
        'released_values': [a + (values[f'p_{i}'] - values[f'q_{i}']) for i, a in enumerate(data['original_values'])],
        'protection_directions': [int(round(values[f'y_{k}'])) for k in range(len(data['sensitive_cells']))]
    }


def model_from_solution(data, solution) -> dict:
    values = {}
    for i, a in enumerate(data['original_values']):
        change = solution['released_values'][i] - a
        values[f'p_{i}'] = max(change, 0)
        values[f'q_{i}'] = max(-change, 0)
    for k, direction in enumerate(solution['protection_directions']):
        values[f'y_{k}'] = direction
    return values
