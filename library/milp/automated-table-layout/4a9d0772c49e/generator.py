import bisect
import math
import random
from pyscipopt import Model, quicksum


DATA_FIELDS = {
    'num_rows': 'Number of table rows, indexed by r from zero.',
    'num_columns': 'Number of table columns, indexed by c from zero.',
    'page_width': 'Available width of the whole table in character positions.',
    'cell_texts': 'cell_texts[r][c] lists the words of cell (r,c) in reading order.',
    'cell_configurations': 'cell_configurations[r][c][k] is [longest line width in character positions, number of lines] for local wrapping k. Greedy wrapping at that width recovers the lines.'
}

SOLUTION_FIELDS = {
    'chosen_configuration': 'chosen_configuration[r][c] is the zero-based local wrapping index selected for cell (r,c).',
    'column_widths': 'column_widths[c] is the largest selected width in column c, in character positions.',
    'row_heights': 'row_heights[r] is the largest selected height in row r, in lines.'
}

_VOCABULARY = [
    ['tin', 'iron', 'zinc', 'steel', 'brass', 'copper', 'nickel', 'silica', 'resin', 'clay', 'carbon', 'alloy'],
    ['cut', 'mill', 'drill', 'grind', 'press', 'roll', 'cast', 'weld', 'polish', 'anneal', 'bend', 'deburr'],
    ['test', 'gauge', 'probe', 'sample', 'scan', 'verify', 'inspect', 'measure', 'record', 'review', 'check', 'audit'],
    ['pack', 'crate', 'label', 'ship', 'load', 'truck', 'rail', 'route', 'depot', 'freight', 'dispatch', 'deliver']
]


def _configurations(words, count, rng):
    # A prefix includes one space per word. Subtract the final space on each line.
    ends = [0]
    for word in words:
        ends.append(ends[-1] + len(word) + 1)
    full_width = ends[-1] - 1
    narrow_width = max(len(word) for word in words)
    pool = []
    for limit in range(narrow_width, full_width + 1):
        start = 0
        longest = 0
        height = 0
        while start < len(words):
            stop = bisect.bisect_right(ends, ends[start] + limit + 1, start + 1) - 1
            longest = max(longest, ends[stop] - ends[start] - 1)
            height += 1
            start = stop
        if longest == limit and (not pool or height < pool[0][1] or limit == narrow_width):
            pool.append([limit, height])

    selected = [pool[0], pool[-1]]
    used_heights = {pool[0][1], 1}
    slots = count - 2
    compact = rng.randint(1, slots - 1) if slots > 1 else rng.randrange(2)
    expanded = slots - compact
    word_pitch = ends[-1] / len(words)
    for places, low, high in [(compact, 2 * word_pitch, 9 * word_pitch),
                              (expanded, 0.20 * full_width, 0.82 * full_width)]:
        for j in range(places):
            target = low + (high - low) * (j + rng.random()) / places
            rect = min((rect for rect in pool if rect[1] not in used_heights),
                       key=lambda rect: (abs(rect[0] - target), rect[0]))
            selected.append(rect)
            used_heights.add(rect[1])
    return sorted(selected)


def _levels(row):
    lowest = max(min(height for _, height in cell) for cell in row)
    return sorted({height for cell in row for _, height in cell if height >= lowest})


def _layout(data, chosen):
    cells = data['cell_configurations']
    picked = [[cell[chosen[r][c]] for c, cell in enumerate(row)] for r, row in enumerate(cells)]
    return {
        'chosen_configuration': chosen,
        'column_widths': [max(row[c][0] for row in picked) for c in range(data['num_columns'])],
        'row_heights': [max(rect[1] for rect in row) for row in picked]
    }


