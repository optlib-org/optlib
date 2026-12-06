import heapq
import math
import random
from pyscipopt import Model, quicksum


parameter_schema = [
    {'name': 'n', 'type': 'integer', 'default': 40, 'minimum': 2, 'maximum': 128, 'role': 'size', 'description': 'Grid order and number of symbols. The default is the smallest experimental order listed in the supplied task.'},
    {'name': 'r', 'type': 'number', 'default': 0.6, 'minimum': 0.3, 'maximum': 0.8, 'role': 'difficulty', 'description': 'Fraction of cells preassigned before rounding the count down.'},
    {'name': 'scheme', 'type': 'string', 'default': 'QC', 'enum': ['QC', 'QWH'], 'role': 'data', 'description': 'Scheme for generating the partial Latin square.'}
]

DATA_FIELDS = {
    'n': 'Grid order in cells per side. Rows, columns and symbols each have labels 1 through n.',
    'pls': 'Given entries in lexicographic order as distinct one-based [row, column, symbol] triples. Each cell, row-symbol pair and column-symbol pair occurs at most once. Unlisted cells are empty.'
}

SOLUTION_FIELDS = {
    'assign_symbol': 'Binary decisions for every eligible triple, keyed by i_j_k in one-based row, column, symbol order. A value of 1 places symbol k in cell (i,j).'
}

PREFIX = 'assign_symbol_'
EMPTY_VAR = 'empty_extension'


def _square(n, rng):
    rows = list(range(n))
    columns = list(range(n))
    symbols = list(range(1, n + 1))
    for labels in (rows, columns, symbols):
        rng.shuffle(labels)
    return [[i, j, symbols[(a + b) % n]]
            for i, a in enumerate(rows, 1) for j, b in enumerate(columns, 1)]


def _small_qc(n, target, rng):
    labels = range(1, n + 1)
    triples = [[i, j, k] for i in labels for j in labels for k in labels]
    conflicts = [sum(1 << h for h, (a, b, c) in enumerate(triples)
                     if (i == a) + (j == b) + (k == c) >= 2)
                 for i, j, k in triples]
    cache = {}

    def moves(mask):
        for start in range(0, len(triples), n):
            cell = [h for h in range(start, start + n) if mask & (1 << h)]
            for h in cell:
                yield h, 1.0 / len(cell)

    def probability(mask, left):
        if left == 0:
            return 1.0
        key = (mask, left)
        if key not in cache:
            choices = list(moves(mask))
            total = sum(w for h, w in choices)
            mass = sum(w * probability(mask & ~conflicts[h], left - 1)
                       for h, w in choices)
            cache[key] = mass / total if total else 0.0
        return cache[key]

    path = []
    mask = (1 << len(triples)) - 1
    for left in range(target, 0, -1):
        options = list(moves(mask))
        weights = [w * probability(mask & ~conflicts[h], left - 1) for h, w in options]
        h = rng.choices([index for index, w in options], weights=weights)[0]
        path.append(triples[h])
        mask &= ~conflicts[h]
    return path


def _trace(n, target, rng, prefix, split, low, high):
    ranks = []

    def choose(width):
        depth = len(ranks)
        if depth < split:
            rank = prefix[depth][0]
        elif depth == split:
            rank = rng.randrange(low, high)
        else:
            rank = rng.randrange(width)
        ranks.append((rank, width))
        return rank

    cells = list(range(n * n))
    rows = [0] * n
    columns = [0] * n
    givens = []
    while len(givens) < target and len(givens) + len(cells) >= target:
        index = choose(len(cells))
        pos = cells[index]
        cells[index] = cells[-1]
        cells.pop()
        i, j = divmod(pos, n)
        used = rows[i] | columns[j]
        symbols = [k for k in range(n) if not (used & (1 << k))]
        if symbols:
            k = symbols[choose(len(symbols))]
            rows[i] |= 1 << k
            columns[j] |= 1 << k
            givens.append([i + 1, j + 1, k + 1])
    return givens, ranks


