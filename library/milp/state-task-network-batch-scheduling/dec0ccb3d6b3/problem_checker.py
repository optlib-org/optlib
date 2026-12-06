import math
import random


OBJECTIVE_SENSE = 'maximize'
ABS_TOL = 1e-6
REL_TOL = 1e-6

# Appendix B, equations B.2 and B.3 and Table B1, keyed by entity identifiers.
INPUT_RECIPE = {
    ('T1', 'S1'): 1.0,
    ('T2', 'S2'): 0.5, ('T2', 'S3'): 0.5,
    ('T3', 'S4'): 0.4, ('T3', 'S5'): 0.6,
    ('T4', 'S3'): 0.2, ('T4', 'S6'): 0.8,
    ('T5', 'S7'): 1.0,
}
OUTPUT_RECIPE = {
    ('T1', 'S4'): 1.0, ('T2', 'S5'): 1.0,
    ('T3', 'S6'): 0.6, ('T3', 'S8'): 0.4,
    ('T4', 'S7'): 1.0,
    ('T5', 'S6'): 0.1, ('T5', 'S9'): 0.9,
}


def _finite(value):
    if not isinstance(value, (int, float)):
        return False
    try:
        return math.isfinite(value)
    except OverflowError:
        return False


def _near(a, b):
    return (math.isfinite(a) and math.isfinite(b)
            and abs(a - b) <= ABS_TOL + REL_TOL * max(abs(a), abs(b)))


def _le(a, b):
    return a <= b or _near(a, b)


def _sequence(value):
    return isinstance(value, (list, tuple))


def _entity(data, field, index):
    names = data.get(field)
    if (not _sequence(names) or type(index) is not int
            or not 0 <= index < len(names)):
        return None
    name = names[index]
    return name if isinstance(name, str) and name else None


def _capable(task, unit):
    if task == 'T1':
        return unit == 'U1'
    if task == 'T5':
        return unit == 'U4'
    if task in ('T2', 'T3', 'T4'):
        if unit in ('U2', 'U3'):
            return True
        # The supplied generator names additional synthetic reactors U5, U6, ... .
        suffix = unit[1:]
        return (unit.startswith('U') and suffix.isascii() and suffix.isdigit()
                and not suffix.startswith('0') and (len(suffix) > 1 or suffix >= '5'))
    return False


def check_objects(data):
    errors = []
    for field, other_field, recipe in (
        ('eligible_task_units', 'units', None),
        ('input_fractions', 'states', INPUT_RECIPE),
        ('output_fractions', 'states', OUTPUT_RECIPE),
    ):
        rows = data.get(field)
        if not _sequence(rows):
            errors.append(f'{field} is missing or is not a sequence of objects.')
            continue
        seen = set()
        for position, row in enumerate(rows):
            label = f'{field}[{position}] {row!r}'
            if not _sequence(row) or len(row) < 2:
                errors.append(f'{label} lacks its two endpoint indices.')
                continue
            task = _entity(data, 'tasks', row[0])
            other = _entity(data, other_field, row[1])
            if task is None or other is None:
                errors.append(f'{label} cannot resolve its task and {other_field} reference to named entities.')
                continue
            key = (task, other)
            if key in seen:
                errors.append(f'{label} duplicates the object {key}.')
            seen.add(key)
            if recipe is None:
                if len(row) != 2:
                    errors.append(f'{label} must contain exactly two endpoint indices.')
                if not _capable(task, other):
                    errors.append(f'{label} assigns {task} to incapable unit {other}.')
            else:
                if key not in recipe:
                    errors.append(f'{label} is not a {field} arc for {task} and {other}.')
                if len(row) != 3 or not _finite(row[2]):
                    errors.append(f'{label} must supply one finite material fraction.')
                elif key in recipe and not _near(row[2], recipe[key]):
                    errors.append(f'{label} has fraction {row[2]} for {key}, expected {recipe[key]}.')
        tasks = data.get('tasks')
        others = data.get(other_field)
        if _sequence(tasks) and _sequence(others):
            for task in tasks:
                for other in others:
                    if not isinstance(task, str) or not isinstance(other, str):
                        continue
                    key = (task, other)
                    required = _capable(task, other) if recipe is None else key in recipe
                    if required and key not in seen:
                        errors.append(f'{field} is missing the required object {key}.')
    return errors


def _matrix_errors(solution, field, height, width):
    matrix = solution.get(field)
    if not _sequence(matrix) or len(matrix) != height:
        return [f'{field} must have {height} rows.']
    errors = []
    for r, row in enumerate(matrix):
        if not _sequence(row) or len(row) != width:
            errors.append(f'{field}[{r}] must cover all {width} grid points.')
            continue
        for t, value in enumerate(row):
            if not _finite(value):
                errors.append(f'{field}[{r}][{t}] must be a finite number.')
    return errors


def _by_task(data, field):
    arcs = [[] for _ in data['tasks']]
    for task, state, fraction in data[field]:
        arcs[task].append((state, fraction))
    return arcs


