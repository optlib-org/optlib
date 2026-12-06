import math
import random
import pyscipopt


parameter_schema = [
    {'name': 'surface_columns', 'type': 'integer', 'default': 625, 'minimum': 9, 'maximum': 5000, 'role': 'size', 'description': 'Number of footprint cells, each containing ten blocks stacked vertically.'},
    {'name': 'capacity_scale', 'type': 'number', 'default': 1.0, 'minimum': 0.35, 'maximum': 2.5, 'role': 'difficulty', 'description': 'Multiplier on the available period workload of each resource.'}
]

DATA_FIELDS = {
    'num_blocks': 'Count of equal cubic mine blocks, numbered from zero in depth, y, x order.',
    'num_resources': 'Count of separately budgeted period workloads, numbered from zero.',
    'block_coordinates': 'Entry b is [x, y, depth] at the center of block b in block widths, with depth increasing downward.',
    'block_values': 'Entry b is the signed net value in period monetary units of extracting block b at its fixed destination.',
    'precedence_arcs': 'Each entry [p, b] gives the IDs of an immediate overlying predecessor p and its dependent block b.',
    'resource_use': 'Entry [r][b] is the whole-block workload for extracting and handling block b in units of resource r.',
    'resource_capacities': 'Entry r is the available period workload in units of resource r.',
    'survey': 'Nodes in depth, y, x order, each stored as [x, y, depth, readings] with coordinates in block widths and ten dimensionless readings ordered by mineralization, drilling resistance, then workloads 0 through 7.',
    'block_economics': 'Entry b is [ore tonnes, waste tonnes, contained payable mineral kg before recovery, whole-block extraction cost in monetary units, fixed destination plant or dump].'
}

SOLUTION_FIELDS = {
    'extract_block': 'Entry b is 1 if the whole of block b is extracted in the period and 0 if it stays in place.'
}


def _axis_weights(position, spacing):
    lower, offset = divmod(position, spacing)
    if offset == 0:
        return [[lower, spacing]]
    return [[lower, spacing - offset], [lower + 1, offset]]


def _survey_fields(rng, width, height, coordinates):
    nx = (width - 1 + 3) // 4 + 1
    ny = (height - 1 + 3) // 4 + 1
    survey = [[4 * i, 4 * j, 3 * k, [rng.random() for field in range(10)]]
              for k in range(4) for j in range(ny) for i in range(nx)]
    fields = []
    for x, y, depth in coordinates:
        readings = [0.0] * 10
        for k, wz in _axis_weights(depth, 3):
            for j, wy in _axis_weights(y, 4):
                for i, wx in _axis_weights(x, 4):
                    node = survey[(k * ny + j) * nx + i][3]
                    weight = wx * wy * wz / 48
                    for field in range(10):
                        readings[field] += weight * node[field]
        fields.append(readings)
    return survey, fields


def _magnitude(rank, count):
    probabilities = [0, 5, 25, 50, 75, 95, 100]
    magnitudes = [1, 8, 37, 90, 175, 319, 477]
    numerator, denominator = (50, 1) if count == 1 else (100 * rank, count - 1)
    for i in range(1, len(probabilities)):
        if numerator <= probabilities[i] * denominator:
            left = probabilities[i - 1]
            fraction = (numerator - left * denominator) / ((probabilities[i] - left) * denominator)
            return magnitudes[i - 1] + fraction * (magnitudes[i] - magnitudes[i - 1])


def _economics(fields):
    n = len(fields)
    ore_order = sorted(range(n), key=lambda b: (fields[b][0], b))
    marginal_count = round(38 * n / 6250)
    barren_count = round((n - marginal_count) * 0.4261)
    economic_start = barren_count + marginal_count
    barren = sorted(ore_order[:barren_count], key=lambda b: (fields[b][1], b))
    records = [None] * n
    for rank, b in enumerate(barren):
        records[b] = [0, 100, 0, round(_magnitude(rank, barren_count))]
    for b in ore_order[barren_count:economic_start]:
        records[b] = [100, 0, 57 / 9, 32]
    for rank, b in enumerate(ore_order[economic_start:]):
        mineral_kg = (57 + _magnitude(rank, n - economic_start)) / 9
        records[b] = [100, 0, mineral_kg, 32]
    values = []
    for record in records:
        sales = 9 * record[2]
        plant = sales > 25
        record.append('plant' if plant else 'dump')
        net = (sales - 25 if plant else 0) - record[3]
        values.append(round(net))
    return records, values


def generate_data(seed: int, profile: dict) -> dict:
    columns = int(profile['surface_columns'])
    scale = float(profile['capacity_scale'])
    n = 10 * columns
    width = math.isqrt(columns - 1) + 1
    height = (columns + width - 1) // width
    coordinates = [[cell % width, cell // width, z] for z in range(10) for cell in range(columns)]
    witness = {f'x_{b}': 0 for b in range(n)}
    arcs = []
    for b in range(columns, n):
        x, y, z = coordinates[b]
        for py in range(max(0, y - 1), min(height, y + 2)):
            for px in range(max(0, x - 1), min(width, x + 2)):
                cell = py * width + px
                if cell < columns:
                    arcs.append([(z - 1) * columns + cell, b])
    survey, fields = _survey_fields(random.Random(seed), width, height, coordinates)
    records, values = _economics(fields)
    workloads = []
    for r in range(8):
        order = sorted(range(n), key=lambda b: (fields[b][2 + r], b))
        row = [0] * n
        for rank, b in enumerate(order):
            tonnes = records[b][0] + records[b][1]
            row[b] = round(4094 * tonnes * rank / (100 * (n - 1)))
        workloads.append(row)
    capacity = round(2144000 * (n / 6250) * scale)
    return {'num_blocks': n, 'num_resources': 8, 'block_coordinates': coordinates,
            'block_values': values, 'precedence_arcs': arcs, 'resource_use': workloads,
            'resource_capacities': [capacity] * 8, 'survey': survey,
            'block_economics': records, 'feasibility_witness': witness}


def build_model(data: dict) -> pyscipopt.Model:
    model = pyscipopt.Model('pit')
    blocks = range(data['num_blocks'])
    x = [model.addVar(name=f'x_{b}', vtype='B', lb=0, ub=1) for b in blocks]
    for p, b in data['precedence_arcs']:
        model.addCons(x[b] <= x[p], name=f'precedence_{p}_{b}')
    for r in range(data['num_resources']):
        row = data['resource_use'][r]
        terms = [row[b] * x[b] for b in blocks if row[b]]
        if terms:
            model.addCons(pyscipopt.quicksum(terms) <= data['resource_capacities'][r], name=f'capacity_{r}')
    model.setObjective(pyscipopt.quicksum(data['block_values'][b] * x[b] for b in blocks), 'maximize')
    return model


def solution_from_model(data, values) -> dict:
    return {'extract_block': [round(values[f'x_{b}']) for b in range(data['num_blocks'])]}


def model_from_solution(data, solution) -> dict:
    return {f'x_{b}': int(solution['extract_block'][b]) for b in range(data['num_blocks'])}
