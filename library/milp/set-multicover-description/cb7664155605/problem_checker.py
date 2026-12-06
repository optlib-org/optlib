import math
import random


OBJECTIVE_SENSE = 'minimize'


def _close(a, b):
    return abs(a - b) <= 1e-6 + 1e-6 * max(abs(a), abs(b))


def _meets(coverage, requirement):
    return coverage >= requirement or _close(coverage, requirement)


def _bit(value):
    if not isinstance(value, (int, float)) or not -1 <= value <= 2:
        return None
    if _close(value, 0):
        return 0
    if _close(value, 1):
        return 1
    return None


def _selection(data, solution):
    values = solution.get('selected_sets') if isinstance(solution, dict) else None
    if not isinstance(values, (list, tuple)) or len(values) != data['n_sets']:
        return [], [f"selected_sets must contain one binary entry for each of the {data['n_sets']} candidate sets."]
    bits = [_bit(value) for value in values]
    issues = [f'Candidate set {j} needs a binary selection value of 0 or 1.'
              for j, bit in enumerate(bits) if bit is None]
    return bits, issues


def check_objects(data):
    rows = data.get('candidate_sets')
    n = data.get('n_elements')
    m = data.get('n_sets')
    issues = []
    if not isinstance(rows, (list, tuple)):
        rows = []
        if type(m) is not int or m <= 0:
            issues.append('The candidate_sets collection is missing or malformed.')
    if type(m) is not int or m < 0:
        issues.append('The candidate set ID range requires a nonnegative integer n_sets.')
        m = len(rows)
    for j in range(max(m, len(rows))):
        if j >= len(rows):
            issues.append(f'Candidate set {j} is missing its element IDs, so its subset condition cannot be checked.')
            continue
        reasons = []
        if j >= m:
            reasons.append('its set ID is outside the declared candidate range')
        if type(n) is not int or n < 0:
            reasons.append('the universe size is unavailable or invalid')
        members = rows[j]
        if not isinstance(members, (list, tuple, set, frozenset)):
            reasons.append('its collection of element IDs is missing or malformed')
        else:
            seen = set()
            for element in members:
                if type(element) is not int:
                    reasons.append('a member is not an integer element ID')
                    continue
                if type(n) is int and not 0 <= element < n:
                    reasons.append(f'element ID {element} is outside the universe')
                if element in seen:
                    reasons.append(f'element ID {element} occurs more than once')
                seen.add(element)
        if reasons:
            issues.append(f"Candidate set {j} is invalid because " + ', '.join(dict.fromkeys(reasons)) + '.')
    return issues


def _memberships(data):
    return [set(data['candidate_sets'][j]) for j in range(data['n_sets'])]


def _coverage(n, members, selected):
    coverage = [0] * n
    for j, bit in enumerate(selected):
        if bit == 1:
            for element in members[j]:
                coverage[element] += 1
    return coverage


def check_solution(data, solution):
    bits, issues = _selection(data, solution)
    if not bits and issues:
        return issues
    n = data['n_elements']
    members = _memberships(data)
    coverage = _coverage(n, members, bits)
    # An invalid entry leaves its selection unknown. Report a shortfall if even
    # selecting every such candidate once would leave the element short.
    if issues:
        for j, bit in enumerate(bits):
            if bit is None:
                for element in members[j]:
                    coverage[element] += 1
    for i in range(n):
        required = data['coverage_requirements'][i]
        if not _meets(coverage[i], required):
            issues.append(f'Element {i} can receive at most {coverage[i]} units of coverage from this selection and requires {required}.')
    return issues


def solution_objective(data, solution):
    bits, issues = _selection(data, solution)
    if issues:
        raise ValueError(' '.join(issues))
    return math.fsum(data['set_costs'][j] for j, bit in enumerate(bits) if bit == 1)


def random_solutions(data, seed, count):
    if count <= 0:
        return []
    rng = random.Random(seed)
    n = data['n_elements']
    m = data['n_sets']
    members = _memberships(data)
    required = data['coverage_requirements']
    full = [1] * m
    full_coverage = _coverage(n, members, full)
    if any(not _meets(full_coverage[i], required[i]) for i in range(n)):
        return []

    results = []
    seen = set()
    order = list(range(m))

    def record(bits):
        key = tuple(bits)
        if key not in seen:
            seen.add(key)
            results.append({'selected_sets': list(bits)})

    def removable(j, coverage):
        return all(_meets(coverage[i] - 1, required[i]) for i in members[j])

    # Vary both the deletion order and the density of the resulting cover.
    for attempt in range(min(2 * count, 64)):
        bits = full.copy()
        coverage = full_coverage.copy()
        rng.shuffle(order)
        deletion_probability = rng.random()
        for j in order:
            if rng.random() < deletion_probability and removable(j, coverage):
                bits[j] = 0
                for i in members[j]:
                    coverage[i] -= 1
        record(bits)
        if len(results) == count:
            return results

    # Every feasible selection connects to the full selection by additions.
    # Exploring feasible single flips therefore reaches every remaining cover.
    cursor = 0
    while cursor < len(results):
        bits = results[cursor]['selected_sets'].copy()
        cursor += 1
        coverage = _coverage(n, members, bits)
        rng.shuffle(order)
        for j in order:
            if bits[j] == 0 or removable(j, coverage):
                bits[j] = 1 - bits[j]
                record(bits)
                bits[j] = 1 - bits[j]
                if len(results) == count:
                    return results
    return results
