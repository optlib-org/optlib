import math
import random
import numpy as np


OBJECTIVE_SENSE = 'minimize'


def _sequence(value):
    if isinstance(value, (list, tuple)):
        return value
    if isinstance(value, np.ndarray) and value.ndim > 0:
        return value.tolist()
    return None


def _integer(value):
    return isinstance(value, (int, np.integer)) and not isinstance(value, (bool, np.bool_))


def _number(value):
    return _integer(value) or (isinstance(value, (float, np.floating)) and math.isfinite(value))


def _binary(value):
    return (isinstance(value, (bool, np.bool_)) or _number(value)) and value in (0, 1)


def _instance(data):
    errors = []
    n = data.get('num_customers')
    if not _integer(n) or n < 0:
        errors.append('num_customers must specify the number of customers.')
        n = None
    else:
        n = int(n)
    nodes = _sequence(data.get('nodes'))
    demands = _sequence(data.get('node_demands'))
    positions = {}
    loads = {}
    if nodes is None:
        errors.append('The routing node list is missing or unreadable.')
        nodes = []
    for position, node in enumerate(nodes):
        if not _integer(node) or node < 0 or (n is not None and node > n):
            errors.append(f'Routing node at position {position} has an invalid identifier {node!r}.')
            continue
        node = int(node)
        if node in positions:
            errors.append(f'Routing node {node} has multiple entries in matrix order.')
        positions[node] = position
        demand = demands[position] if demands is not None and position < len(demands) else None
        if not _number(demand):
            errors.append(f'Routing node {node} lacks a finite numeric demand for its demand condition.')
            loads[node] = None
        else:
            loads[node] = int(demand) if _integer(demand) else float(demand)
            if node == 0 and demand != 0:
                errors.append(f'Depot 0 must have zero demand, found {demand}.')
            if node != 0 and demand <= 0:
                errors.append(f'Customer {node} must have positive demand, found {demand}.')
    if n is not None:
        for node in range(n + 1):
            if node not in positions:
                errors.append(f'Routing node {node} is missing, so its demand condition cannot be checked.')
    routes = _sequence(data.get('candidate_routes'))
    if routes is None:
        errors.append('The candidate route pool is missing or unreadable.')
        routes = []
    declared = data.get('num_routes')
    if not _integer(declared) or declared != len(routes):
        errors.append(f'num_routes must equal the actual pool size {len(routes)}.')
    return n, positions, loads, routes, errors


def _inspect_route(index, raw, positions, loads, capacity):
    label = f'Candidate route {index}'
    route = _sequence(raw)
    if route is None:
        return [], [f'{label} lacks an ordered sequence for checking depot endpoints.', f'{label} lacks visits for checking customer uniqueness and departure.', f'{label} lacks visits for checking vehicle capacity.']
    errors = []
    known = [_integer(node) and node in positions for node in route]
    if len(route) < 2 or not known[0] or not known[-1] or route[0] != 0 or route[-1] != 0:
        errors.append(f'{label} must start and finish at depot 0.')
    if any(valid and node == 0 for node, valid in zip(route[1:-1], known[1:-1])):
        errors.append(f'{label} returns to the depot before the end of the route.')
    if not all(known):
        bad = [i for i, valid in enumerate(known) if not valid]
        errors.append(f'{label} has unknown routing nodes at positions {bad}, so its customer visits cannot be verified.')
    stops = [int(node) for node, valid in zip(route, known) if valid and node != 0]
    seen = set()
    repeated = set()
    for node in stops:
        if node in seen:
            repeated.add(node)
        seen.add(node)
    if repeated:
        errors.append(f'{label} visits customers {sorted(repeated)} more than once.')
    if len(route) >= 2 and known[-1] and route[-1] != 0:
        errors.append(f'{label} arrives at customer {route[-1]} without a subsequent departure.')
    if not _number(capacity) or not all(known) or any(loads[node] is None for node in stops):
        errors.append(f'{label} lacks a capacity, a known stop, or a customer demand needed to verify its load.')
    else:
        weights = [loads[node] for node in stops]
        load = sum(weights) if all(isinstance(w, int) for w in weights) else math.fsum(weights)
        if load > capacity:
            errors.append(f'{label} carries {load} load units, exceeding vehicle capacity {capacity}.')
    return stops, errors


