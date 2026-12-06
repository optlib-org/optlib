import itertools
import math
import random

OBJECTIVE_SENSE = 'maximize'


def _sequence(value):
    return isinstance(value, (list, tuple))


def _item(values, index):
    if _sequence(values) and type(index) is int and 0 <= index < len(values):
        return values[index]
    return None


def _number(value):
    if not isinstance(value, (int, float)):
        return False
    try:
        return math.isfinite(value)
    except OverflowError:
        return False


def _close(a, b):
    return math.isclose(a, b, rel_tol=1e-9, abs_tol=1e-6)


def _above(a, b):
    return a > b and not _close(a, b)


def _area_above(area, limit):
    return area > limit and not math.isclose(area, limit, rel_tol=1e-12, abs_tol=1e-10)


def _polygon(value):
    if not _sequence(value) or len(value) < 3:
        return None
    points = []
    for point in value:
        if not _sequence(point) or len(point) != 2 or not all(_number(x) for x in point):
            return None
        points.append(tuple(point))
    edges = list(zip(points, points[1:] + points[:1]))
    if sum(a[0] * b[1] - a[1] * b[0] for a, b in edges) == 0:
        return None
    return [(a, b) for a, b in edges if a != b]


def _share_boundary(first, second):
    for a, b in first:
        dx, dy = b[0] - a[0], b[1] - a[1]
        axis = 0 if abs(dx) >= abs(dy) else 1
        low, high = sorted((a[axis], b[axis]))
        for c, d in second:
            if dx * (c[1] - a[1]) != dy * (c[0] - a[0]):
                continue
            if dx * (d[1] - a[1]) != dy * (d[0] - a[0]):
                continue
            other_low, other_high = sorted((c[axis], d[axis]))
            if max(low, other_low) < min(high, other_high):
                return True
    return False


def _forest(data):
    errors = []
    units = data.get('management_units')
    n = data.get('num_management_units')
    if not _sequence(units):
        errors.append('The original management unit inventory is missing or malformed.')
        units = []
    if type(n) is not int or n < 0 or len(units) != n:
        errors.append('The original management unit inventory does not match num_management_units.')
    graph, polygons, bounds = {}, {}, []
    for position, i in enumerate(units):
        if type(i) is not int or i < 0 or (type(n) is int and i >= n) or i in graph:
            errors.append(f'Original management unit at position {position} has an invalid or repeated identifier {i!r}.')
            continue
        graph[i] = set()
        edges = _polygon(_item(data.get('forest_map'), position))
        if edges is None:
            continue
        polygons[i] = edges
        xs = [a[0] for a, b in edges]
        ys = [a[1] for a, b in edges]
        bounds.append((min(xs), max(xs), min(ys), max(ys), i))
    bounds.sort()
    for pos, (_, right, bottom, top, i) in enumerate(bounds):
        for k in range(pos + 1, len(bounds)):
            left, _, other_bottom, other_top, j = bounds[k]
            if left > right:
                break
            if other_bottom <= top and bottom <= other_top and _share_boundary(polygons[i], polygons[j]):
                graph[i].add(j)
                graph[j].add(i)
    return graph, set(polygons), errors


def _components(members, graph):
    remaining = set(members)
    while remaining:
        start = remaining.pop()
        component, stack = {start}, [start]
        while stack:
            neighbors = graph[stack.pop()] & remaining
            remaining.difference_update(neighbors)
            component.update(neighbors)
            stack.extend(neighbors)
        yield component


def _members(raw, graph):
    if not _sequence(raw) or not raw:
        return None
    if any(type(i) is not int or i not in graph for i in raw):
        return None
    members = frozenset(raw)
    return members if len(members) == len(raw) else None


def _area_condition(data, members):
    areas = [_item(data.get('unit_areas'), i) for i in members]
    limit = data.get('max_opening_area')
    if not _number(limit) or not all(_number(area) for area in areas):
        return 'the area limit cannot be checked because an area or the limit is unavailable'
    area = math.fsum(areas)
    if _area_above(area, limit):
        return f'area {area:g} ha exceeds the limit of {limit:g} ha'
    return None


def _opening_conditions(data, members, graph, mapped):
    if members is None:
        return ['membership must be a nonempty set of distinct original units']
    issues = []
    if len(members) > 1:
        if not members <= mapped:
            issues.append('connectivity cannot be checked because a member polygon is unavailable')
        elif len(next(_components(members, graph))) != len(members):
            issues.append('the member units are disconnected')
    area_issue = _area_condition(data, members)
    if area_issue:
        issues.append(area_issue)
    return issues


