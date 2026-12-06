import math
import random
from collections import Counter, defaultdict


OBJECTIVE_SENSE = 'minimize'
TOLERANCE = 1e-6


def _array(value):
    return isinstance(value, (list, tuple))


def _integer(value):
    return isinstance(value, int) and not isinstance(value, bool)


def _number(value):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False
    try:
        return math.isfinite(value)
    except OverflowError:
        return False


def _at(value, *indices):
    for i in indices:
        if not _array(value) or not _integer(i) or not 0 <= i < len(value):
            return None
        value = value[i]
    return value


def _sizes(data):
    days = data.get('num_periods')
    receivers = data.get('num_discharging_ports')
    classes = data.get('num_vessel_classes')
    if any(not _integer(n) or n < 1 for n in (days, receivers, classes)):
        raise ValueError('The period, discharging-port, and vessel-class counts must be positive integers.')
    return days, receivers + 1, classes


def _identifiers(data, field, expected, errors):
    values = data.get(field)
    if not _array(values):
        values = ()
        errors.append(f'{field} is missing its identifier list.')
    counts = Counter(v for v in values if _integer(v) and v in expected)
    for i, v in enumerate(values):
        if not _integer(v) or v not in expected:
            errors.append(f'{field}[{i}] has an invalid identifier {v!r}.')
        elif counts[v] > 1:
            errors.append(f'{field}[{i}] repeats identifier {v}.')
        elif field == 'periods' and v != i + 1:
            errors.append(f'Period {v} is out of chronological order.')
    for v in expected:
        if v not in counts:
            errors.append(f'{field} is missing identifier {v}.')
    return set(counts)


def _arc(data, k, record, nodes):
    if not isinstance(record, dict):
        raise ValueError('the arc record is missing')
    tail = _at(nodes, record.get('tail'))
    head = _at(nodes, record.get('head'))
    if tail is None or head is None:
        raise ValueError('both endpoints must identify existing network nodes')
    if tail == 'source' and isinstance(head, tuple):
        kind = 'source'
        j, t = head
        release = _at(data.get('initial_arrivals'), k, j, t)
        if not _integer(release) or release <= 0:
            raise ValueError('the source must enter a positive initial arrival of this class')
    elif isinstance(tail, tuple) and head == 'sink':
        kind = 'sink'
    elif isinstance(tail, tuple) and isinstance(head, tuple):
        j, t = tail
        h, u = head
        if j == h:
            kind = 'waiting'
            if u != t + 1:
                raise ValueError('waiting must advance exactly one period at the same port')
        else:
            kind = 'travel'
            origin = _at(data.get('port_role'), j)
            destination = _at(data.get('port_role'), h)
            if (origin, destination) not in (('production', 'consumption'), ('consumption', 'production')):
                raise ValueError('a voyage must join a loading port and a discharging port')
            elapsed = _at(data.get('travel_periods'), k, j, h)
            if not _integer(elapsed) or elapsed < 1 or u - t != elapsed:
                raise ValueError('voyage elapsed time must equal the positive class-specific lane duration')
    else:
        raise ValueError('the endpoints do not form a source, waiting, travel, or sink arc')
    if record.get('type') != kind:
        raise ValueError(f'the endpoints require arc type {kind!r}')
    return kind, tail, head


