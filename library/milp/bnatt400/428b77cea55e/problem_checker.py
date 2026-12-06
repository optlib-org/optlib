import random

OBJECTIVE_SENSE = None


def _sequence(value):
    return isinstance(value, (list, tuple))


def _bit(value):
    return isinstance(value, (int, float)) and value in (0, 1)


def check_objects(data):
    if not isinstance(data, dict):
        return ['Node update functions cannot be checked without network data.']
    fields = ('nodes', 'regulators', 'truth_tables')
    missing = [key for key in fields if not _sequence(data.get(key))]
    nodes, regulators, tables = [data[key] if key not in missing else () for key in fields]
    size = max(len(nodes), len(regulators), len(tables))
    if size == 0 and missing:
        return ['Node update functions cannot be checked because ordered data are missing for ' + ', '.join(missing) + '.']
    valid_nodes = {i for i, node in enumerate(nodes) if type(node) is int and node == i}
    errors = []
    for i in range(size):
        reasons = []
        if i not in valid_nodes:
            reasons.append('the target node is missing or has the wrong identifier')
        inputs = regulators[i] if i < len(regulators) else None
        table = tables[i] if i < len(tables) else None
        if not _sequence(inputs):
            reasons.append('the ordered input list is missing or malformed')
        elif any(type(node) is not int or node not in valid_nodes for node in inputs):
            reasons.append('an input does not identify a network node')
        if not _sequence(table):
            reasons.append('the output table is missing or malformed')
        else:
            if _sequence(inputs) and len(table) != 1 << len(inputs):
                reasons.append('the table must have one entry for each of the 2**' + str(len(inputs)) + ' input patterns')
            if any(not _bit(output) for output in table):
                reasons.append('the table contains a non-Boolean output')
        if reasons:
            errors.append(f'Node update function {i} is invalid because ' + ' and '.join(reasons) + '.')
    return errors


def check_solution(data, solution):
    errors = check_objects(data)
    if errors:
        return errors
    state = solution.get('node_state') if isinstance(solution, dict) else None
    if not _sequence(state) or len(state) != len(data['nodes']):
        return ['node_state must contain one bit per node in nodes order.']
    invalid = [str(i) for i, bit in enumerate(state) if not _bit(bit)]
    if invalid:
        return ['node_state contains nonbinary values at positions ' + ', '.join(invalid) + '.']
    changed = []
    for i in data['nodes']:
        pattern = 0
        for node in data['regulators'][i]:
            pattern = (pattern << 1) | int(state[node])
        output = int(data['truth_tables'][i][pattern])
        if output != state[i]:
            changed.append(f'{i} ({int(state[i])} to {output})')
    if changed:
        return ['One synchronous update changes the following nodes: ' + ', '.join(changed) + '.']
    return []


def solution_objective(data, solution):
    return 0.0


def _relation(scope, rows):
    # Bit r of each column identifies a one in allowed row r.
    columns = [bytearray() for node in scope]
    size = 0
    for row in rows:
        offset = size % 8
        if offset == 0:
            for column in columns:
                column.append(0)
        for column, bit in zip(columns, row):
            if bit:
                column[-1] |= 1 << offset
        size += 1
    masks = tuple(int.from_bytes(column, 'little') for column in columns)
    return scope, masks, (1 << size) - 1


def _node_relation(target, inputs, table):
    scope = tuple(dict.fromkeys((target, *inputs)))

    def rows():
        for pattern, output in enumerate(table):
            values = {target: int(output)}
            for shift, node in enumerate(reversed(inputs)):
                bit = (pattern >> shift) & 1
                if node in values and values[node] != bit:
                    break
                values[node] = bit
            else:
                yield tuple(values[node] for node in scope)

    return _relation(scope, rows())


def _incidence(rules):
    incidence = {}
    for i, (scope, masks, allowed) in enumerate(rules):
        for node in scope:
            incidence.setdefault(node, []).append(i)
    return incidence


def _propagate(rules, incidence, state, pending):
    while pending:
        scope, masks, alive = rules[pending.pop()]
        for node, ones in zip(scope, masks):
            if node in state:
                alive &= ones if state[node] else ~ones
        if alive == 0:
            return False
        for node, ones in zip(scope, masks):
            if node in state:
                continue
            support = alive & ones
            if support == 0 or support == alive:
                state[node] = int(support == alive)
                pending.update(incidence[node])
    return True


def _walk(rules, incidence, fixed, preferred, rng):
    order = sorted(incidence, key=lambda node: (-len(incidence[node]), rng.random()))
    stack = [(dict(fixed), set(range(len(rules))))]
    while stack:
        state, pending = stack.pop()
        if not _propagate(rules, incidence, state, pending):
            continue
        node = next((v for v in order if v not in state), None)
        if node is None:
            yield state
            continue
        bit = preferred[node] if node in preferred else rng.getrandbits(1)
        other = state.copy()
        other[node] = 1 - bit
        state[node] = bit
        stack.append((other, set(incidence[node])))
        stack.append((state, set(incidence[node])))


def _sample(rules, incidence, fixed, count, rng):
    enumeration = _walk(rules, incidence, fixed, {}, rng)
    first = next(enumeration, None)
    if first is None:
        return []
    results = [first]
    seen = {tuple(first[node] for node in incidence)}
    preferred = {node: 1 - bit for node, bit in first.items()}
    while len(results) < count:
        candidate = next(_walk(rules, incidence, fixed, preferred, rng))
        key = tuple(candidate[node] for node in incidence)
        if key in seen:
            break
        results.append(candidate)
        seen.add(key)
        preferred = {}
    if len(results) < count:
        for candidate in enumeration:
            key = tuple(candidate[node] for node in incidence)
            if key not in seen:
                results.append(candidate)
                seen.add(key)
                if len(results) == count:
                    break
    return results


def _group_rules(rules, count, rng):
    # Grouping only changes search order. Every node shared between groups
    # must agree when the groups are joined.
    n = len(rules)
    if n <= 40:
        return rules
    group_count = (n + 39) // 40
    width, extra = divmod(n, group_count)
    incidence = _incidence(rules)
    groups = []
    start = 0
    for i in range(group_count):
        stop = start + width + int(i < extra)
        group = rules[start:stop]
        local = _incidence(group)
        scope = tuple(local)
        boundary = [v for v in scope if len(local[v]) != len(incidence[v])]
        if len(boundary) > 4:
            return rules
        groups.append((group, local, scope, boundary))
        start = stop

    combined = []
    for group, local, scope, boundary in groups:
        rows = []
        for pattern in range(1 << len(boundary)):
            fixed = {v: (pattern >> j) & 1 for j, v in enumerate(boundary)}
            for state in _sample(group, local, fixed, count, rng):
                rows.append(tuple(state[v] for v in scope))
        if not rows:
            return [((), (), 0)]
        combined.append(_relation(scope, rows))
    return combined


def random_solutions(data, seed, count):
    if count <= 0 or check_objects(data):
        return []
    rng = random.Random(seed)
    nodes = data['nodes']
    rules = [_node_relation(i, data['regulators'][i], data['truth_tables'][i]) for i in nodes]
    rules = _group_rules(rules, count, rng)
    states = _sample(rules, _incidence(rules), {}, count, rng)
    return [{'node_state': [state[i] for i in nodes]} for state in states]
