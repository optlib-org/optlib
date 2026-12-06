"""Solution checker for thermal unit commitment.

A solution gives each unit's on/off status and output in every hourly period; a unit starts up in a period when it
is on after being off in the previous one (before period 0, its initial status) and shuts down when it is off after
being on. Requirements: a committed unit produces between its minimum stable output Pmin and its capacity Pmax, and
at most Pmin plus the total length of its fuel-cost segments; an off unit produces nothing. Output changes between
consecutive periods within the ramp limits (RU while on, SU at a startup, RD while on, SD at a shutdown; the
initial output is init_power). A unit that starts stays on for UT periods and a unit that shuts down stays off for
DT periods, counting its initial run of init_hours. In every period the units' outputs sum to the demand and their
committed headroom (Pmax minus output) covers the spinning reserve requirement. The objective is the no-load cost of
every committed unit-hour, the startup costs, and the fuel cost of the output above Pmin, filled into the unit's
segments from the cheapest slope up.
"""
import math
import random


OBJECTIVE_SENSE = 'minimize'
TOLERANCE = 1e-6

SOLUTION_FIELDS = {
    'commitment': 'commitment[g][t] is 1 if unit g is on in hourly period t and 0 if it is off, for units g in '
                  '0..G-1 and periods t in 0..T-1.',
    'power': 'power[g][t] is the output of unit g in period t in MW; 0 when the unit is off.'
}


def _real(value):
    if value is None or isinstance(value, (str, bytes)):
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def _leq(a, b):
    return a <= b + TOLERANCE + TOLERANCE * max(abs(a), abs(b))


def _close(a, b):
    return abs(a - b) <= TOLERANCE + TOLERANCE * max(abs(a), abs(b))


def _matrix(solution, field, units, periods, issues):
    table = solution.get(field) if isinstance(solution, dict) else None
    if not isinstance(table, (list, tuple)) or len(table) != units or any(
            not isinstance(row, (list, tuple)) or len(row) != periods for row in table):
        issues.append(f'{field} must be a list of {units} units with {periods} periods each.')
        return None
    return [[_real(value) for value in row] for row in table]


def _fuel(data, g, above):
    """Cheapest fuel cost of producing ``above`` MW over Pmin in unit g's segments."""
    segments = sorted(zip(data['fuel_slope'][g], data['seg_len'][g]))
    if above <= 0 or not segments:
        return above * segments[0][0] if segments else 0.0
    cost = []
    for slope, size in segments:
        part = min(above, size)
        cost.append(slope * part)
        above -= part
        if above <= 0:
            break
    if above > 0:
        cost.append(segments[-1][0] * above)
    return math.fsum(cost)


