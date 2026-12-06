import math
import random

OBJECTIVE_SENSE = 'minimize'


def _close(a, b):
    return math.isfinite(a) and math.isfinite(b) and abs(a - b) <= 1e-6 + 1e-6 * max(abs(a), abs(b))


def _fits(load, capacity):
    return load <= capacity or _close(load, capacity)


def _sequence(value):
    return isinstance(value, (list, tuple))


def _finite_number(value):
    try:
        return isinstance(value, (int, float)) and math.isfinite(value)
    except OverflowError:
        return False


def _check_side(matrix, entities, doors, volumes, capacities, entity_name, door_name):
    errors = []
    if not _sequence(matrix):
        return [f'The {entity_name} assignment matrix is missing or malformed.']
    if len(matrix) != entities:
        errors.append(f'The {entity_name} assignment matrix has {len(matrix)} rows and requires {entities}.')
    loads = [0.0] * doors
    complete = [True] * doors
    for entity in range(entities):
        row = matrix[entity] if entity < len(matrix) else None
        if not _sequence(row):
            errors.append(f'{entity_name.capitalize()} {entity} is missing its assignment row.')
            complete = [False] * doors
            continue
        if len(row) != doors:
            errors.append(f'{entity_name.capitalize()} {entity} has {len(row)} assignment entries and requires {doors}.')
        row_total = 0.0
        row_complete = len(row) >= doors
        for door in range(doors):
            if door >= len(row):
                complete[door] = False
                continue
            value = row[door]
            if not _finite_number(value):
                errors.append(f'The assignment of {entity_name} {entity} to {door_name} door {door} must be a finite binary value.')
                complete[door] = False
                row_complete = False
                continue
            if not (_close(value, 0.0) or _close(value, 1.0)):
                errors.append(f'The assignment of {entity_name} {entity} to {door_name} door {door} violates binarity.')
            row_total += value
            loads[door] += volumes[entity] * value
        if row_complete and not _close(row_total, 1.0):
            errors.append(f'{entity_name.capitalize()} {entity} must use exactly one {door_name} door. Its assignment sum is {row_total}.')
    for door in range(doors):
        if complete[door] and not _fits(loads[door], capacities[door]):
            errors.append(f'{door_name.capitalize()} door {door} has load {loads[door]} above its capacity {capacities[door]}.')
    return errors


def check_solution(data, solution):
    if not isinstance(solution, dict):
        solution = {}
    inbound = _check_side(solution.get('origin_strip_assignment'), data['num_origins'], data['num_strip_doors'], data['origin_volumes'], data['strip_capacities'], 'origin', 'strip')
    outbound = _check_side(solution.get('destination_stack_assignment'), data['num_destinations'], data['num_stack_doors'], data['destination_demands'], data['stack_capacities'], 'destination', 'stack')
    return inbound + outbound


def solution_objective(data, solution):
    x = solution['origin_strip_assignment']
    y = solution['destination_stack_assignment']
    distances = data['door_distances']
    trips = data['trip_counts']
    origins = range(data['num_origins'])
    destinations = range(data['num_destinations'])
    strips = range(data['num_strip_doors'])
    stacks = range(data['num_stack_doors'])
    distance_to_destination = [[math.fsum(distances[i][j] * y[n][j] for j in stacks) for n in destinations] for i in strips]
    return math.fsum(x[m][i] * trips[m][n] * distance_to_destination[i][n] for m in origins for i in strips if x[m][i] != 0 for n in destinations if trips[m][n] != 0)


def check_objects(data):
    volumes = data.get('origin_volumes', [])
    demands = data.get('destination_demands', [])
    origins = data.get('num_origins', len(volumes) if _sequence(volumes) else 0)
    destinations = data.get('num_destinations', len(demands) if _sequence(demands) else 0)
    trips = data.get('trip_counts')
    sends = [False] * origins
    receives = [False] * destinations
    if _sequence(trips):
        for m, row in enumerate(trips[:origins]):
            if _sequence(row):
                for n, value in enumerate(row[:destinations]):
                    if _finite_number(value) and value > 0:
                        sends[m] = True
                        receives[n] = True
    errors = [f'Origin {m} lacks a recorded positive trip count to any destination.' for m in range(origins) if not sends[m]]
    errors.extend(f'Destination {n} lacks a recorded positive trip count from any origin.' for n in range(destinations) if not receives[n])
    return errors


def _packing_pool(volumes, capacities, rng, count):
    size = len(volumes)
    if size == 0:
        return [()]
    if not capacities or not _fits(max(volumes), max(capacities)):
        return []
    order = list(range(size))
    rng.shuffle(order)
    order.sort(key=lambda entity: -volumes[entity])
    doors = range(len(capacities))
    loads = [0] * len(capacities)
    assignment = [-1] * size
    groups = {}
    for door in doors:
        groups.setdefault(capacities[door], []).append(door)
    pool = []
    seen = set()
    dead = set()
    frames = []
    completions = 0

    def enter(depth):
        # Equal-capacity doors with equal loads have identical future feasibility.
        state = (depth, tuple(tuple(sorted(loads[d] for d in group)) for group in groups.values()))
        if state in dead:
            return False
        weight = volumes[order[depth]]
        choices = [d for d in doors if _fits(loads[d] + weight, capacities[d])]
        rng.shuffle(choices)
        choices.sort(key=lambda d: capacities[d] - loads[d], reverse=True)
        frames.append((iter(choices), state, completions))
        return True

    def record(candidate):
        if candidate not in seen and len(pool) < count:
            seen.add(candidate)
            pool.append(candidate)

    enter(0)
    steps = 0
    budget = max(50000, 32 * size, 64 * count)
    while frames and steps < budget and len(pool) < count:
        steps += 1
        depth = len(frames) - 1
        entity = order[depth]
        choices, state, previous_completions = frames[-1]
        previous_door = assignment[entity]
        if previous_door >= 0:
            loads[previous_door] -= volumes[entity]
            assignment[entity] = -1
        door = next(choices, None)
        if door is None:
            if completions == previous_completions:
                dead.add(state)
            frames.pop()
            continue
        loads[door] += volumes[entity]
        assignment[entity] = door
        if depth + 1 < size:
            enter(depth + 1)
            continue
        completions += 1
        permutation = list(doors)
        for group in groups.values():
            labels = group.copy()
            rng.shuffle(labels)
            for old, new in zip(group, labels):
                permutation[old] = new
        record(tuple(permutation[d] for d in assignment))
        record(tuple(assignment))
    return pool


def _matrix(assignment, doors):
    return [[int(chosen == door) for door in range(doors)] for chosen in assignment]


def random_solutions(data, seed, count):
    if count <= 0:
        return []
    rng = random.Random(seed)
    strips = data['num_strip_doors']
    stacks = data['num_stack_doors']
    inbound = _packing_pool(data['origin_volumes'][:data['num_origins']], data['strip_capacities'][:strips], rng, count)
    if not inbound:
        return []
    outbound = _packing_pool(data['destination_demands'][:data['num_destinations']], data['stack_capacities'][:stacks], rng, count)
    pairs = len(inbound) * len(outbound)
    results = []
    for index in rng.sample(range(pairs), min(count, pairs)):
        left, right = divmod(index, len(outbound))
        candidate = {'origin_strip_assignment': _matrix(inbound[left], strips), 'destination_stack_assignment': _matrix(outbound[right], stacks)}
        if not check_solution(data, candidate):
            results.append(candidate)
    return results