def check_solution(data, solution):
    if not isinstance(solution, dict):
        return ['The solution must provide task_starts, batch_sizes and stocks.']
    pairs = data['eligible_task_units']
    n = data['num_time_points']
    states = data['states']
    errors = []
    for field, height in (('task_starts', len(pairs)), ('batch_sizes', len(pairs)),
                          ('stocks', len(states))):
        errors.extend(_matrix_errors(solution, field, height, n))
    if errors:
        return errors

    starts = solution['task_starts']
    batches = solution['batch_sizes']
    stocks = solution['stocks']
    inputs = _by_task(data, 'input_fractions')
    outputs = _by_task(data, 'output_fractions')
    stock_change = [[0.0] * n for _ in states]
    occupancy_change = [[0.0] * (n + 1) for _ in data['units']]

    for e, (i, j) in enumerate(pairs):
        duration = data['processing_times'][e]
        minimum = data['min_batch_sizes'][e]
        maximum = data['max_batch_sizes'][e]
        for t, (start, batch) in enumerate(zip(starts[e], batches[e])):
            end = t + duration
            if not (_near(start, 0.0) or _near(start, 1.0)):
                errors.append(f'task_starts[{e}][{t}] must be binary.')
            if end >= n and not _near(start, 0.0):
                errors.append(f'Start at pair {e}, time {t} would finish at {end}, beyond {n - 1}.')
            if not _le(0.0, batch):
                errors.append(f'batch_sizes[{e}][{t}] must be nonnegative.')
            if not (_le(minimum * start, batch) and _le(batch, maximum * start)):
                errors.append(f'batch_sizes[{e}][{t}] violates the capacity bounds linked to its start.')
            occupancy_change[j][t] += start
            occupancy_change[j][min(n, end)] -= start
            for k, fraction in inputs[i]:
                stock_change[k][t] -= fraction * batch
            if end < n:
                for k, fraction in outputs[i]:
                    stock_change[k][end] += fraction * batch

    for j, changes in enumerate(occupancy_change):
        running = 0.0
        for t in range(n):
            running += changes[t]
            if not _le(running, 1.0):
                errors.append(f'Unit {data["units"][j]} exceeds one running batch at time {t}.')
    for k, state in enumerate(states):
        previous = data['initial_stocks'][k]
        for t, actual in enumerate(stocks[k]):
            expected = previous + stock_change[k][t]
            if not _near(actual, expected):
                errors.append(f'{state} at time {t} violates material balance: stock {actual}, expected {expected}.')
            if not (_le(data['min_stocks'][k], actual) and _le(actual, data['max_stocks'][k])):
                errors.append(f'{state} at time {t} violates its storage bounds.')
            previous = actual
    return errors


def solution_objective(data, solution):
    final = data['num_time_points'] - 1
    revenue = math.fsum(value * solution['stocks'][k][final]
                        for k, value in enumerate(data['product_values']))
    cost = math.fsum(charge * math.fsum(solution['task_starts'][e])
                     for e, charge in enumerate(data['execution_costs']))
    return revenue - cost


def _construct(data, rng, inputs, outputs, probability):
    pairs = data['eligible_task_units']
    n = data['num_time_points']
    lower = data['min_stocks']
    upper = data['max_stocks']
    inventory = list(data['initial_stocks'])
    starts = [[0] * n for _ in pairs]
    batches = [[0.0] * n for _ in pairs]
    stocks = [[0.0] * n for _ in inventory]
    releases = [[0.0] * len(inventory) for _ in range(n)]
    pending = [0.0] * len(inventory)
    available_at = [0] * len(data['units'])
    order = list(range(len(pairs)))
    for t in range(n):
        for k, delivered in enumerate(releases[t]):
            inventory[k] += delivered
            pending[k] -= delivered
        rng.shuffle(order)
        for e in order:
            i, j = pairs[e]
            end = t + data['processing_times'][e]
            if end >= n or t < available_at[j] or rng.random() >= probability:
                continue
            lo = max(0.0, data['min_batch_sizes'][e])
            hi = data['max_batch_sizes'][e]
            for k, fraction in inputs[i]:
                if fraction > 0:
                    hi = min(hi, (inventory[k] - lower[k]) / fraction)
            # Reserve room for every outstanding delivery, even if no later task consumes it.
            for k, fraction in outputs[i]:
                if fraction > 0:
                    hi = min(hi, (upper[k] - inventory[k] - pending[k]) / fraction)
            if hi < lo:
                continue
            batch = rng.uniform(lo, hi)
            starts[e][t] = 1
            batches[e][t] = batch
            available_at[j] = end
            for k, fraction in inputs[i]:
                inventory[k] -= fraction * batch
            for k, fraction in outputs[i]:
                quantity = fraction * batch
                pending[k] += quantity
                releases[end][k] += quantity
        for k, quantity in enumerate(inventory):
            stocks[k][t] = quantity
    return {'task_starts': starts, 'batch_sizes': batches, 'stocks': stocks}


def random_solutions(data, seed, count):
    if count <= 0:
        return []
    rng = random.Random(seed)
    inputs = _by_task(data, 'input_fractions')
    outputs = _by_task(data, 'output_fractions')
    results = []
    seen = set()
    for attempt in range(8 + 4 * count):
        if attempt == 0:
            probability = 1.0
        elif attempt == 1:
            probability = 0.0
        else:
            probability = rng.uniform(0.05, 1.0)
        candidate = _construct(data, rng, inputs, outputs, probability)
        signature = tuple((e, t, candidate['batch_sizes'][e][t])
                          for e, row in enumerate(candidate['task_starts'])
                          for t, start in enumerate(row) if start)
        if signature in seen:
            continue
        seen.add(signature)
        if not check_solution(data, candidate):
            results.append(candidate)
            if len(results) == count:
                break
    return results
