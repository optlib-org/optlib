import math
import random

OBJECTIVE_SENSE = 'maximize'
_ABO = ('O', 'A', 'B', 'AB')


def _sequence(value):
    return isinstance(value, (list, tuple))


def _rows(data, field):
    value = data.get(field)
    return value if _sequence(value) else ()


def _at(values, index):
    return values[index] if 0 <= index < len(values) else None


def _abo_compatible(donor, patient):
    return donor == 'O' or patient == 'AB' or donor == patient


def _pair_id(value, n):
    return type(value) is int and 0 <= value < n


def _arc(row, vertices):
    if not _sequence(row) or len(row) != 2:
        return None
    i, j = row
    if type(i) is not int or type(j) is not int:
        return None
    if i == j or i not in vertices or j not in vertices:
        return None
    return i, j


def _graph(data):
    n = data.get('num_pairs')
    if type(n) is not int or n < 0:
        n = 0
    outgoing = {v: set() for v in _rows(data, 'pairs') if _pair_id(v, n)}
    for row in _rows(data, 'compatibility_arcs'):
        edge = _arc(row, outgoing)
        if edge is not None:
            i, j = edge
            outgoing[i].add(j)
    return outgoing


def _edges(cycle):
    for k, donor in enumerate(cycle):
        yield donor, cycle[(k + 1) % len(cycle)]


def _cycle_issues(cycle, outgoing, limit):
    if not _sequence(cycle):
        return ['must be an ordered sequence of pair identifiers']
    issues = []
    if type(limit) is not int or limit < 0:
        issues.append('has no valid maximum cycle length against which to check its size')
    elif not 2 <= len(cycle) <= limit:
        issues.append(f'has length {len(cycle)} outside the allowed range 2 through {limit}')
    if any(type(v) is not int or v not in outgoing for v in cycle):
        issues.append('contains an unknown pair identifier')
        return issues
    if len(set(cycle)) != len(cycle):
        issues.append('repeats a pair within the cycle')
    missing = [(i, j) for i, j in _edges(cycle) if j not in outgoing[i]]
    if missing:
        issues.append(f'uses missing directed donations {missing}')
    return issues


def _canonical(cycle):
    first = cycle.index(min(cycle))
    return tuple(cycle[first:]) + tuple(cycle[:first])


def _graph_cycles(outgoing, limit):
    bound = min(limit, len(outgoing))
    if bound < 2:
        return
    incoming = {v: set() for v in outgoing}
    for i, recipients in outgoing.items():
        for j in recipients:
            incoming[j].add(i)
    for start in outgoing:
        stack = [(start,)]
        while stack:
            path = stack.pop()
            successors = outgoing[path[-1]]
            if len(path) + 1 == bound:
                successors = successors & incoming[start]
            for v in successors:
                if v <= start or v in path:
                    continue
                extended = path + (v,)
                if v in incoming[start]:
                    yield extended
                if len(extended) < bound:
                    stack.append(extended)


def check_objects(data):
    issues = []
    for field in ('pairs', 'compatibility_arcs', 'candidate_cycles'):
        if not _sequence(data.get(field)):
            issues.append(f'{field} is missing or is not a sequence.')
    n = data.get('num_pairs')
    if type(n) is not int or n < 0:
        issues.append('num_pairs must be a nonnegative integer to identify the admitted pairs.')
        n = 0
    limit = data.get('max_cycle_length')
    if type(limit) is not int or limit < 0:
        issues.append('The candidate set has no valid maximum cycle length.')
    donors = _rows(data, 'donor_blood_types')
    patients = _rows(data, 'patient_blood_types')
    own_positive = _rows(data, 'own_crossmatch_positive')
    seen_pairs = set()
    for k, v in enumerate(_rows(data, 'pairs')):
        if not _pair_id(v, n):
            issues.append(f'Pair entry {k} has invalid identifier {v!r}.')
            continue
        if v in seen_pairs:
            issues.append(f'Pair entry {k} duplicates pair {v}.')
            continue
        seen_pairs.add(v)
        if k != v:
            issues.append(f'Pair {v} is outside its admission position.')
        donor, patient = _at(donors, v), _at(patients, v)
        if donor not in _ABO or patient not in _ABO:
            issues.append(f'Pair {v} lacks a valid blood group for its patient or intended donor.')
        elif _abo_compatible(donor, patient):
            result = _at(own_positive, v)
            if type(result) is not bool:
                issues.append(f'Pair {v} has compatible blood groups and lacks a valid own-crossmatch result.')
            elif not result:
                issues.append(f'Pair {v} has compatible blood groups and a negative own crossmatch.')
    for v in range(n):
        if v not in seen_pairs:
            issues.append(f'Admitted pair {v} is missing from pairs.')

    outgoing = {v: set() for v in seen_pairs}
    for k, row in enumerate(_rows(data, 'compatibility_arcs')):
        edge = _arc(row, outgoing)
        if edge is None:
            issues.append(f'Compatibility arc {k} must join two distinct admitted pairs in donor-to-recipient order.')
            continue
        i, j = edge
        if j in outgoing[i]:
            issues.append(f'Compatibility arc {k} duplicates donation {i} to {j}.')
        outgoing[i].add(j)
        donor, patient = _at(donors, i), _at(patients, j)
        if donor not in _ABO or patient not in _ABO:
            issues.append(f'Compatibility arc {k} from {i} to {j} lacks the blood groups needed to check compatibility.')
        elif not _abo_compatible(donor, patient):
            issues.append(f'Compatibility arc {k} from {i} to {j} is ABO incompatible.')

    indexed = {}
    for k, cycle in enumerate(_rows(data, 'candidate_cycles')):
        problems = _cycle_issues(cycle, outgoing, limit)
        issues.extend(f'Candidate cycle {k} {problem}.' for problem in problems)
        if not problems:
            key = _canonical(cycle)
            if key in indexed:
                issues.append(f'Candidate cycle {k} duplicates cycle {indexed[key]} up to rotation.')
            else:
                indexed[key] = k
    if type(limit) is int and limit >= 2:
        for cycle in _graph_cycles(outgoing, limit):
            if cycle not in indexed:
                issues.append(f'The candidate set omits directed cycle {cycle}.')
    return issues


