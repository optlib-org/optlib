import math
import random
from collections import deque


OBJECTIVE_SENSE = 'maximize'
ABS_TOL = 1e-6
REL_TOL = 1e-6


def _pairs(triple):
    row, column, symbol = triple
    return ((row, column), (row, symbol), (column, symbol))


def _inspect(data):
    errors = []
    n = data.get('n') if isinstance(data, dict) else None
    valid_order = type(n) is int and n >= 2
    if not valid_order:
        errors.append('Partial Latin square requires an integer order n of at least 2.')
    entries = data.get('pls') if isinstance(data, dict) else None
    if not isinstance(entries, (list, tuple, set, frozenset)):
        errors.append('Partial Latin square is missing its collection of preassigned triples.')
        return n, [], errors

    givens = []
    owners = ({}, {}, {})
    names = ('cell', 'row-symbol pair', 'column-symbol pair')
    for entry in entries:
        if not isinstance(entry, (list, tuple)) or len(entry) != 3:
            errors.append(f'Partial Latin square entry {entry!r} requires row, column and symbol coordinates.')
            continue
        triple = tuple(entry)
        if any(type(x) is not int for x in triple):
            errors.append(f'Partial Latin square entry {triple!r} has a noninteger coordinate.')
            continue
        if valid_order and any(x < 1 or x > n for x in triple):
            errors.append(f'Partial Latin square entry {triple} has a coordinate outside 1 through {n}.')
        for name, owner, pair in zip(names, owners, _pairs(triple)):
            if pair in owner:
                if owner[pair] != triple:
                    errors.append(f'Partial Latin square entries {owner[pair]} and {triple} share {name} {pair}.')
                elif name == 'cell':
                    errors.append(f'Partial Latin square lists preassigned triple {triple} more than once.')
            else:
                owner[pair] = triple
        givens.append(triple)
    return n, givens, errors


def check_objects(data):
    return _inspect(data)[2]


def _eligible(n, givens):
    labels = range(1, n + 1)
    occupied = set()
    rows = [set() for _ in range(n + 1)]
    columns = [set() for _ in range(n + 1)]
    for row, column, symbol in givens:
        occupied.add((row, column))
        rows[row].add(symbol)
        columns[column].add(symbol)
    for row in labels:
        available = [symbol for symbol in labels if symbol not in rows[row]]
        for column in labels:
            if (row, column) not in occupied:
                for symbol in available:
                    if symbol not in columns[column]:
                        yield row, column, symbol


def _key(triple):
    row, column, symbol = triple
    return f'{row}_{column}_{symbol}'


def _close(value, target):
    return abs(value - target) <= ABS_TOL + REL_TOL * max(abs(value), abs(target))


def check_solution(data, solution):
    n, givens, errors = _inspect(data)
    if errors:
        return errors
    values = solution.get('assign_symbol') if isinstance(solution, dict) else None
    if not isinstance(values, dict):
        return ['Solution requires an assign_symbol dictionary keyed by i_j_k.']

    extra = set(values)
    totals = ({}, {}, {})
    for triple in _eligible(n, givens):
        key = _key(triple)
        if key not in values:
            errors.append(f'Missing assign_symbol decision for eligible triple {triple}.')
            continue
        extra.discard(key)
        value = values[key]
        if not isinstance(value, (int, float)) or value < -1 or value > 2 or not math.isfinite(value):
            errors.append(f'Decision {key} requires a finite binary value.')
            continue
        if not (_close(value, 0) or _close(value, 1)):
            errors.append(f'Decision {key} with value {value} violates binarity.')
        for total, pair in zip(totals, _pairs(triple)):
            total[pair] = total.get(pair, 0.0) + value

    for key in sorted(extra, key=repr):
        errors.append(f'Decision {key!r} does not index an initially empty cell with a symbol absent from its given row and column.')
    for name, total in zip(('Cell', 'Row-symbol pair', 'Column-symbol pair'), totals):
        for pair, value in total.items():
            if value > 1 and not _close(value, 1):
                errors.append(f'{name} {pair} has assignment sum {value}, exceeding one.')
    return errors


def solution_objective(data, solution):
    n, givens, errors = _inspect(data)
    if errors:
        raise ValueError(errors[0])
    values = solution['assign_symbol']
    return math.fsum(values[_key(triple)] for triple in _eligible(n, givens))


def _greedy(candidates, rng):
    order = list(range(len(candidates)))
    rng.shuffle(order)
    used = (set(), set(), set())
    chosen = []
    for index in order:
        pairs = _pairs(candidates[index])
        if any(pair in group for group, pair in zip(used, pairs)):
            continue
        chosen.append(index)
        for group, pair in zip(used, pairs):
            group.add(pair)
    return chosen


def _all_extensions(candidates, rng):
    order = list(range(len(candidates)))
    rng.shuffle(order)
    pending = deque([((), 0)])
    yield ()
    while pending:
        chosen, start = pending.popleft()
        used = (set(), set(), set())
        for index in chosen:
            for group, pair in zip(used, _pairs(candidates[index])):
                group.add(pair)
        for pos in range(start, len(order)):
            index = order[pos]
            if any(pair in group for group, pair in zip(used, _pairs(candidates[index]))):
                continue
            extended = chosen + (index,)
            yield extended
            if pos + 1 < len(order):
                pending.append((extended, pos + 1))


def random_solutions(data, seed, count):
    if count <= 0:
        return []
    n, givens, errors = _inspect(data)
    if errors:
        raise ValueError(errors[0])
    rng = random.Random(seed)
    candidates = list(_eligible(n, givens))
    keys = [_key(triple) for triple in candidates]
    zeros = dict.fromkeys(keys, 0)
    seen = set()
    results = []

    def record(indices):
        signature = frozenset(indices)
        if signature in seen:
            return False
        seen.add(signature)
        decisions = zeros.copy()
        for index in signature:
            decisions[keys[index]] = 1
        results.append({'assign_symbol': decisions})
        return True

    if not candidates:
        record(())
        return results
    duplicates = 0
    while len(results) < count and duplicates < 4:
        chosen = _greedy(candidates, rng)
        if results and rng.randrange(2):
            chosen = rng.sample(chosen, rng.randrange(len(chosen) + 1))
        if record(chosen):
            duplicates = 0
        else:
            duplicates += 1
    if len(results) < count:
        for chosen in _all_extensions(candidates, rng):
            record(chosen)
            if len(results) == count:
                break
    return results
