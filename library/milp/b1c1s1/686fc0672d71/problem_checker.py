"""Solution checker for the multi-level lot-sizing problem of b1c1s1.

A solution gives the units of each item completed in each period and the tool setups of each period. Inventory
carries over between periods and never goes negative (row groups R2, R4, R7): through each period, an item's
cumulative production covers its cumulative use, which is the external demand of a finished item and the
production of its parent for a component (each parent unit consumes one unit of each child). An item that needs
tools is produced in a period only when all its tools are set up then, and at most lot_limit units (R1, R3).
Each workstation's processing time plus the assembly time of the tools set up on it stays within its capacity in
every period (R5, R6). The objective is the setup cost plus the holding cost of the end-of-period inventories.
"""
import math
import random


OBJECTIVE_SENSE = 'minimize'
TOLERANCE = 1e-6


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


def _matrix(solution, field, rows, columns, issues):
    table = solution.get(field) if isinstance(solution, dict) else None
    if not isinstance(table, (list, tuple)) or len(table) != rows or any(
            not isinstance(row, (list, tuple)) or len(row) != columns for row in table):
        issues.append(f'{field} must be a list of {rows} rows with {columns} periods each.')
        return None
    return [[_real(value) for value in row] for row in table]


def _uses(data, production):
    """use[i][k]: units of item i consumed in period k (its demand, or its parent's production)."""
    uses = []
    for item in data['items']:
        parent = item['parent']
        if parent is None:
            uses.append([float(d) for d in data['demand'][item['product']]])
        else:
            uses.append(production[parent])
    return uses


def _loads(data, production, setups, k):
    load = [0.0] * len(data['resources'])
    for i, item in enumerate(data['items']):
        load[item['resource']] += item['a'] * production[i][k]
    for g, tool in enumerate(data['tools']):
        load[tool['resource']] += tool['b'] * setups[g][k]
    return load


def check_solution(data, solution):
    items = data['items']
    tools = data['tools']
    periods = int(data['periods'])
    issues = []
    production = _matrix(solution, 'production', len(items), periods, issues)
    setups = _matrix(solution, 'setups', len(tools), periods, issues)
    if production is None or setups is None:
        return issues
    for i, row in enumerate(production):
        for k, value in enumerate(row):
            if value is None:
                issues.append(f'production[{i}][{k}] must be a finite number.')
            elif value < -TOLERANCE:
                issues.append(f'production[{i}][{k}] = {value:g} is negative.')
    for g, row in enumerate(setups):
        for k, value in enumerate(row):
            if value is None or min(abs(value), abs(value - 1)) > TOLERANCE:
                issues.append(f'setups[{g}][{k}] must be 0 or 1; got {solution["setups"][g][k]!r}.')
    if issues:
        return issues
    setups = [[round(value) for value in row] for row in setups]
    uses = _uses(data, production)
    for i, item in enumerate(items):
        made = used = 0.0
        for k in range(periods):
            made += production[i][k]
            used += uses[i][k]
            if not _leq(used, made):
                what = 'demand' if item['parent'] is None else f'use by parent item {item["parent"]}'
                issues.append(f'Item {i}: cumulative production {made:g} through period {k + 1} falls short of its '
                              f'cumulative {what} {used:g}; inventory cannot be negative.')
        for k in range(periods):
            if not item['tools']:
                continue
            ready = min(setups[g][k] for g in item['tools'])
            if not _leq(production[i][k], data['lot_limit'] * ready):
                if ready:
                    issues.append(f'Item {i} makes {production[i][k]:g} units in period {k + 1}, above the lot '
                                  f'limit {data["lot_limit"]:g}.')
                else:
                    missing = [g for g in item['tools'] if not setups[g][k]]
                    issues.append(f'Item {i} is produced in period {k + 1} without its tools {missing} set up.')
    for k in range(periods):
        for r, load in enumerate(_loads(data, production, setups, k)):
            if not _leq(load, data['resources'][r]['C']):
                issues.append(f'Workstation {r} needs {load:g} time units in period {k + 1}, above its capacity '
                              f'{data["resources"][r]["C"]:g}.')
    return issues