def _bit(value):
    if not isinstance(value, (int, float)) or not -0.5 <= value <= 1.5:
        return None
    target = 0 if value < 0.5 else 1
    tolerance = 1e-6 + 1e-6 * max(abs(value), target)
    return target if abs(value - target) <= tolerance else None


def _selection(data, solution):
    cycles = data.get('candidate_cycles')
    if not _sequence(cycles):
        return ['The candidate-cycle index needed to decode the decisions is missing or invalid.'], []
    values = solution.get('cycle_selected') if isinstance(solution, dict) else None
    if not _sequence(values):
        return ['cycle_selected must contain one binary decision per candidate cycle.'], []
    issues = []
    if len(values) != len(cycles):
        issues.append(f'cycle_selected has {len(values)} decisions for {len(cycles)} candidate cycles.')
    selected = []
    for k, value in enumerate(values):
        bit = _bit(value)
        if bit is None:
            issues.append(f'cycle_selected[{k}] is not binary within tolerance.')
        elif bit and k < len(cycles):
            selected.append(k)
    if not selected:
        return issues, selected
    outgoing = _graph(data)
    membership = {}
    for k in selected:
        cycle = cycles[k]
        for problem in _cycle_issues(cycle, outgoing, data.get('max_cycle_length')):
            issues.append(f'Selected cycle {k} {problem}.')
        if _sequence(cycle):
            for v in {v for v in cycle if type(v) is int and v in outgoing}:
                membership.setdefault(v, []).append(k)
    for v, indices in membership.items():
        if len(indices) > 1:
            issues.append(f'Pair {v} belongs to multiple selected cycles {indices}.')
    return issues, selected


def check_solution(data, solution):
    issues, _ = _selection(data, solution)
    return issues


def solution_objective(data, solution):
    issues, selected = _selection(data, solution)
    if issues:
        raise ValueError(' '.join(issues))
    if not selected:
        return 0.0
    arcs = data['compatibility_arcs']
    weights = data['arc_weights']
    if len(arcs) != len(weights):
        raise ValueError('Each directed arc must have one weight.')
    utility = {tuple(arc): weight for arc, weight in zip(arcs, weights)}
    cycles = data['candidate_cycles']
    return math.fsum(utility[edge] for k in selected for edge in _edges(cycles[k]))


def random_solutions(data, seed, count):
    if count <= 0:
        return []
    rng = random.Random(seed)
    cycles = data['candidate_cycles']
    outgoing = _graph(data)
    limit = data.get('max_cycle_length')
    by_exchange = {}
    for k, cycle in enumerate(cycles):
        if not _cycle_issues(cycle, outgoing, limit):
            by_exchange.setdefault(_canonical(cycle), k)
    order = list(by_exchange.values())
    answers = []
    seen = set()

    def record(indices):
        key = frozenset(indices)
        if key in seen:
            return
        seen.add(key)
        bits = [0] * len(cycles)
        for k in key:
            bits[k] = 1
        answers.append({'cycle_selected': bits})

    if not order:
        record(())
        return answers
    for attempt in range(min(2 * count, 32)):
        rng.shuffle(order)
        probability = 1.0 if attempt == 0 else rng.random()
        used = set()
        picks = []
        for k in order:
            if used.isdisjoint(cycles[k]) and rng.random() < probability:
                used.update(cycles[k])
                picks.append(k)
        record(picks)
        if len(answers) == count:
            return answers
        if attempt == 0:
            record(())
            if len(answers) == count:
                return answers

    # Extend each previous packing once per new cycle until the quota is met.
    rng.shuffle(order)
    packings = [((), frozenset())]
    for k in order:
        vertices = frozenset(cycles[k])
        for j in range(len(packings)):
            picks, used = packings[j]
            if vertices.isdisjoint(used):
                extended = picks + (k,)
                record(extended)
                if len(answers) == count:
                    return answers
                packings.append((extended, used | vertices))
    return answers
