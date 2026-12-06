import math
import random
import numpy as np


OBJECTIVE_SENSE = 'minimize'
CELAR_SEPARATION = 238


def _sequence(value):
    return isinstance(value, (list, tuple)) or (isinstance(value, np.ndarray) and value.ndim > 0)


def _entry(values, index):
    if _sequence(values) and 0 <= index < len(values):
        return values[index]
    return None


def _integer(value):
    if isinstance(value, (bool, np.bool_)):
        return False
    if isinstance(value, (int, np.integer)):
        return True
    return isinstance(value, (float, np.floating)) and math.isfinite(value) and value == int(value)


def _link_id(value):
    return isinstance(value, (str, int, np.integer)) and not isinstance(value, (bool, np.bool_))


def _link_attribute(data, field, link):
    table = data.get(field)
    if not isinstance(table, dict) or not _link_id(link):
        return None
    return table.get(str(link), table.get(link))


def _domain(data, link):
    values = _link_attribute(data, 'frequency_domains', link)
    if not _sequence(values) or not len(values) or not all(_integer(f) for f in values):
        return None
    domain = tuple(int(f) for f in values)
    return domain if len(set(domain)) == len(domain) else None


def _partners(frequency, available, gap):
    return [candidate for candidate in (frequency - gap, frequency + gap) if candidate in available]


def _pair_members(pair, known):
    return (_sequence(pair) and len(pair) == 2 and all(_link_id(v) and v in known for v in pair)
            and pair[0] != pair[1])


def _opposite_sites(data, pair):
    first, second = [_link_attribute(data, 'link_sites', v) for v in pair]
    if not all(_sequence(sites) and len(sites) == 2 and all(_link_id(s) for s in sites)
               for sites in (first, second)):
        return False
    return first[0] != first[1] and first[0] == second[1] and first[1] == second[0]


def check_objects(data):
    errors = []
    links = data.get('link_ids')
    if not _sequence(links):
        errors.append('The directed radio link list is missing or malformed.')
        links = []
    known = {v for v in links if _link_id(v)}
    for link in links:
        if _domain(data, link) is None:
            errors.append(f'Directed radio link {link!r} needs a nonempty finite domain of distinct integer frequencies.')

    groups = data.get('assignment_groups')
    if not _sequence(groups):
        errors.append('The CELAR duplex pair list is missing or malformed.')
        groups = []
    for g, pair in enumerate(groups):
        valid_members = _pair_members(pair, known)
        if not valid_members or not _opposite_sites(data, pair):
            errors.append(f'Duplex pair {g} {pair!r} must contain two known directed links connecting the same two sites in opposite directions.')
        gap = _entry(data.get('duplex_separations'), g)
        valid_gap = _integer(gap) and int(gap) == CELAR_SEPARATION
        left, right = [_domain(data, v) for v in pair] if valid_members else (None, None)
        if not valid_gap or left is None or right is None:
            errors.append(f'Duplex pair {g} needs both frequency domains and its required separation of 238 to establish unique matches.')
            continue
        left_set, right_set = set(left), set(right)
        for link, domain, other in ((pair[0], left, right_set), (pair[1], right, left_set)):
            bad = next((f for f in domain if len(_partners(f, other, int(gap))) != 1), None)
            if bad is not None:
                errors.append(f'Duplex pair {g}, link {link}, frequency {bad} must have exactly one partner at separation {int(gap)}.')
                break

    records = data.get('constraint_endpoints')
    if not _sequence(records):
        errors.append('The pairwise frequency constraint list is missing or malformed.')
        records = []
    for r, endpoints in enumerate(records):
        defects = []
        if not _pair_members(endpoints, known):
            defects.append('two distinct known directed-link endpoints')
        operator = _entry(data.get('constraint_operators'), r)
        if not isinstance(operator, str) or operator not in ('>', '='):
            defects.append('a comparison operator of > or =')
        if not _integer(_entry(data.get('constraint_deviations'), r)):
            defects.append('an integer deviation')
        if defects:
            errors.append(f'Pairwise frequency constraint {r} requires ' + ' and '.join(defects) + '.')
    return errors


def _layout(data):
    errors = []
    n = data.get('num_assignment_groups')
    groups = data.get('assignment_groups')
    links = data.get('link_ids')
    if not _integer(n) or n < 0 or not _sequence(groups) or len(groups) != int(n):
        return [], ['The assignment groups must match num_assignment_groups.']
    if not _sequence(links) or not all(_link_id(v) for v in links):
        return [], ['The directed-link identifiers are missing or malformed.']
    known = set(links)
    if len(links) != 2 * int(n) or len(known) != len(links):
        errors.append('Each duplex group requires two distinct directed-link identifiers in the instance.')
    covered = set()
    layout = []
    for g, pair in enumerate(groups):
        if not _pair_members(pair, known):
            errors.append(f'Group {g} must assign two distinct known directed links.')
            layout.append(None)
            continue
        for link in pair:
            if link in covered:
                errors.append(f'Directed link {link} occurs in multiple assignment groups.')
            covered.add(link)
        rep, rev = pair
        left, right = _domain(data, rep), _domain(data, rev)
        gap = _entry(data.get('duplex_separations'), g)
        if left is None or right is None or not _integer(gap) or int(gap) != CELAR_SEPARATION:
            errors.append(f'Group {g} needs valid link domains and the required duplex separation of 238.')
            layout.append(None)
            continue
        available = set(right)
        partners = []
        for f in left:
            matches = _partners(f, available, int(gap))
            partners.append(matches[0] if len(matches) == 1 else None)
        layout.append((rep, rev, left, partners))
    for link in links:
        if link not in covered:
            errors.append(f'Directed link {link} has no assignment group.')
    return layout, errors