def solution_objective(data, solution):
    production = [[float(value) for value in row] for row in solution['production']]
    uses = _uses(data, production)
    total = []
    for g, row in enumerate(solution['setups']):
        total.extend(data['tools'][g]['f'] * round(float(value)) for value in row)
    for i, item in enumerate(data['items']):
        stock = 0.0
        for made, used in zip(production[i], uses[i]):
            stock += made - used
            total.append(item['h'] * stock)
    return float(math.fsum(total))


def _descendants(items):
    children = [[] for _ in items]
    for i, item in enumerate(items):
        if item['parent'] is not None:
            children[item['parent']].append(i)
    family = []
    for i in range(len(items)):
        group = [i]
        for j in group:
            group.extend(children[j])
        family.append(group)
    return family


def _column_setups(data, users, production, setups, k):
    for g, needing in enumerate(users):
        setups[g][k] = int(any(production[i][k] > 0 for i in needing))


def _fits(data, production, setups, k):
    capacity = [station['C'] for station in data['resources']]
    if any(load > limit for load, limit in zip(_loads(data, production, setups, k), capacity)):
        return False
    return all(production[i][k] <= data['lot_limit'] for i, item in enumerate(data['items']) if item['tools'])


def _plan(rng, data):
    """Lot-for-lot production with only the setups it needs, then random moves of an item's lot, together with the
    lots of the components it consumes, to an earlier period with room for it."""
    items = data['items']
    periods = int(data['periods'])
    production = [None] * len(items)

    def lot_for_lot(i):
        if production[i] is None:
            parent = items[i]['parent']
            source = data['demand'][items[i]['product']] if parent is None else lot_for_lot(parent)
            production[i] = [float(units) for units in source]
        return production[i]

    for i in range(len(items)):
        lot_for_lot(i)
    users = [[] for _ in data['tools']]
    for i, item in enumerate(items):
        for g in item['tools']:
            users[g].append(i)
    setups = [[0] * periods for _ in data['tools']]
    for k in range(periods):
        _column_setups(data, users, production, setups, k)
        if not _fits(data, production, setups, k):
            return None
    family = _descendants(items)
    for _ in range(rng.randint(0, min(400, 4 * len(items))) if periods > 1 else 0):
        i = rng.randrange(len(items))
        k = rng.randrange(1, periods)
        quantity = production[i][k]
        if quantity <= 0 or any(production[j][k] < quantity for j in family[i]):
            continue
        earlier = rng.randrange(max(0, k - 4), k)
        for j in family[i]:
            production[j][k] -= quantity
            production[j][earlier] += quantity
        for column in (k, earlier):
            _column_setups(data, users, production, setups, column)
        if not _fits(data, production, setups, earlier):
            for j in family[i]:
                production[j][k] += quantity
                production[j][earlier] -= quantity
            for column in (k, earlier):
                _column_setups(data, users, production, setups, column)
    for _ in range(rng.randint(0, 3)):
        g = rng.randrange(len(data['tools']))
        k = rng.randrange(periods)
        if not setups[g][k]:
            setups[g][k] = 1
            if not _fits(data, production, setups, k):
                setups[g][k] = 0
    return {'production': production, 'setups': setups}


def random_solutions(data, seed, count):
    if count <= 0:
        return []
    rng = random.Random(seed)
    solutions = []
    seen = set()
    for _ in range(10 * count):
        if len(solutions) >= count:
            break
        candidate = _plan(rng, data)
        if candidate is None:
            break
        key = repr(candidate)
        if key in seen or check_solution(data, candidate):
            continue
        seen.add(key)
        solutions.append(candidate)
    return solutions