def check_objects(data):
    graph, mapped, errors = _forest(data)
    for i in graph:
        issue = _area_condition(data, [i])
        if issue:
            errors.append(f'Original management unit {i}: {issue}.')
    edges = data.get('adjacency_edges')
    if not _sequence(edges):
        errors.append('The adjacency pair field is missing or malformed.')
        edges = []
    for k, pair in enumerate(edges):
        label = f'Adjacency pair {k} {pair!r}'
        if not _sequence(pair) or len(pair) != 2 or any(type(i) is not int or i not in graph for i in pair) or pair[0] == pair[1]:
            errors.append(f'{label} must name two distinct original units.')
        elif any(i not in mapped for i in pair):
            errors.append(f'{label} has an unavailable polygon, so shared boundary cannot be checked.')
        elif pair[1] not in graph[pair[0]]:
            errors.append(f'{label} shares no positive-length boundary segment.')
    groups = data.get('generalized_management_units')
    if not _sequence(groups):
        errors.append('The generalized management unit field is missing or malformed.')
        groups = []
    for g, raw in enumerate(groups):
        issues = _opening_conditions(data, _members(raw, graph), graph, mapped)
        if issues:
            errors.append(f'Generalized management unit {g} {raw!r}: ' + ', and '.join(issues) + '.')
    return errors


def _decode(selected, group_count, periods):
    picks = [[] for _ in range(periods)]
    errors = []
    if not _sequence(selected) or len(selected) != group_count:
        return picks, ['harvest_selected must have one row per generalized management unit.']
    for g, row in enumerate(selected):
        if not _sequence(row) or len(row) != periods:
            errors.append(f'harvest_selected row {g} must have one entry per period.')
            continue
        for t, value in enumerate(row):
            if _number(value) and abs(value - 1) <= 1e-6:
                picks[t].append(g)
            elif not _number(value) or abs(value) > 1e-6:
                errors.append(f'harvest_selected[{g}][{t}] must be binary.')
    return picks, errors


def _eligible(data, i, t):
    age = data['initial_ages'][i] + (t + 1) * data['period_length_years']
    rotation = _item(data['minimum_rotation_ages'], data['forest_types'][i])
    if not _number(age) or not _number(rotation):
        raise ValueError(f'Missing age or rotation data for original unit {i}.')
    return age >= rotation


def _assess(data, picks, graph, mapped):
    groups = data['generalized_management_units']
    visits = {i: [] for i in graph}
    errors, volumes = [], []
    for t, chosen in enumerate(picks):
        owners = {}
        for g in chosen:
            members = _members(groups[g], graph)
            issues = _opening_conditions(data, members, graph, mapped)
            if issues:
                errors.append(f'Selected opening {g} in period {t}: ' + ', and '.join(issues) + '.')
            if members is None:
                continue
            touching = set()
            for i in members:
                touching.update(owners.get(i, ()))
                for j in graph[i]:
                    touching.update(owners.get(j, ()))
            for h in sorted(touching):
                errors.append(f'Selected openings {h} and {g} overlap or are adjacent in period {t}.')
            for i in members:
                owners.setdefault(i, []).append(g)
                visits[i].append(t)
        for i in sorted(owners):
            if not _eligible(data, i, t):
                errors.append(f'Original unit {i} is below its rotation age in period {t}.')
        if len(owners) > 1 and any(i not in mapped for i in owners):
            errors.append(f'A harvested unit lacks a polygon needed to check spatial restrictions in period {t}.')
        for component in _components(owners, graph):
            issue = _area_condition(data, component)
            if issue:
                errors.append(f'Harvested component {sorted(component)} in period {t}: {issue}.')
        volume = math.fsum(data['harvest_volumes'][i][t] for i in owners)
        if t:
            previous = volumes[-1]
            if _above(data['lower_flow_ratio'] * previous, volume):
                errors.append(f'Harvest volume in period {t} is below the lower flow bound.')
            if _above(volume, data['upper_flow_ratio'] * previous):
                errors.append(f'Harvest volume in period {t} exceeds the upper flow bound.')
        volumes.append(volume)
    for i, times in visits.items():
        if len(times) > 1:
            errors.append(f'Original unit {i} belongs to {len(times)} selected openings across the horizon.')
    if all(len(set(times)) <= 1 for times in visits.values()):
        areas = data['unit_areas']
        total_area = math.fsum(areas[i] for i in graph)
        if total_area <= 0:
            errors.append('The forest has no positive total area for the ending-age calculation.')
        else:
            weighted_age = math.fsum(areas[i] * (data['ending_ages_if_cut'][i][times[0]] if times else data['ending_ages_if_uncut'][i]) for i, times in visits.items())
            average = weighted_age / total_area
            if _above(data['target_ending_age'], average):
                errors.append(f'Area-weighted ending age {average:g} years is below the target.')
    return errors, volumes


def check_solution(data, solution):
    graph, mapped, errors = _forest(data)
    periods = data.get('num_periods')
    groups = data.get('generalized_management_units')
    if type(periods) is not int or periods < 1 or not _sequence(groups):
        return errors + ['The planning periods or the opening inventory cannot be indexed.']
    if not isinstance(solution, dict):
        return errors + ['The solution must contain harvest_selected and period_harvest_volume.']
    picks, decision_errors = _decode(solution.get('harvest_selected'), len(groups), periods)
    errors.extend(decision_errors)
    reported = solution.get('period_harvest_volume')
    has_volumes = _sequence(reported) and len(reported) == periods
    if not has_volumes:
        errors.append('period_harvest_volume must have one entry per period.')
    else:
        for t, value in enumerate(reported):
            if not _number(value) or value < -1e-6:
                errors.append(f'period_harvest_volume[{t}] must be finite and nonnegative.')
    if decision_errors:
        return errors
    try:
        schedule_errors, volumes = _assess(data, picks, graph, mapped)
    except (IndexError, KeyError, TypeError, ValueError, OverflowError) as exc:
        return errors + [f'A required stand or period attribute cannot be evaluated ({exc}).']
    errors.extend(schedule_errors)
    if has_volumes:
        for t, volume in enumerate(volumes):
            if _number(reported[t]) and not _close(reported[t], volume):
                errors.append(f'Period {t} reports {reported[t]:g} volume units, but the harvested stands yield {volume:g}.')
    return errors