def _network(data, days, ports, classes):
    errors = []
    port_ids = _identifiers(data, 'ports', range(ports), errors)
    period_ids = _identifiers(data, 'periods', range(1, days + 1), errors)
    class_ids = _identifiers(data, 'vessel_classes', range(classes), errors)
    capacities = [_at(data.get('vessel_capacity'), k) for k in range(classes)]
    known_capacities = len(class_ids) == classes and all(_number(q) for q in capacities)
    loaders = []
    for j in sorted(port_ids):
        role = _at(data.get('port_role'), j)
        if role == 'production':
            loaders.append(j)
        elif role != 'consumption':
            errors.append(f'Port {j} lacks a valid production or consumption role.')
        if not known_capacities:
            errors.append(f'Port {j} storage cannot be compared with every vessel class capacity.')
            continue
        largest = max(capacities)
        for t in range(days):
            upper = _at(data.get('inventory_max'), j, t)
            if not _number(upper) or upper < largest:
                errors.append(f'Port {j}, period {t + 1} requires a storage capacity of at least {largest}.')
    if len(loaders) != 1:
        errors.append(f'Exactly one port must load cargo. The production ports are {loaders}.')

    records = data.get('nodes')
    if not _array(records):
        records = ()
        errors.append('The shared network node list is missing.')
    nodes = []
    for n, record in enumerate(records):
        key = None
        if isinstance(record, dict):
            kind = record.get('kind')
            if kind in ('source', 'sink'):
                key = kind
            elif kind == 'regular':
                j, day = record.get('port'), record.get('period')
                if _integer(j) and _integer(day) and j in port_ids and day in period_ids:
                    key = (j, day - 1)
        if key is None:
            errors.append(f'Node {n} must identify the source, the sink, or an existing port and period.')
        nodes.append(key)
    counts = Counter(nodes)
    for n, key in enumerate(nodes):
        if key is not None and counts[key] > 1:
            errors.append(f'Node {n} duplicates another node for the same network position.')
    for special in ('source', 'sink'):
        if not counts[special]:
            errors.append(f'The shared {special} node is missing.')
    for j in range(ports):
        for t in range(days):
            if not counts[j, t]:
                errors.append(f'The regular node for port {j}, period {t + 1} is missing.')

    arc_rows = data.get('arcs')
    if not _array(arc_rows):
        arc_rows = ()
    if len(arc_rows) != classes:
        errors.append(f'The network requires an arc list for each of its {classes} vessel classes.')
    rows = [[] for k in range(classes)]
    for k, row in enumerate(arc_rows):
        if not _array(row):
            errors.append(f'Class {k} lacks a directed arc list.')
            continue
        for a, record in enumerate(row):
            if k not in class_ids:
                errors.append(f'Arc {a} of class {k} lacks an existing vessel class.')
                continue
            try:
                rows[k].append(_arc(data, k, record, nodes))
            except ValueError as exc:
                errors.append(f'Class {k}, arc {a} violates its network definition because {exc}.')
    return errors, rows


def check_objects(data):
    try:
        sizes = _sizes(data)
    except (AttributeError, ValueError) as exc:
        return [str(exc)]
    errors, _ = _network(data, *sizes)
    return errors


def _matrix(solution, field, widths, errors):
    values = solution.get(field)
    if not _array(values) or len(values) != len(widths):
        errors.append(f'{field} requires {len(widths)} rows.')
        return
    for i, width in enumerate(widths):
        row = values[i]
        if not _array(row) or len(row) != width:
            errors.append(f'{field}[{i}] requires {width} entries.')
            continue
        for n, value in enumerate(row):
            if not _number(value):
                errors.append(f'{field}[{i}][{n}] must be a finite number.')