def check_objects(data):
    _, positions, loads, routes, errors = _instance(data)
    for r, route in enumerate(routes):
        _, violations = _inspect_route(r, route, positions, loads, data.get('vehicle_capacity'))
        errors.extend(violations)
    return errors


def _selection(solution, size):
    raw = solution.get('route_selected') if isinstance(solution, dict) else None
    flags = _sequence(raw)
    if flags is None:
        return None, ['route_selected must be a sequence of binary route decisions.']
    errors = []
    if len(flags) != size:
        errors.append(f'route_selected has {len(flags)} entries for {size} candidate routes.')
    for r, flag in enumerate(flags):
        if not _binary(flag):
            errors.append(f'route_selected[{r}] must be binary, found {flag!r}.')
    return flags, errors


def check_solution(data, solution):
    n, positions, loads, routes, errors = _instance(data)
    flags, invalid = _selection(solution, len(routes))
    errors.extend(invalid)
    if invalid or n is None:
        return errors
    visits = [0] * (n + 1)
    for r, flag in enumerate(flags):
        if flag == 1:
            stops, violations = _inspect_route(r, routes[r], positions, loads, data.get('vehicle_capacity'))
            errors.extend(violations)
            for customer in set(stops):
                visits[customer] += 1
    for customer in range(1, n + 1):
        if visits[customer] != 1:
            errors.append(f'Customer {customer} occurs in {visits[customer]} selected routes and requires exactly one.')
    return errors


def solution_objective(data, solution):
    _, positions, _, routes, errors = _instance(data)
    flags, invalid = _selection(solution, len(routes))
    if errors or invalid:
        raise ValueError(' '.join(errors + invalid))
    arcs = data['arc_costs']
    def selected_arc_costs():
        for r, flag in enumerate(flags):
            if flag == 1:
                route = routes[r]
                for origin, destination in zip(route, route[1:]):
                    yield arcs[positions[origin]][positions[destination]]
    return math.fsum(selected_arc_costs())


def _covers(n, masks, by_customer, rng):
    if n == 0:
        yield []
        return
    customer_order = list(range(n))
    rng.shuffle(customer_order)

    def branches(remaining):
        best = None
        for customer in customer_order:
            if remaining & (1 << customer):
                choices = [r for r in by_customer[customer] if masks[r] & remaining == masks[r]]
                if not choices:
                    return iter(())
                if best is None or len(choices) < len(best):
                    best = choices
        rng.shuffle(best)
        return iter(best)

    full = (1 << n) - 1
    stack = [(full, branches(full))]
    path = []
    while stack:
        remaining, choices = stack[-1]
        r = next(choices, None)
        if r is None:
            stack.pop()
            if path:
                path.pop()
            continue
        uncovered = remaining ^ masks[r]
        if uncovered == 0:
            yield path + [r]
        else:
            path.append(r)
            stack.append((uncovered, branches(uncovered)))


def random_solutions(data, seed, count):
    if count <= 0:
        return []
    n, positions, loads, routes, errors = _instance(data)
    if errors:
        return []
    rng = random.Random(seed)
    masks = [0] * len(routes)
    by_customer = [[] for _ in range(n)]
    optional = []
    for r, route in enumerate(routes):
        stops, violations = _inspect_route(r, route, positions, loads, data.get('vehicle_capacity'))
        if violations:
            continue
        if not stops:
            optional.append(r)
        for customer in stops:
            masks[r] |= 1 << (customer - 1)
            by_customer[customer - 1].append(r)
    if any(not choices for choices in by_customer):
        return []
    results = []
    seen = set()

    def record(cover, extra_bits):
        chosen = set(cover)
        chosen.update(r for i, r in enumerate(optional) if extra_bits & (1 << i))
        key = frozenset(chosen)
        if key not in seen:
            seen.add(key)
            flags = [0] * len(routes)
            for r in chosen:
                flags[r] = 1
            results.append({'route_selected': flags})

    # Independent first covers vary the early route choices across samples.
    for _ in range(min(count, 8)):
        first = next(_covers(n, masks, by_customer, rng), None)
        if first is None:
            return results
        record(first, rng.getrandbits(len(optional)))
        if len(results) == count:
            return results
    # Enumerate further distinct covers when randomized samples coincide.
    for cover in _covers(n, masks, by_customer, rng):
        offset = rng.getrandbits(len(optional))
        for bits in range(1 << len(optional)):
            record(cover, bits ^ offset)
            if len(results) == count:
                return results
    return results
