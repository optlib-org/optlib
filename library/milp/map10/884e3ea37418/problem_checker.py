import math
import random
from collections import Counter


OBJECTIVE_SENSE = 'maximize'


def _sequence(value):
    return isinstance(value, (list, tuple))


def _entry(values, index):
    if _sequence(values) and 0 <= index < len(values):
        return values[index]
    return None


def _integer(value):
    return isinstance(value, int) and not isinstance(value, bool)


def _number(value):
    return _integer(value) or (isinstance(value, float) and math.isfinite(value))


def _bit(value):
    return isinstance(value, (bool, int, float)) and value in (0, 1)


def _size(values, expected):
    return _sequence(values) and len(values) == expected


def _binary_row(values, expected):
    return _size(values, expected) and all(_bit(value) for value in values)


def _count(data, field):
    value = data.get(field)
    return value if _integer(value) and value >= 0 else -1


def _territory(value, total):
    return _integer(value) and 0 <= value < total


def _inside_block(point, bounds):
    if not _size(point, 2) or not _size(bounds, 4):
        return False
    if not all(_number(v) for v in point) or not all(_number(v) for v in bounds):
        return False
    x, y = point
    west, south, east, north = bounds
    return west <= x < east and south <= y < north


def check_objects(data):
    if not isinstance(data, dict):
        return ['The instance must supply its parcel and cascade data.']
    errors = []
    parcels = _count(data, 'num_parcels')
    territories = _count(data, 'num_territories')
    scenarios = _count(data, 'num_scenarios')
    horizon = _count(data, 'planning_horizon')
    for name, value in [('num_parcels', parcels), ('num_territories', territories), ('planning_horizon', horizon)]:
        if value < 0:
            errors.append(f'{name} must be a nonnegative integer.')
    if scenarios <= 0:
        errors.append('num_scenarios must be a positive integer for a scenario mean.')

    groups = data.get('parcel_territories')
    owned = data.get('initially_owned')
    initial = data.get('initially_occupied')
    costs = data.get('parcel_costs')
    for name, values, n in [('parcel_territories', groups, parcels), ('initially_owned', owned, parcels), ('parcel_costs', costs, parcels), ('initially_occupied', initial, territories)]:
        if not _size(values, n):
            errors.append(f'{name} must contain exactly {n} indexed entries.' if n >= 0 else f'The declared dimension of {name} is missing or invalid.')
    groups = groups if _sequence(groups) else ()
    occurrences = Counter(r for members in groups[:max(parcels, 0)] if _sequence(members) for r in members if _territory(r, territories))
    geographic = 'block_bounds' in data or 'territory_locations' in data
    for p in range(max(parcels, len(groups))):
        members = _entry(groups, p)
        flag = _entry(owned, p)
        cost = _entry(costs, p)
        if p >= parcels:
            errors.append(f'Land parcel {p} is outside the declared parcel range.')
            continue
        if not _number(cost) or cost < 0:
            errors.append(f'Land parcel {p} lacks a finite nonnegative acquisition cost.')
        elif _bit(flag) and flag and cost != 0:
            errors.append(f'Initially owned land parcel {p} must have zero acquisition cost.')
        if not _sequence(members) or not members:
            errors.append(f'Land parcel {p} lacks a nonempty territory membership list.')
            errors.append(f'Initial ownership of land parcel {p} cannot be checked against its members.')
            continue
        valid_ids = all(_territory(r, territories) for r in members)
        if not valid_ids or any(occurrences[r] != 1 for r in members):
            errors.append(f'Land parcel {p} fails the territory partition condition through an invalid or repeated territory identifier.')
        elif geographic:
            bounds = _entry(data.get('block_bounds'), p)
            for r in members:
                if not _inside_block(_entry(data.get('territory_locations'), r), bounds):
                    errors.append(f'Land parcel {p} cannot establish membership of territory {r} from its block and territory coordinates.')
                    break
        if not valid_ids or not _bit(flag) or any(not _bit(_entry(initial, r)) for r in members):
            errors.append(f'Land parcel {p} lacks valid membership, ownership, or census data to verify initial ownership.')
        elif not flag and any(initial[r] for r in members):
            errors.append(f'Land parcel {p} contains an initially occupied territory and must already be owned.')
    for r in range(territories):
        if r not in occurrences:
            errors.append(f'Territory {r} is missing from the land parcel partition.')

    cascades = data.get('scenario_transitions')
    if not _size(cascades, scenarios):
        errors.append('The number of training cascades must equal num_scenarios.')
    cascades = cascades if _sequence(cascades) else ()
    for s in range(max(scenarios, len(cascades))):
        years = _entry(cascades, s)
        if s >= scenarios:
            errors.append(f'Training cascade {s} is outside the declared scenario range.')
            continue
        problem = None
        if not _size(years, horizon):
            problem = 'must supply one fixed edge list for each annual transition'
        else:
            for t, edges in enumerate(years):
                if not _sequence(edges):
                    problem = f'lacks the fixed edge list from year {t} to year {t + 1}'
                    break
                for i, edge in enumerate(edges):
                    if not _size(edge, 2) or not all(_territory(r, territories) for r in edge):
                        problem = f'has invalid territory endpoints on edge {i} from year {t} to year {t + 1}'
                        break
                if problem is not None:
                    break
        if problem is not None:
            errors.append(f'Training cascade {s} {problem}.')
            errors.append(f'Training cascade {s} cannot be evaluated as a fixed acyclic graph on the declared territory-year pairs.')
    return errors