def _check(data, solution, days, ports, classes, rows):
    errors = []
    if not isinstance(solution, dict):
        return ['The solution must be a mapping containing all three decision arrays.']
    _matrix(solution, 'vessel_flow', [len(row) for row in rows], errors)
    _matrix(solution, 'ending_inventory', [days] * ports, errors)
    _matrix(solution, 'lost_production_or_stockout', [days] * ports, errors)
    if errors:
        return errors
    flows = solution['vessel_flow']
    inventory = solution['ending_inventory']
    shortage = solution['lost_production_or_stockout']
    berths = defaultdict(float)
    cargo = defaultdict(float)
    for k in range(classes):
        balance = defaultdict(float)
        released = defaultdict(float)
        for a, (kind, tail, head) in enumerate(rows[k]):
            value = flows[k][a]
            service = kind in ('travel', 'sink')
            if service:
                if min(abs(value), abs(value - 1)) > TOLERANCE:
                    errors.append(f'Class {k}, {kind} arc {a} requires binary vessel flow.')
            elif value < -TOLERANCE or abs(value - round(value)) > TOLERANCE:
                errors.append(f'Class {k}, {kind} arc {a} requires nonnegative integer vessel flow.')
            balance[tail] += value
            balance[head] -= value
            if kind == 'source':
                released[head] += value
            if service:
                berths[tail] += value
                cargo[tail] += data['vessel_capacity'][k] * value
        fleet = 0
        for j in range(ports):
            for t in range(days):
                arrival = data['initial_arrivals'][k][j][t]
                fleet += arrival
                if abs(released[j, t] - arrival) > TOLERANCE:
                    errors.append(f'Class {k}, port {j}, period {t + 1} must receive {arrival} vessels through the source.')
                if abs(balance[j, t]) > TOLERANCE:
                    errors.append(f'Class {k}, port {j}, period {t + 1} violates vessel flow conservation.')
        if abs(balance['source'] - fleet) > TOLERANCE:
            errors.append(f'Class {k} must enter the network with {fleet} vessels.')
        if abs(balance['sink'] + fleet) > TOLERANCE:
            errors.append(f'Class {k} must exit the network with {fleet} vessels.')
    for j in range(ports):
        sign = 1 if data['port_role'][j] == 'production' else -1
        previous = data['initial_inventory'][j]
        for t in range(days):
            location = f'Port {j}, period {t + 1}'
            stock = inventory[j][t]
            loss = shortage[j][t]
            if loss < -TOLERANCE:
                errors.append(f'{location} has negative lost production or stockout.')
            if stock < data['inventory_min'][j][t] - TOLERANCE:
                errors.append(f'{location} falls below minimum ending inventory.')
            if stock > data['inventory_max'][j][t] + TOLERANCE:
                errors.append(f'{location} exceeds maximum ending inventory.')
            if berths[j, t] > data['berth_limit'][j] + TOLERANCE:
                errors.append(f'{location} exceeds its berth limit across vessel classes.')
            expected = previous + sign * (data['production_or_consumption'][j][t] - cargo[j, t] - loss)
            if abs(stock - expected) > TOLERANCE:
                errors.append(f'{location} violates inventory balance with full transfers on travel and sink departures.')
            previous = stock
    return errors


def check_solution(data, solution):
    try:
        sizes = _sizes(data)
        errors, rows = _network(data, *sizes)
        if errors:
            return errors
        return _check(data, solution, *sizes, rows)
    except (AttributeError, IndexError, KeyError, TypeError, ValueError, OverflowError) as exc:
        return [f'An input needed to evaluate the vessel or inventory balances is invalid ({exc}).']


def solution_objective(data, solution):
    days, ports, classes = _sizes(data)
    sailing = math.fsum(data['arc_cost'][k][a] * solution['vessel_flow'][k][a]
                       for k in range(classes) for a in range(len(data['arcs'][k])))
    penalties = math.fsum(data['shortage_penalty'][j][t] * solution['lost_production_or_stockout'][j][t]
                          for j in range(ports) for t in range(days))
    return float(sailing + penalties)


def _routing_options(rows):
    sources = defaultdict(list)
    waits = defaultdict(list)
    services = defaultdict(list)
    for k, row in enumerate(rows):
        for a, (kind, tail, head) in enumerate(row):
            if kind == 'source':
                sources[k, head].append(a)
            elif kind == 'waiting':
                waits[k, tail].append(a)
            else:
                services[tail].append((k, a, head))
    return sources, waits, services


