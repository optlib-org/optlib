import bisect
import math
import random

OBJECTIVE_SENSE = 'minimize'


def _sequence(value):
    return isinstance(value, (list, tuple))


def _customer_id(value, n):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    if not 0 < value < n + 1:
        return None
    customer = round(value)
    tolerance = 1e-6 + 1e-6 * max(abs(value), abs(customer))
    if 1 <= customer <= n and abs(value - customer) <= tolerance:
        return customer
    return None


def _within_capacity(load, capacity):
    return load <= capacity or load - capacity <= 1e-6 + 1e-6 * max(abs(load), abs(capacity))


def _placements(rooms, demand):
    # Equal residual capacities give equivalent packing decisions.
    previous = None
    for i in range(bisect.bisect_left(rooms, demand), len(rooms)):
        room = rooms[i]
        if room == previous:
            continue
        previous = room
        next_rooms = rooms.copy()
        del next_rooms[i]
        bisect.insort(next_rooms, room - demand)
        yield next_rooms
        if room == demand:
            # An exact fit can exchange its contents with this item in any packing.
            return


def _can_pack(demands, capacity, bins):
    if not demands:
        return True
    weights = sorted(demands, reverse=True)
    if weights[0] > capacity or sum(weights) > bins * capacity:
        return False
    if sum(2 * weight > capacity for weight in weights) > bins:
        return False
    rooms = []
    for weight in weights:
        i = bisect.bisect_left(rooms, weight)
        room = rooms.pop(i) if i < len(rooms) else capacity
        bisect.insort(rooms, room - weight)
    if len(rooms) <= bins:
        return True

    # A failed greedy packing is inconclusive. Search the remaining possibilities.
    stack = [_placements([capacity] * bins, weights[0])]
    while stack:
        next_rooms = next(stack[-1], None)
        if next_rooms is None:
            stack.pop()
        elif len(stack) == len(weights):
            return True
        else:
            stack.append(_placements(next_rooms, weights[len(stack)]))
    return False


def check_solution(data, solution):
    n = data['num_customers']
    demands = data['demands']
    capacity = data['vehicle_capacity']
    if not isinstance(solution, dict) or not _sequence(solution.get('routes')):
        return ['The solution must supply a list of routes.']
    errors = []
    visits = [0] * (n + 1)
    route_count = 0
    loads_fit_exactly = True
    for number, route in enumerate(solution['routes'], 1):
        if not _sequence(route) or not route:
            errors.append(f'Route {number} must be a nonempty sequence of customers.')
            continue
        route_count += 1
        load = 0
        for position, raw in enumerate(route, 1):
            customer = _customer_id(raw, n)
            if customer is None:
                errors.append(f'Route {number}, stop {position} must identify a customer from 1 through {n}. Depot endpoints are implicit.')
                continue
            visits[customer] += 1
            load += demands[customer - 1]
        if load > capacity:
            loads_fit_exactly = False
        if not _within_capacity(load, capacity):
            errors.append(f'Route {number} carries {load} units, exceeding capacity {capacity}.')
    for customer in range(1, n + 1):
        if visits[customer] != 1:
            errors.append(f'Customer {customer} has {visits[customer]} visits and requires exactly one.')

    # Covered customers in capacity-feasible routes already certify the bin bound.
    packing_certified = loads_fit_exactly and all(visits[1:])
    if not packing_certified and not _can_pack(demands, capacity, route_count):
        errors.append(f'The demands cannot be packed into {route_count} routes of capacity {capacity}.')
    return errors


def solution_objective(data, solution):
    coordinates = data['coordinates']
    n = data['num_customers']
    total = 0
    for route in solution['routes']:
        previous = 0
        for raw in route:
            customer = _customer_id(raw, n)
            if customer is None:
                raise ValueError('A travel leg refers to an invalid customer identifier.')
            total += _leg_cost(coordinates, previous, customer)
            previous = customer
        total += _leg_cost(coordinates, previous, 0)
    return float(total)


def _leg_cost(coordinates, origin, destination):
    x, y = coordinates[origin]
    a, b = coordinates[destination]
    return math.floor(math.hypot(x - a, y - b) + 0.5)


def random_solutions(data, seed, count):
    if count <= 0:
        return []
    rng = random.Random(seed)
    customers = list(range(1, data['num_customers'] + 1))
    demands = data['demands']
    capacity = data['vehicle_capacity']
    if any(weight > capacity for weight in demands):
        return []
    smallest = sorted(customers, key=lambda customer: demands[customer - 1])[:2]
    if len(smallest) < 2 or not _within_capacity(sum(demands[i - 1] for i in smallest), capacity):
        return [{'routes': [[i] for i in customers]}]

    samples = []
    seen = set()
    for attempt in range(max(32, 12 * count)):
        order = customers.copy()
        rng.shuffle(order)
        if attempt == 1:
            routes = [[i] for i in order]
        else:
            split_probability = rng.random() ** 2
            if attempt == 2:
                # Expose a feasible merge even when almost all pairs are too heavy.
                order = smallest + [i for i in order if i not in smallest]
                split_probability = 0.0
            routes = []
            load = 0
            for customer in order:
                weight = demands[customer - 1]
                if not routes or load + weight > capacity or rng.random() < split_probability:
                    routes.append([])
                    load = 0
                routes[-1].append(customer)
                load += weight
        key = tuple(sorted(tuple(route) for route in routes))
        if key not in seen:
            seen.add(key)
            samples.append({'routes': routes})
            if len(samples) == count:
                break
    return samples


def check_objects(data):
    coordinates = data.get('coordinates')
    if not _sequence(coordinates):
        coordinates = []
    expected = data['num_customers'] + 1
    errors = []
    occupants = {}
    for node in range(max(expected, len(coordinates))):
        name = 'Depot 0' if node == 0 else f'Customer {node}'
        if node >= expected:
            name = f'Location {node}'
            errors.append(f'{name} has no corresponding depot or declared customer.')
        point = coordinates[node] if node < len(coordinates) else None
        if not _sequence(point) or len(point) != 2 or not all(_finite_number(v) for v in point):
            errors.append(f'{name} requires two integer coordinates in [0, 1000].')
            errors.append(f'{name} lacks a coordinate pair with which to check unique occupancy.')
            continue
        if not all(0 <= v <= 1000 and v == int(v) for v in point):
            errors.append(f'{name} requires two integer coordinates in [0, 1000].')
        occupants.setdefault(tuple(point), []).append(name)
    for point, names in occupants.items():
        if len(names) > 1:
            for name in names:
                errors.append(f'{name} shares point {point} with another location.')
    return errors


def _finite_number(value):
    return not isinstance(value, bool) and (isinstance(value, int) or isinstance(value, float) and math.isfinite(value))