def _later_time(log_time, log_mass, rng):
    uniform = (rng.getrandbits(52) + 0.5) / (1 << 52)
    log_delay = math.log(-math.log(uniform)) - log_mass
    larger = max(log_time, log_delay)
    return larger + math.log1p(math.exp(min(log_time, log_delay) - larger))


def _qc(n, target, rng):
    if n <= 3:
        return _small_qc(n, target, rng)
    frontier = [(-math.inf, 0, 0.0, [], 0, 0, n * n)]
    serial = 0
    while frontier:
        time, _, mass, prefix, split, low, high = heapq.heappop(frontier)
        givens, ranks = _trace(n, target, rng, prefix, split, low, high)
        if len(givens) == target:
            return givens
        # Each remaining history first differs from this failed trace at one depth.
        for depth in range(split, len(ranks)):
            rank, width = ranks[depth]
            a, b = (low, high) if depth == split else (0, width)
            mass = mass - math.log(b - a)
            for start, stop in ((a, rank), (rank + 1, b)):
                if start < stop:
                    side_mass = mass + math.log(stop - start)
                    priority = _later_time(time, side_mass, rng)
                    serial += 1
                    heapq.heappush(frontier, (priority, serial, side_mass, ranks,
                                              depth, start, stop))
    raise AssertionError('A prefix of a cyclic Latin square reaches the target.')


def _eligible(data):
    n = data['n']
    rows = [set(range(1, n + 1)) for _ in range(n + 1)]
    columns = [set(range(1, n + 1)) for _ in range(n + 1)]
    filled = [set() for _ in range(n + 1)]
    for i, j, k in data['pls']:
        filled[i].add(j)
        rows[i].remove(k)
        columns[j].remove(k)
    for i in range(1, n + 1):
        for j in range(1, n + 1):
            if j not in filled[i]:
                for k in sorted(rows[i] & columns[j]):
                    yield i, j, k


def _keys(data):
    for i, j, k in _eligible(data):
        yield f'{i}_{j}_{k}'


def generate_data(seed: int, profile: dict) -> dict:
    n = int(profile['n'])
    target = math.floor(n * n * float(profile['r']))
    rng = random.Random(seed)
    scheme = profile['scheme']
    if scheme == 'QC':
        givens = _qc(n, target, rng)
    elif scheme == 'QWH':
        givens = rng.sample(_square(n, rng), target)
    else:
        raise ValueError('scheme must be QC or QWH')
    data = {'n': n, 'pls': sorted(givens)}
    witness = {PREFIX + key: 0 for key in _keys(data)}
    data['feasibility_witness'] = witness or {EMPTY_VAR: 0}
    return data


def build_model(data: dict) -> Model:
    model = Model('PLSE')
    variables = []
    lines = {}
    for i, j, k in _eligible(data):
        x = model.addVar(name=f'{PREFIX}{i}_{j}_{k}', vtype='B', lb=0, ub=1)
        variables.append(x)
        for name in (f'cell_{i}_{j}', f'row_symbol_{i}_{k}', f'column_symbol_{j}_{k}'):
            lines.setdefault(name, []).append(x)
    for name, terms in lines.items():
        if terms:
            model.addCons(quicksum(terms) <= 1, name=name)
    if not variables:
        model.addVar(name=EMPTY_VAR, vtype='B', lb=0, ub=0)
    model.setObjective(quicksum(variables), 'maximize')
    return model


def solution_from_model(data, values) -> dict:
    return {'assign_symbol': {key: int(values[PREFIX + key] >= 0.5) for key in _keys(data)}}


def model_from_solution(data, solution) -> dict:
    decisions = solution['assign_symbol']
    values = {PREFIX + key: decisions[key] for key in _keys(data)}
    return values or {EMPTY_VAR: 0}