def _route(data, sizes, rows, options, rng, exits_only):
    days, ports, classes = sizes
    sources, waits, services = options
    flow = [[0] * len(row) for row in rows]
    available = [[list(by_day) for by_day in by_port] for by_port in data['initial_arrivals']]
    handled = [[0] * days for j in range(ports)]
    previous = list(data['initial_inventory'])
    for k in range(classes):
        for j in range(ports):
            for t in range(days):
                released = available[k][j][t]
                if released:
                    arcs = sources.get((k, (j, t)))
                    if not arcs:
                        return None
                    flow[k][rng.choice(arcs)] = released
    for t in range(days):
        for j in range(ports):
            cell = (j, t)
            sign = 1 if data['port_role'][j] == 'production' else -1
            raw = previous[j] + sign * data['production_or_consumption'][j][t]
            lower = data['inventory_min'][j][t]
            upper = data['inventory_max'][j][t]
            free = data['berth_limit'][j]
            choices = [item for item in services.get(cell, ())
                       if available[item[0]][j][t] and (not exits_only or item[2] == 'sink')]
            rng.shuffle(choices)
            choices.sort(key=lambda item: bool(waits.get((item[0], cell))))
            for k, a, head in choices:
                if free <= 0:
                    break
                if not available[k][j][t]:
                    continue
                if not exits_only and waits.get((k, cell)) and rng.random() < 0.33:
                    continue
                capacity = data['vessel_capacity'][k]
                after = raw - sign * capacity
                if (sign == 1 and after < lower) or (sign == -1 and after > upper):
                    continue
                flow[k][a] = 1
                available[k][j][t] -= 1
                if head != 'sink':
                    h, arrival = head
                    available[k][h][arrival] += 1
                handled[j][t] += capacity
                raw = after
                free -= 1
            for k in range(classes):
                left = available[k][j][t]
                if left:
                    arcs = waits.get((k, cell))
                    if not arcs:
                        return None
                    flow[k][rng.choice(arcs)] = left
                    available[k][j][t + 1] += left
            previous[j] = min(raw, upper) if sign == 1 else max(raw, lower)
            if not lower <= previous[j] <= upper:
                return None
    return flow, handled


def _complete_inventory(data, route, sizes, rng, vary):
    days, ports, _ = sizes
    flow, handled = route
    stocks = []
    shortages = []
    for j in range(ports):
        sign = 1 if data['port_role'][j] == 'production' else -1
        change = [sign * (data['production_or_consumption'][j][t] - handled[j][t]) for t in range(days)]
        lower = list(data['inventory_min'][j])
        upper = list(data['inventory_max'][j])
        # Restrict each interval to stocks from which the remaining route can be served.
        for t in range(days - 1, 0, -1):
            if sign == 1:
                lower[t - 1] = max(lower[t - 1], lower[t] - change[t])
            else:
                upper[t - 1] = min(upper[t - 1], upper[t] - change[t])
        stock_row = []
        loss_row = []
        previous = data['initial_inventory'][j]
        for t in range(days):
            raw = previous + change[t]
            lo = lower[t] if sign == 1 else max(lower[t], raw)
            hi = min(upper[t], raw) if sign == 1 else upper[t]
            if lo > hi + TOLERANCE:
                return None
            if vary and lo < hi:
                stock = rng.uniform(lo, hi)
            else:
                stock = hi if sign == 1 else lo
            loss_row.append(max(0.0, sign * (raw - stock)))
            stock_row.append(stock)
            previous = stock
        stocks.append(stock_row)
        shortages.append(loss_row)
    return {'vessel_flow': [list(row) for row in flow], 'ending_inventory': stocks,
            'lost_production_or_stockout': shortages}


def random_solutions(data, seed, count):
    if count <= 0:
        return []
    rng = random.Random(seed)
    sizes = _sizes(data)
    errors, rows = _network(data, *sizes)
    if errors:
        return []
    options = _routing_options(rows)
    results = []
    saved_route = None
    for attempt in range(max(32, 8 * count)):
        exits_only = attempt % 4 == 0
        route = _route(data, sizes, rows, options, rng, exits_only)
        if route is None:
            route = saved_route
        if route is None:
            continue
        candidate = _complete_inventory(data, route, sizes, rng, vary=attempt > 0)
        if candidate is None or _check(data, candidate, *sizes, rows):
            continue
        saved_route = route
        if candidate not in results:
            results.append(candidate)
            if len(results) == count:
                break
    return results