def _close(value, target):
    return abs(value - target) <= 1e-6 + 1e-6 * max(abs(value), abs(target))


def _indicator(value):
    if not isinstance(value, (int, float, bool, np.integer, np.floating, np.bool_)):
        return None
    try:
        number = float(value)
    except (ValueError, OverflowError):
        return None
    return number if math.isfinite(number) else None


def _decode(data, solution):
    layout, errors = _layout(data)
    frequencies = {}
    rows = solution.get('frequency_selected') if isinstance(solution, dict) else None
    if not _sequence(rows):
        errors.append('frequency_selected must contain one binary row per assignment group.')
        return frequencies, errors
    if len(rows) != len(layout):
        errors.append(f'frequency_selected has {len(rows)} rows and requires {len(layout)}.')
    for g, group in enumerate(layout):
        if group is None:
            continue
        rep, rev, domain, partners = group
        row = _entry(rows, g)
        if not _sequence(row) or len(row) != len(domain):
            errors.append(f'Group {g} requires one binary entry for each of its {len(domain)} representative frequencies.')
            continue
        values = [_indicator(v) for v in row]
        invalid = [a for a, v in enumerate(values) if v is None or not (_close(v, 0) or _close(v, 1))]
        if invalid:
            errors.append(f'Group {g} has nonbinary entries at indices {invalid}.')
        if any(v is None for v in values):
            continue
        try:
            unit_sum = _close(math.fsum(values), 1)
        except OverflowError:
            unit_sum = False
        selected = [a for a, v in enumerate(values) if _close(v, 1)]
        if not unit_sum or len(selected) != 1:
            errors.append(f'Group {g} must select exactly one frequency and its row must sum to one.')
            continue
        a = selected[0]
        if partners[a] is None:
            errors.append(f'Group {g} frequency {domain[a]} does not determine a unique reverse-link frequency at separation 238.')
            continue
        frequencies[rep], frequencies[rev] = domain[a], partners[a]
    return frequencies, errors


def check_solution(data, solution):
    return _decode(data, solution)[1]


def solution_objective(data, solution):
    frequencies, errors = _decode(data, solution)
    if errors:
        raise ValueError(' '.join(errors))
    endpoints = data.get('constraint_endpoints')
    if not _sequence(endpoints):
        raise ValueError('The weighted constraint records are missing.')
    for field in ('constraint_operators', 'constraint_deviations', 'interference_costs'):
        values = data.get(field)
        if not _sequence(values) or len(values) != len(endpoints):
            raise ValueError(f'{field} must contain one entry per weighted constraint.')
    penalties = []
    for r, pair in enumerate(endpoints):
        if not _pair_members(pair, frequencies):
            raise ValueError(f'Weighted constraint {r} requires two distinct assigned directed links.')
        distance = abs(frequencies[pair[0]] - frequencies[pair[1]])
        deviation = data['constraint_deviations'][r]
        operator = data['constraint_operators'][r]
        if not _integer(deviation) or not isinstance(operator, str) or operator not in ('>', '='):
            raise ValueError(f'Weighted constraint {r} has an invalid comparison.')
        threshold = int(deviation)
        satisfied = distance > threshold if operator == '>' else distance == threshold
        weight = data['interference_costs'][r]
        if not isinstance(weight, (int, float, np.integer, np.floating)) or not math.isfinite(weight):
            raise ValueError(f'Weighted constraint {r} requires a finite cost.')
        if not satisfied:
            penalties.append(weight)
    return math.fsum(penalties)


def random_solutions(data, seed, count):
    if count <= 0:
        return []
    layout, errors = _layout(data)
    if errors:
        return []
    choices = [[a for a, partner in enumerate(partners) if partner is not None]
               for _, _, _, partners in layout]
    total = math.prod(len(options) for options in choices)
    rng = random.Random(seed)
    results = []
    swaps = {}
    # Draw distinct ranks by partially shuffling the Cartesian product implicitly.
    for offset in range(min(count, total)):
        remaining = total - offset
        slot = rng.randrange(remaining)
        rank = swaps.get(slot, slot)
        last = remaining - 1
        replacement = swaps.pop(last, last)
        if slot != last:
            swaps[slot] = replacement
        rows = []
        for group, options in zip(layout, choices):
            rank, digit = divmod(rank, len(options))
            row = [0] * len(group[2])
            row[options[digit]] = 1
            rows.append(row)
        results.append({'frequency_selected': rows})
    return results
