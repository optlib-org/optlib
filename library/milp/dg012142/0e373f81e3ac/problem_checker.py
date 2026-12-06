import math
import random


OBJECTIVE_SENSE = 'minimize'
TOLERANCE = 1e-6


def _sequence(value):
    return isinstance(value, (list, tuple))


def _finite(value):
    if not isinstance(value, (int, float)):
        return False
    try:
        return math.isfinite(value)
    except OverflowError:
        return False


def _index(value, size):
    return type(value) is int and 0 <= value < size


def _successors_first(links):
    components = [[] for _ in links]
    remaining = [len(row) for row in links]
    for i, row in enumerate(links):
        for j, units in row:
            components[j].append(i)
    ready = [i for i, degree in enumerate(remaining) if degree == 0]
    order = []
    while ready:
        j = ready.pop()
        order.append(j)
        for i in components[j]:
            remaining[i] -= 1
            if remaining[i] == 0:
                ready.append(i)
    return order


def _reachable(links, start):
    visited = {start}
    pending = [start]
    while pending:
        i = pending.pop()
        for j, units in links[i]:
            if j not in visited:
                visited.add(j)
                pending.append(j)
    return visited


def check_objects(data):
    errors = []
    n = data.get('num_items')
    periods = data.get('num_periods')
    if type(n) is not int or n < 0:
        return ['Item identities cannot be checked without a valid num_items.']
    valid_horizon = type(periods) is int and periods >= 0
    demand = data.get('demand')
    ends = data.get('end_items')
    if not _sequence(ends):
        errors.append('The end_items list is missing or malformed.')
        ends = []
    declared = set()
    for position, i in enumerate(ends):
        if not _index(i, n):
            errors.append(f'End item at position {position} does not identify a manufactured item.')
            continue
        if i in declared:
            errors.append(f'End item {i} is listed more than once.')
            continue
        declared.add(i)
        row = demand.get(str(i)) if isinstance(demand, dict) else None
        if (not valid_horizon or not _sequence(row) or len(row) != periods
                or not all(_finite(q) and q >= 0 for q in row)):
            errors.append(f'End item {i} lacks a valid external demand quantity for every period.')
        elif not any(q > 0 for q in row):
            errors.append(f'End item {i} has no external demand during the horizon.')
    if isinstance(demand, dict):
        for i in range(n):
            row = demand.get(str(i))
            if i not in declared and _sequence(row) and any(_finite(q) and q > 0 for q in row):
                errors.append(f'Item {i} has external demand and is missing from end_items.')
    raw_links = data.get('component_requirements')
    if not _sequence(raw_links):
        return errors + ['The bill-of-materials rows are missing or malformed.']
    links = [[] for _ in range(n)]
    for i in range(max(n, len(raw_links))):
        if i >= len(raw_links) or not _sequence(raw_links[i]):
            errors.append(f'Bill-of-materials row {i} lacks its successor and quantity records.')
            continue
        if i >= n and not raw_links[i]:
            errors.append(f'Bill-of-materials row {i} has no corresponding item.')
        seen = set()
        for p, entry in enumerate(raw_links[i]):
            label = f'Bill-of-materials link in row {i} at position {p}'
            if not _sequence(entry) or len(entry) != 2:
                errors.append(f'{label} must specify a successor and units per successor unit.')
                continue
            j, units = entry
            if not _finite(units) or units <= 0:
                errors.append(f'{label} must specify a finite positive consumption quantity.')
            if i >= n or i in declared:
                errors.append(f'{label} must originate at a manufactured component.')
            if not _index(j, n):
                errors.append(f'{label} has an unknown successor {j!r}.')
                continue
            if j in seen:
                errors.append(f'{label} repeats immediate successor {j}.')
                continue
            seen.add(j)
            if i < n:
                links[i].append((j, units))
    if len(_successors_first(links)) != n:
        for j in {j for row in links for j, units in row}:
            reachable = _reachable(links, j)
            for i in reachable:
                if any(successor == j for successor, units in links[i]):
                    errors.append(f'Bill-of-materials link {i} to {j} lies on a directed component cycle.')
    return errors


def _bounds(data, order, ends):
    periods = data['num_periods']
    links = data['component_requirements']
    bounds = [[0.0] * periods for _ in links]
    for i in order:
        if i in ends:
            remaining = 0.0
            for t in reversed(range(periods)):
                remaining += data['demand'][str(i)][t]
                bounds[i][t] = remaining
        else:
            for t in range(periods):
                bounds[i][t] = math.fsum(units * bounds[j][t] for j, units in links[i])
    return bounds


def _read_decisions(solution, field, rows, periods, errors):
    matrix = [[None] * periods for _ in range(rows)]
    source = solution.get(field) if isinstance(solution, dict) else None
    if not _sequence(source):
        errors.append(f'{field} must be a matrix with {rows} rows and {periods} periods.')
        return matrix
    if len(source) != rows:
        errors.append(f'{field} has {len(source)} rows and requires {rows}.')
    for i in range(min(rows, len(source))):
        row = source[i]
        if not _sequence(row):
            errors.append(f'{field}[{i}] must contain one value per period.')
            continue
        if len(row) != periods:
            errors.append(f'{field}[{i}] has the wrong number of periods.')
        for t in range(min(len(row), periods)):
            value = row[t]
            if not _finite(value):
                errors.append(f'{field}[{i}][{t}] must be a finite number.')
                continue
            matrix[i][t] = float(value)
            if field == 'setup':
                nearest = int(value >= 0.5)
                if abs(value - nearest) > TOLERANCE:
                    errors.append(f'Setup for item {i} in period {t} must be binary.')
                else:
                    matrix[i][t] = nearest
            elif value < -TOLERANCE:
                errors.append(f'{field}[{i}][{t}] must be nonnegative.')
    return matrix