def _purchase_terms(data):
    available = [p for p in range(data['num_parcels']) if not data['initially_owned'][p]]
    amounts = [data['budget']] + [data['parcel_costs'][p] for p in available]
    # Integer and finite float inputs have power-of-two ratio denominators.
    ratios = [amount.as_integer_ratio() for amount in amounts]
    scale = max(den for num, den in ratios)
    units = [num * (scale // den) for num, den in ratios]
    return available, units[1:], units[0]


def _conserved(data, available, purchase):
    protected = list(data['initially_owned'])
    for p, buy in zip(available, purchase):
        protected[p] = bool(buy)
    conserved = [False] * data['num_territories']
    for p, members in enumerate(data['parcel_territories']):
        for r in members:
            conserved[r] = bool(protected[p])
    return conserved


def _advance(previous, conserved, edges):
    current = [0] * len(conserved)
    for origin, destination in edges:
        if previous[origin] and conserved[destination]:
            current[destination] = 1
    return current


def _trajectory(initial, conserved, years):
    current = [int(value) for value in initial]
    yield current
    for edges in years:
        current = _advance(current, conserved, edges)
        yield current


def check_solution(data, solution):
    errors = check_objects(data)
    if errors:
        return errors
    if not _number(data.get('budget')):
        return ['The upfront budget is missing or invalid.']
    if not isinstance(solution, dict):
        return ['The solution must provide a purchase list and an occupancy history.']
    violations = {}
    available, costs, budget = _purchase_terms(data)
    purchase = solution.get('purchase_parcel')
    conserved = None
    if not _binary_row(purchase, len(available)):
        violations['purchase'] = 'Supply one shared upfront binary decision per available parcel in ascending parcel order.'
    else:
        if sum(cost for cost, buy in zip(costs, purchase) if buy) > budget:
            violations['budget'] = 'Total acquisition cost exceeds the upfront budget.'
        conserved = _conserved(data, available, purchase)

    occupancy = solution.get('occupied_territory')
    scenarios = data['num_scenarios']
    horizon = data['planning_horizon']
    territories = data['num_territories']
    if not _size(occupancy, scenarios):
        violations['shape'] = f'Occupancy must contain exactly {scenarios} scenario histories.'
    for s, years in enumerate(data['scenario_transitions']):
        history = _entry(occupancy, s)
        if not _size(history, horizon + 1):
            violations.setdefault('shape', f'Scenario {s} must contain census years 0 through {horizon}.')
        previous = None
        for t in range(horizon + 1):
            row = _entry(history, t)
            if not _size(row, territories):
                violations.setdefault('shape', f'Scenario {s}, year {t} must contain exactly {territories} territory indicators.')
                previous = None
                continue
            if not all(_bit(value) for value in row):
                violations.setdefault('binary', f'Scenario {s}, year {t} contains a nonbinary occupancy indicator.')
                previous = None
                continue
            expected = None
            if t > 0 and previous is not None and conserved is not None:
                expected = _advance(previous, conserved, years[t - 1])
            for r, value in enumerate(row):
                if t == 0 and value != data['initially_occupied'][r]:
                    violations.setdefault('initial', f'Scenario {s}, territory {r} disagrees with the year-zero census.')
                if conserved is not None and not conserved[r] and value:
                    violations.setdefault('land', f'Scenario {s}, year {t} occupies territory {r} on unconserved land.')
                if expected is not None and conserved[r] and value != expected[r]:
                    violations.setdefault('transition', f'Scenario {s}, year {t}, territory {r} must have occupancy {expected[r]} from the preceding census and sampled edges.')
            previous = row
    return list(violations.values())


def solution_objective(data, solution):
    available = [p for p in range(data['num_parcels']) if not data['initially_owned'][p]]
    purchase = solution['purchase_parcel']
    if not _binary_row(purchase, len(available)):
        raise ValueError('A complete binary upfront purchase plan is required to evaluate reachability.')
    conserved = _conserved(data, available, purchase)
    total = 0
    for s in range(data['num_scenarios']):
        current = data['initially_occupied']
        for t in range(data['planning_horizon']):
            current = _advance(current, conserved, data['scenario_transitions'][s][t])
        total += sum(current)
    return total / data['num_scenarios']


def random_solutions(data, seed, count):
    if count <= 0:
        return []
    errors = check_objects(data)
    if errors:
        raise ValueError('\n'.join(errors))
    if not _number(data.get('budget')) or data['budget'] < 0:
        raise ValueError('Feasible purchase sampling requires a finite nonnegative budget.')
    rng = random.Random(seed)
    available, costs, budget = _purchase_terms(data)
    order = [i for i, cost in enumerate(costs) if cost <= budget]
    plans = {}
    repeats = 0
    while len(plans) < count and repeats < 8:
        rng.shuffle(order)
        density = rng.random()
        remaining = budget
        mask = 0
        for i in order:
            if costs[i] <= remaining and rng.random() < density:
                mask |= 1 << i
                remaining -= costs[i]
        if mask in plans:
            repeats += 1
        else:
            plans[mask] = None
            repeats = 0

    # Complete the sample without replacement when random draws collide.
    if len(plans) < count:
        plans[0] = None
        prefixes = [(0, 0)]
        rng.shuffle(order)
        for i in order:
            if len(plans) >= count:
                break
            for j in range(len(prefixes)):
                mask, spent = prefixes[j]
                cost = spent + costs[i]
                if cost <= budget:
                    child = mask | (1 << i)
                    prefixes.append((child, cost))
                    plans[child] = None
                    if len(plans) == count:
                        break

    result = []
    for mask in plans:
        purchase = [(mask >> i) & 1 for i in range(len(available))]
        conserved = _conserved(data, available, purchase)
        occupancy = [list(_trajectory(data['initially_occupied'], conserved, years)) for years in data['scenario_transitions']]
        result.append({'purchase_parcel': purchase, 'occupied_territory': occupancy})
    return result