def check_solution(data, solution):
    units, periods = int(data['G']), int(data['T'])
    issues = []
    status = _matrix(solution, 'commitment', units, periods, issues)
    power = _matrix(solution, 'power', units, periods, issues)
    if status is None or power is None:
        return issues
    for g in range(units):
        for t in range(periods):
            if status[g][t] is None or min(abs(status[g][t]), abs(status[g][t] - 1)) > TOLERANCE:
                issues.append(f'commitment[{g}][{t}] must be 0 or 1; got {solution["commitment"][g][t]!r}.')
            if power[g][t] is None:
                issues.append(f'power[{g}][{t}] must be a finite number.')
    if issues:
        return issues
    on = [[round(value) for value in row] for row in status]
    for g in range(units):
        pmin, pmax = data['Pmin'][g], data['Pmax'][g]
        top = min(pmax, pmin + math.fsum(data['seg_len'][g]))
        before_on, before_power = int(data['init_on'][g]), data['init_power'][g]
        hours = data['init_hours'][g]
        if before_on == 1:
            forced = range(min(max(0, data['UT'][g] - hours), periods))
            for t in forced:
                if not on[g][t]:
                    issues.append(f'Unit {g} must stay on in period {t} to complete its minimum up time '
                                  f'{data["UT"][g]} after {hours} initial hours on.')
        else:
            forced = range(min(max(0, data['DT'][g] + hours), periods))
            for t in forced:
                if on[g][t]:
                    issues.append(f'Unit {g} must stay off in period {t} to complete its minimum down time '
                                  f'{data["DT"][g]} after {-hours} initial hours off.')
        for t in range(periods):
            p, u = power[g][t], on[g][t]
            previous_on = before_on if t == 0 else on[g][t - 1]
            previous_power = before_power if t == 0 else power[g][t - 1]
            start = int(u == 1 and previous_on == 0)
            stop = int(u == 0 and previous_on == 1)
            if u:
                if not (_leq(pmin, p) and _leq(p, top)):
                    issues.append(f'Unit {g} is on in period {t} with output {p:g} MW outside [{pmin:g}, {top:g}] '
                                  '(Pmin to the smaller of Pmax and Pmin plus its fuel segments).')
            elif not _close(p, 0.0):
                issues.append(f'Unit {g} is off in period {t} but produces {p:g} MW.')
            if not _leq(p - previous_power, data['RU'][g] * previous_on + data['SU'][g] * start):
                issues.append(f'Unit {g} raises its output from {previous_power:g} to {p:g} MW in period {t}, beyond '
                              'its ' + ('startup' if start else 'ramp-up') + ' limit.')
            if not _leq(previous_power - p, data['RD'][g] * u + data['SD'][g] * stop):
                issues.append(f'Unit {g} lowers its output from {previous_power:g} to {p:g} MW in period {t}, beyond '
                              'its ' + ('shutdown' if stop else 'ramp-down') + ' limit.')
            if start and any(not on[g][k] for k in range(t, min(periods, t + data['UT'][g]))):
                issues.append(f'Unit {g} starts in period {t} and does not stay on for its minimum up time '
                              f'{data["UT"][g]}.')
            if stop and any(on[g][k] for k in range(t, min(periods, t + data['DT'][g]))):
                issues.append(f'Unit {g} shuts down in period {t} and does not stay off for its minimum down time '
                              f'{data["DT"][g]}.')
    for t in range(periods):
        supplied = math.fsum(power[g][t] for g in range(units))
        if not _close(supplied, data['demand'][t]):
            issues.append(f'Period {t}: the units produce {supplied:g} MW, but the demand is {data["demand"][t]:g} MW.')
        headroom = math.fsum(data['Pmax'][g] * on[g][t] - power[g][t] for g in range(units))
        if not _leq(data['reserve_req'][t], headroom):
            issues.append(f'Period {t}: the committed headroom {headroom:g} MW falls short of the spinning reserve '
                          f'requirement {data["reserve_req"][t]:g} MW.')
    return issues


def solution_objective(data, solution):
    total = []
    for g in range(int(data['G'])):
        previous = int(data['init_on'][g])
        for t in range(int(data['T'])):
            u = round(float(solution['commitment'][g][t]))
            p = float(solution['power'][g][t])
            if u:
                total.append(data['no_load_cost'][g])
                total.append(_fuel(data, g, p - data['Pmin'][g]))
                if not previous:
                    total.append(data['start_cost'][g])
            previous = u
    return float(math.fsum(total))