def _need(data, production, ends, i, t):
    if i in ends:
        return data['demand'][str(i)][t]
    links = data['component_requirements'][i]
    if any(production[j][t] is None for j, units in links):
        return None
    return math.fsum(units * production[j][t] for j, units in links)


def _machine_load(data, production, setup, k, t):
    terms = []
    for i in range(data['num_items']):
        for coefficient, value in ((data['processing_times'][i][k], production[i][t]),
                                   (data['setup_times'][i][k], setup[i][t])):
            if coefficient:
                if value is None:
                    return None
                terms.append(coefficient * value)
    return math.fsum(terms)


def check_solution(data, solution):
    errors = check_objects(data)
    if errors:
        return errors
    n = data['num_items']
    periods = data['num_periods']
    machines = data['num_machines']
    ends = set(data['end_items'])
    order = _successors_first(data['component_requirements'])
    bounds = _bounds(data, order, ends)
    production = _read_decisions(solution, 'production', n, periods, errors)
    setup = _read_decisions(solution, 'setup', n, periods, errors)
    inventory = _read_decisions(solution, 'inventory', n, periods, errors)
    overtime = _read_decisions(solution, 'overtime', machines, periods, errors)
    for i in range(n):
        for t in range(periods):
            lot = production[i][t]
            active = setup[i][t]
            if lot is not None and active is not None and lot > bounds[i][t] * active + TOLERANCE:
                errors.append(f'Production of item {i} in period {t} exceeds its setup-linked upper bound.')
            opening = inventory[i][t - 1] if t else data['initial_inventory'][i]
            closing = inventory[i][t]
            need = _need(data, production, ends, i, t)
            if None not in (opening, lot, closing, need):
                residual = math.fsum((opening, lot, -closing, -need))
                if abs(residual) > TOLERANCE:
                    reason = 'external demand' if i in ends else 'immediate successor consumption'
                    errors.append(f'Inventory balance for item {i} in period {t} misses {reason} by {residual:g} units.')
    for k in range(machines):
        for t in range(periods):
            load = _machine_load(data, production, setup, k, t)
            extra = overtime[k][t]
            if load is not None and extra is not None:
                if load > data['machine_capacities'][k] + extra + TOLERANCE:
                    errors.append(f'Machine {k} in period {t} exceeds regular capacity plus purchased overtime.')
    return errors


def solution_objective(data, solution):
    periods = range(data['num_periods'])
    items = range(data['num_items'])
    machines = range(data['num_machines'])
    setups = math.fsum(data['setup_costs'][i] * solution['setup'][i][t] for i in items for t in periods)
    holding = math.fsum(data['holding_costs'][i] * solution['inventory'][i][t] for i in items for t in periods)
    overtime = math.fsum(data['overtime_costs'][k] * solution['overtime'][k][t] for k in machines for t in periods)
    return math.fsum((setups, holding, overtime))


def _plan_key(plan):
    return tuple(tuple(row) for field in ('production', 'setup', 'inventory', 'overtime') for row in plan[field])


def random_solutions(data, seed, count):
    if count <= 0 or check_objects(data):
        return []
    rng = random.Random(seed)
    n = data['num_items']
    periods = data['num_periods']
    machines = data['num_machines']
    ends = set(data['end_items'])
    order = _successors_first(data['component_requirements'])
    plans = []
    seen = set()
    for trial in range(count):
        batch = trial > 0 or count == 1
        production = [[0.0] * periods for _ in range(n)]
        inventory = [[0.0] * periods for _ in range(n)]
        setup = [[0] * periods for _ in range(n)]
        for i in order:
            needs = [_need(data, production, ends, i, t) for t in range(periods)]
            stock = data['initial_inventory'][i]
            for t, due in enumerate(needs):
                lot = max(0.0, due - stock)
                if batch and t + 1 < periods and rng.random() < 0.45:
                    stop = rng.randrange(t + 1, periods)
                    batch_lot = max(0.0, math.fsum(needs[t:stop + 1]) - stock)
                    lot += rng.random() * max(0.0, batch_lot - lot)
                production[i][t] = lot
                setup[i][t] = int(lot > 0 or (batch and rng.random() < 0.08))
                stock = max(0.0, math.fsum((stock, lot, -due)))
                inventory[i][t] = stock
        overtime = [[max(0.0, _machine_load(data, production, setup, k, t) - data['machine_capacities'][k])
                     for t in range(periods)] for k in range(machines)]
        plan = {'production': production, 'setup': setup, 'inventory': inventory, 'overtime': overtime}
        key = _plan_key(plan)
        if key in seen and machines and periods:
            k, t = rng.randrange(machines), rng.randrange(periods)
            while key in seen:
                overtime[k][t] += rng.uniform(1.0, 2.0)
                key = _plan_key(plan)
        if key not in seen and not check_solution(data, plan):
            seen.add(key)
            plans.append(plan)
    return plans
