import random
import numpy as np


OBJECTIVE_SENSE = 'minimize'
ATOL = 1e-6
RTOL = 1e-6


def _binary_field(solution, name, shape, errors):
    try:
        values = np.asarray(solution[name])
    except (KeyError, TypeError, ValueError, OverflowError):
        errors.append(f'{name} must be a rectangular array of binary values.')
        return None
    if values.shape != shape:
        errors.append(f'{name} has shape {values.shape}, expected {shape}.')
        return None
    if values.dtype.kind not in 'biuf':
        errors.append(f'{name} must contain numeric binary values.')
        return None
    values = values.astype(float, copy=False)
    zero = np.isclose(values, 0.0, atol=ATOL, rtol=RTOL)
    one = np.isclose(values, 1.0, atol=ATOL, rtol=RTOL)
    invalid = np.argwhere(~(zero | one))
    if invalid.size:
        index = tuple(int(i) for i in invalid[0])
        errors.append(f'{name}{index} must be binary, received {values[index]}.')
        return None
    return one


def check_solution(data, solution):
    n = data['num_boats']
    periods = data['num_periods']
    errors = []
    hosts = _binary_field(solution, 'is_host', (n,), errors)
    visits = _binary_field(solution, 'guest_visits', (n, n, periods), errors)
    if hosts is None or visits is None:
        return errors

    departures = visits.sum(axis=1)
    bad = np.argwhere(hosts[:, None] & (departures > 0))
    if bad.size:
        g, t = bad[0]
        errors.append(f'Host crew {g} makes a guest visit in period {t}.')
    bad = np.argwhere(~hosts[:, None] & (departures != 1))
    if bad.size:
        g, t = bad[0]
        errors.append(f'Guest crew {g} makes {departures[g, t]} visits in period {t}, which requires exactly one.')
    bad = np.argwhere(~hosts[:, None] & visits.any(axis=0))
    if bad.size:
        j, t = bad[0]
        errors.append(f'Nonhost boat {j} receives a visit in period {t}.')

    crews = np.asarray(data['crew_sizes'], dtype=float)
    capacity = np.asarray(data['boat_capacities'], dtype=float)[:, None]
    aboard = crews[:, None] + np.einsum('g,gjt->jt', crews, visits)
    bad = np.argwhere(hosts[:, None] & (aboard > capacity + ATOL + RTOL * np.abs(capacity)))
    if bad.size:
        j, t = bad[0]
        errors.append(f'Host {j} has {aboard[j, t]:g} people aboard in period {t} and capacity {capacity[j, 0]:g}.')

    bad = np.argwhere(~hosts[:, None] & hosts[None, :] & (visits.sum(axis=2) > 1))
    if bad.size:
        g, j = bad[0]
        errors.append(f'Guest crew {g} visits host {j} more than once.')

    guests = np.flatnonzero(~hosts)
    for i, g in enumerate(guests):
        for k in guests[i + 1:]:
            together = np.any(visits[g, hosts, :] & visits[k, hosts, :], axis=0)
            times = np.flatnonzero(together)
            if len(times) > 1:
                errors.append(f'Guest crews {g} and {k} meet in periods {times[0]} and {times[1]}.')
                return errors
    return errors


def solution_objective(data, solution):
    return float(sum(float(value) for value in solution['is_host']))


def _place_guest(g, hosts, groups, free, crews, periods, rng):
    choices = [[j for j, host in enumerate(hosts)
                if host and j != g and free[j][t] >= crews[g]]
               for t in range(periods)]
    if any(not row for row in choices):
        return None
    order = list(range(periods))
    rng.shuffle(order)
    order.sort(key=lambda t: len(choices[t]))
    route = [-1] * periods
    used = set()
    met = set()
    for t in order:
        available = [j for j in choices[t]
                     if j not in used and met.isdisjoint(groups[j][t])]
        if not available:
            return None
        # An empty host lets this crew save its meetings for later periods.
        rng.shuffle(available)
        j = min(available, key=lambda h: len(groups[h][t]))
        route[t] = j
        used.add(j)
        met.update(groups[j][t])
    for t, j in enumerate(route):
        groups[j][t].append(g)
        free[j][t] -= crews[g]
    return route


def random_solutions(data, seed, count):
    if count <= 0:
        return []
    rng = random.Random(seed)
    n = data['num_boats']
    periods = data['num_periods']
    caps = data['boat_capacities']
    crews = data['crew_sizes']
    eligible = [periods == 0 or crews[j] <= caps[j] for j in range(n)]
    required_guests = [g for g in range(n) if not eligible[g]]
    optional = [j for j in range(n) if eligible[j]]
    for g in required_guests:
        if sum(caps[j] - crews[j] >= crews[g] for j in optional) < periods:
            return []

    results = []
    seen = set()
    for attempt in range(max(64, 20 * count)):
        hosts = eligible.copy()
        groups = [[[] for t in range(periods)] for j in range(n)]
        free = [[caps[j] - crews[j]] * periods for j in range(n)]
        routes = [None] * n
        rng.shuffle(required_guests)
        required_guests.sort(key=lambda g: crews[g], reverse=True)
        for g in required_guests:
            routes[g] = _place_guest(g, hosts, groups, free, crews, periods, rng)
            if routes[g] is None:
                break
        else:
            rng.shuffle(optional)
            target = rng.randrange(len(optional) + 1)
            converted = 0
            for g in optional:
                if converted == target:
                    break
                if any(groups[g]):
                    continue
                route = _place_guest(g, hosts, groups, free, crews, periods, rng)
                if route is not None:
                    hosts[g] = False
                    routes[g] = route
                    converted += 1
            signature = tuple(None if route is None else tuple(route) for route in routes)
            if signature in seen:
                continue
            seen.add(signature)
            visits = [[[0] * periods for j in range(n)] for g in range(n)]
            for g, route in enumerate(routes):
                if route is not None:
                    for t, j in enumerate(route):
                        visits[g][j][t] = 1
            results.append({'is_host': [int(host) for host in hosts], 'guest_visits': visits})
            if len(results) == count:
                break
    return results