def generate_data(seed: int, profile: dict) -> dict:
    size = int(profile['table_size'])
    count = int(profile['configurations_per_cell'])
    fraction = float(profile['page_fraction'])
    rng = random.Random(seed)
    data = {'num_rows': size, 'num_columns': size, 'cell_texts': [], 'cell_configurations': []}
    chosen = [[0] * size for _ in range(size)]
    for r in range(size):
        base_words = rng.randint(72, 104)
        texts = []
        cells = []
        for c in range(size):
            subject = c % 4
            length = base_words + rng.randint(0, 48)
            words = [rng.choice(_VOCABULARY[subject]) for _ in range(length)]
            texts.append(words)
            cells.append(_configurations(words, count, rng))
        data['cell_texts'].append(texts)
        data['cell_configurations'].append(cells)
    layout = _layout(data, chosen)
    narrow = sum(layout['column_widths'])
    wide = sum(max(row[c][-1][0] for row in data['cell_configurations']) for c in range(size))
    data['page_width'] = narrow + math.floor(fraction * (wide - narrow))
    data['feasibility_witness'] = model_from_solution(data, layout)
    return data


def build_model(data: dict) -> Model:
    cells = data['cell_configurations']
    rows = range(data['num_rows'])
    columns = range(data['num_columns'])
    model = Model('tablelayout')
    upper = [max(w for row in cells for w, _ in row[c]) for c in columns]
    width = [model.addVar(name=f'width_{c}', vtype='C', lb=0, ub=upper[c]) for c in columns]
    a = [[model.addVar(name=f'a_{r}_{c}', vtype='B', lb=0, ub=1) for c in columns] for r in rows]
    row_heights = []
    for r, row in enumerate(cells):
        levels = _levels(row)
        b = {h: model.addVar(name=f'b_{r}_{h}', vtype='B', lb=0, ub=1) for h in levels}
        row_height = quicksum(h * b[h] for h in levels)
        row_heights.append(row_height)
        model.addCons(quicksum(b.values()) == 1, name=f'rowlevel_{r}')
        attaining = {h: [] for h in levels}
        for c, cell in enumerate(row):
            x = [model.addVar(name=f'x_{r}_{c}_{k}', vtype='B', lb=0, ub=1) for k in range(len(cell))]
            model.addCons(quicksum(x) == 1, name=f'choose_{r}_{c}')
            selected_height = quicksum(h * x[k] for k, (_, h) in enumerate(cell))
            selected_width = quicksum(w * x[k] for k, (w, _) in enumerate(cell))
            model.addCons(selected_height <= row_height, name=f'heightfit_{r}_{c}')
            for k, (_, h) in enumerate(cell):
                if h in attaining:
                    attaining[h].append(x[k])
            minimum = {h: min(w for w, d in cell if d <= h) for h in levels}
            model.addCons(width[c] >= quicksum(minimum[h] * b[h] for h in levels), name=f'minimumwidth_{r}_{c}')
            model.addCons(width[c] >= selected_width, name=f'widthfit_{r}_{c}')
            allowance = upper[c] - min(w for w, _ in cell)
            model.addCons(width[c] <= selected_width + allowance * (1 - a[r][c]), name=f'widthattain_{r}_{c}')
        for h, terms in attaining.items():
            if terms:
                model.addCons(quicksum(terms) >= b[h], name=f'heightattain_{r}_{h}')
    for c in columns:
        model.addCons(quicksum(a[r][c] for r in rows) == 1, name=f'designate_{c}')
    model.addCons(quicksum(width) <= data['page_width'], name='page')
    model.setObjective(quicksum(row_heights), 'minimize')
    return model


def solution_from_model(data, values) -> dict:
    chosen = []
    for r, row in enumerate(data['cell_configurations']):
        indices = []
        for c, cell in enumerate(row):
            indices.append(max(range(len(cell)), key=lambda k: values[f'x_{r}_{c}_{k}']))
        chosen.append(indices)
    return _layout(data, chosen)


def model_from_solution(data, solution) -> dict:
    cells = data['cell_configurations']
    chosen = solution['chosen_configuration']
    values = {}
    for r, row in enumerate(cells):
        for h in _levels(row):
            values[f'b_{r}_{h}'] = int(h == solution['row_heights'][r])
        for c, cell in enumerate(row):
            for k in range(len(cell)):
                values[f'x_{r}_{c}_{k}'] = int(k == chosen[r][c])
    for c, width in enumerate(solution['column_widths']):
        values[f'width_{c}'] = width
        first = next(r for r, row in enumerate(cells) if row[c][chosen[r][c]][0] == width)
        for r in range(data['num_rows']):
            values[f'a_{r}_{c}'] = int(r == first)
    return values