def solution_objective(data, solution):
    groups = data['generalized_management_units']
    picks, errors = _decode(solution['harvest_selected'], len(groups), data['num_periods'])
    if errors:
        raise ValueError(errors[0])
    revenue = data['discounted_net_revenues']
    return math.fsum(revenue[i][t] for t, chosen in enumerate(picks) for i in {i for g in chosen for i in groups[g]})


def _small_plans(graph, options, opening_index, periods, rng):
    units = list(graph)
    rng.shuffle(units)
    for i in units:
        rng.shuffle(options[i])
    for assignment in itertools.product(*(options[i] for i in units)):
        harvested = [set() for _ in range(periods)]
        for i, t in zip(units, assignment):
            if t >= 0:
                harvested[t].add(i)
        picks = [[] for _ in range(periods)]
        representable = True
        for t, members in enumerate(harvested):
            for component in _components(members, graph):
                g = opening_index.get(frozenset(component))
                if g is None:
                    representable = False
                    break
                picks[t].append(g)
            if not representable:
                break
        if representable:
            yield picks


def _sample_plan(data, candidates, periods, rng):
    picks = [[] for _ in range(periods)]
    used = set()
    previous = 0.0
    for t, candidates_t in enumerate(candidates):
        blocked = set()
        pool = [entry for entry in candidates_t if entry[1].isdisjoint(used)]
        volume = 0.0
        if t == 0:
            typical = max(1, data['num_management_units'] // periods)
            quota = rng.randint(1, typical if rng.random() < 0.2 else min(3, typical))
        else:
            low = previous * data['lower_flow_ratio']
            high = previous * data['upper_flow_ratio']
            target = rng.uniform(low, high)
        while pool:
            if t == 0:
                if len(picks[t]) >= quota:
                    break
                entry = rng.choice(pool)
            else:
                if not _above(low, volume) and (volume >= target or rng.random() < 0.65):
                    break
                pool = [entry for entry in pool if not _above(volume + entry[3], high)]
                if not pool:
                    break
                if rng.random() < 0.75:
                    pool.sort(key=lambda entry: abs(volume + entry[3] - target))
                    entry = rng.choice(pool[:3])
                else:
                    entry = rng.choice(pool)
            g, members, neighborhood, increment = entry
            picks[t].append(g)
            used.update(members)
            blocked.update(neighborhood)
            volume += increment
            pool = [entry for entry in pool if entry[1].isdisjoint(blocked)]
        if t and (_above(low, volume) or _above(volume, high)):
            return None
        previous = volume
    return picks


def random_solutions(data, seed, count):
    if count <= 0:
        return []
    rng = random.Random(seed)
    periods = data['num_periods']
    groups = data['generalized_management_units']
    graph, mapped, inventory_errors = _forest(data)
    if inventory_errors:
        return []
    options = {i: [-1] + [t for t in range(periods) if _eligible(data, i, t)] for i in graph}
    opening_index = {}
    for g, raw in enumerate(groups):
        members = _members(raw, graph)
        if not _opening_conditions(data, members, graph, mapped):
            opening_index[members] = g
    results, seen = [], set()

    def record(picks):
        signature = tuple(tuple(sorted(chosen)) for chosen in picks)
        if signature in seen:
            return
        seen.add(signature)
        errors, volumes = _assess(data, signature, graph, mapped)
        if errors or any(not _number(v) or v < -1e-6 for v in volumes):
            return
        selected = [[0] * periods for _ in groups]
        for t, chosen in enumerate(signature):
            for g in chosen:
                selected[g][t] = 1
        results.append({'harvest_selected': selected, 'period_harvest_volume': volumes})

    if math.prod(len(choices) for choices in options.values()) <= 12000:
        for picks in _small_plans(graph, options, opening_index, periods, rng):
            record(picks)
            if len(results) == count:
                break
        return results
    candidates = [[] for _ in range(periods)]
    for members, g in opening_index.items():
        neighborhood = members.union(*(graph[i] for i in members))
        for t in range(periods):
            if all(t in options[i] for i in members):
                volume = math.fsum(data['harvest_volumes'][i][t] for i in members)
                candidates[t].append((g, members, neighborhood, volume))
    empty = [[] for _ in range(periods)]
    if count > 1:
        record(empty)
    for _ in range(max(100, 40 * count)):
        picks = _sample_plan(data, candidates, periods, rng)
        if picks is not None:
            record(picks)
        if len(results) == count:
            break
    if len(results) < count:
        record(empty)
    rng.shuffle(results)
    return results