def _hour(rng, data, t, ranges, forced, on, run, keep):
    """Outputs of the units committed in hour t, or None when the random choice misses the demand or reserve."""
    pmax = data['Pmax']
    demand, reserve = data['demand'][t], data['reserve_req'][t]
    chosen = forced[:]
    lows = math.fsum(ranges[g][0] for g in chosen)
    if lows > demand:
        return None
    others = [g for g in ranges if g not in chosen]
    rng.shuffle(others)
    others.sort(key=lambda g: (0 if on[g] and rng.random() < keep else 1, -(pmax[g] - ranges[g][0]) * rng.random()))
    for g in others:
        highs = math.fsum(ranges[c][1] for c in chosen)
        capacity = math.fsum(pmax[c] for c in chosen)
        if highs >= demand and capacity - demand >= reserve and rng.random() < 0.5:
            break
        if lows + ranges[g][0] <= demand:
            chosen.append(g)
            lows += ranges[g][0]
    highs = math.fsum(ranges[c][1] for c in chosen)
    if highs < demand or math.fsum(pmax[c] for c in chosen) - demand < reserve:
        return None
    extra = demand - lows
    level = {g: ranges[g][0] for g in chosen}
    if rng.random() < 0.7:
        # Raise few units, so that the others stay at their minimum output and can shut down next hour.
        order = chosen[:]
        rng.shuffle(order)
        order.sort(key=lambda g: level[g] <= data['Pmin'][g])
        for g in order:
            part = min(extra, ranges[g][1] - level[g])
            level[g] += part
            extra -= part
    weights = {g: (ranges[g][1] - ranges[g][0]) * rng.uniform(0.2, 1.0) for g in chosen}
    while extra > 1e-9:
        open_units = [g for g in chosen if level[g] < ranges[g][1] - 1e-12 and weights[g] > 0]
        if not open_units:
            return None
        share = math.fsum(weights[g] for g in open_units)
        used = 0.0
        for g in open_units:
            part = min(extra * weights[g] / share, ranges[g][1] - level[g])
            level[g] += part
            used += part
        extra -= used
    if t + 1 < len(data['demand']):
        # The units that cannot shut down next hour must be able to ramp down to its demand.
        floor = math.fsum(max(data['Pmin'][g], level[g] - data['RD'][g]) for g in chosen
                          if level[g] > data['SD'][g] or (run[g] + 1 if on[g] else 1) < data['UT'][g])
        if floor > data['demand'][t + 1]:
            return None
    return level


def _schedule(rng, data):
    """Hour by hour, commit the units that must stay on and a random choice of the others whose minimum output
    still fits under the demand, until their output ranges reach the demand and their capacity covers the reserve;
    then spread the demand over the committed units' ranges at random."""
    units, periods = int(data['G']), int(data['T'])
    pmin, pmax = data['Pmin'], data['Pmax']
    top = [min(pmax[g], pmin[g] + math.fsum(data['seg_len'][g])) for g in range(units)]
    on = [int(data['init_on'][g]) for g in range(units)]
    power = [float(data['init_power'][g]) for g in range(units)]
    run = [abs(int(data['init_hours'][g])) for g in range(units)]
    keep = rng.uniform(0.5, 0.95)
    commitment = [[0] * periods for _ in range(units)]
    output = [[0.0] * periods for _ in range(units)]
    for t in range(periods):
        ranges = {}
        forced = []
        for g in range(units):
            if on[g]:
                low = max(pmin[g], power[g] - data['RD'][g])
                high = min(top[g], power[g] + data['RU'][g])
                may_stop = run[g] >= data['UT'][g] and power[g] <= data['SD'][g]
            else:
                low = max(pmin[g], power[g] - data['RD'][g])
                high = min(top[g], power[g] + data['SU'][g])
                may_stop = True
                if run[g] < data['DT'][g]:
                    low, high = 1.0, 0.0
            if low <= high:
                ranges[g] = (low, high)
            if on[g] and not may_stop:
                if g not in ranges:
                    return None
                forced.append(g)
        level = None
        for _ in range(30):
            level = _hour(rng, data, t, ranges, forced, on, run, keep)
            if level is not None:
                break
        if level is None:
            return None
        for g in range(units):
            now = 1 if g in level else 0
            run[g] = run[g] + 1 if now == on[g] else 1
            on[g] = now
            power[g] = level.get(g, 0.0)
            commitment[g][t] = now
            output[g][t] = power[g]
    return {'commitment': commitment, 'power': output}


def random_solutions(data, seed, count):
    if count <= 0:
        return []
    rng = random.Random(seed)
    solutions = []
    seen = set()
    for _ in range(30 * count):
        if len(solutions) >= count:
            break
        candidate = _schedule(rng, data)
        if candidate is None:
            continue
        key = repr(candidate)
        if key in seen or check_solution(data, candidate):
            continue
        seen.add(key)
        solutions.append(candidate)
    return solutions
