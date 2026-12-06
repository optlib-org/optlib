import math
import random

OBJECTIVE_SENSE = 'minimize'


def _finite_time(value):
    return type(value) is int or (type(value) is float and math.isfinite(value))


def _window(windows, customer):
    if not isinstance(windows, (list, tuple)) or customer > len(windows):
        return None
    pair = windows[customer - 1]
    if not isinstance(pair, (list, tuple)) or len(pair) != 2:
        return None
    opening, closing = pair
    if not _finite_time(opening) or not _finite_time(closing) or opening > closing:
        return None
    return opening, closing


def check_objects(data):
    n = data.get('num_customers')
    if type(n) is not int or n < 0:
        return ['A nonnegative integer customer count is required to identify the customers.']
    windows = data.get('customer_windows')
    errors = []
    for customer in range(1, n + 1):
        if _window(windows, customer) is None:
            errors.append(f'Customer {customer} requires a window with finite opening and closing times and opening at or before closing.')
    if isinstance(windows, (list, tuple)):
        for customer in range(n + 1, len(windows) + 1):
            errors.append(f'Window {customer} has no corresponding customer among IDs 1 through {n}.')
    return errors


def _valid_id(node, n):
    return type(node) is int and 0 <= node <= n


def _duration(matrix, origin, destination):
    try:
        value = matrix[origin][destination]
    except (IndexError, KeyError, TypeError):
        return None
    if _finite_time(value) and value >= 0:
        return value
    return None


def check_solution(data, solution):
    n = data['num_customers']
    tour = solution.get('tour') if isinstance(solution, dict) else None
    if not isinstance(tour, (list, tuple)):
        return ['The solution must supply an ordered tour of node IDs.']

    errors = []
    stops = []
    visits = [0] * (n + 1)
    for position, node in enumerate(tour):
        if _valid_id(node, n):
            stops.append(node)
            visits[node] += 1
        else:
            stops.append(None)
            errors.append(f'Stop at position {position} must be an integer node ID from 0 through {n}.')

    if len(stops) < 3 or stops[0] != 0 or stops[-1] != 0 or 0 in stops[1:-1]:
        errors.append('The vehicle must leave depot 0 once and return to it once, with customer stops between departure and return.')
    for customer in range(1, n + 1):
        if visits[customer] != 1:
            errors.append(f'Customer {customer} must be visited exactly once and appears {visits[customer]} times.')

    windows = data.get('customer_windows')
    matrix = data.get('travel_times')
    earliest = 0 if stops and stops[0] == 0 else None
    for origin, destination in zip(stops, stops[1:]):
        if origin is None or destination is None:
            earliest = None
            continue
        duration = _duration(matrix, origin, destination)
        if duration is None:
            errors.append(f'Leg {origin} to {destination} requires a finite nonnegative directed travel time.')
            earliest = None
        elif earliest is not None:
            earliest += duration
        if destination == 0:
            continue
        window = _window(windows, destination)
        if window is None:
            errors.append(f'Customer {destination} has no valid window for checking this visit.')
            earliest = None
            continue
        opening, closing = window
        earliest = opening if earliest is None else max(opening, earliest)
        if earliest > closing:
            errors.append(f'Customer {destination} can be visited no earlier than {earliest}, after its closing time {closing}.')
    return errors


def solution_objective(data, solution):
    tour = solution['tour']
    n = data['num_customers']
    if not isinstance(tour, (list, tuple)) or any(not _valid_id(node, n) for node in tour):
        raise ValueError('Computing travel time requires an ordered sequence of valid node IDs.')
    total = 0
    for origin, destination in zip(tour, tour[1:]):
        duration = _duration(data['travel_times'], origin, destination)
        if duration is None:
            raise ValueError(f'Leg {origin} to {destination} has no valid travel time.')
        total += duration
    return float(total)


def random_solutions(data, seed, count):
    n = data['num_customers']
    if count <= 0 or n < 1 or check_objects(data):
        return []
    rng = random.Random(seed)
    matrix = data['travel_times']
    windows = data['customer_windows']
    customers = range(1, n + 1)
    min_incoming = [0] * (n + 1)
    for customer in customers:
        min_incoming[customer] = min(matrix[i][customer] for i in range(n + 1) if i != customer)

    results = []
    seen = set()

    def choices(last, clock, remaining):
        candidates = []
        for customer in remaining:
            opening, closing = windows[customer - 1]
            # Every completion needs an incoming leg to this customer after the current time.
            if clock + min_incoming[customer] > closing:
                return []
            start = max(opening, clock + matrix[last][customer])
            if start <= closing:
                candidates.append((customer, start))
        rng.shuffle(candidates)
        priority = rng.randrange(4)
        if priority == 0:
            candidates.sort(key=lambda item: windows[item[0] - 1][1])
        elif priority == 1:
            candidates.sort(key=lambda item: item[1])
        elif priority == 2:
            candidates.sort(key=lambda item: matrix[last][item[0]])
        return candidates

    def search(budget, stop_after_new):
        remaining = set(customers)
        path = [0]
        stack = [iter(choices(0, 0, remaining))]
        steps = 0
        while stack:
            move = next(stack[-1], None)
            if move is None:
                stack.pop()
                if len(path) > 1:
                    remaining.add(path.pop())
                continue
            if budget is not None and steps >= budget:
                return False
            steps += 1
            customer, start = move
            path.append(customer)
            remaining.remove(customer)
            if remaining:
                stack.append(iter(choices(customer, start, remaining)))
                continue
            key = tuple(path)
            if key not in seen:
                solution = {'tour': path + [0]}
                if not check_solution(data, solution):
                    seen.add(key)
                    results.append(solution)
                    if stop_after_new or len(results) == count:
                        return False
            remaining.add(path.pop())
        return True

    # Independent starts vary the early stops as well as the end of the tour.
    for _ in range(min(32, 2 * count + 4)):
        exhausted = search(4 * n, True)
        if exhausted or len(results) == count:
            return results
    budget = None if n <= 9 else max(8000, 100 * n, 40 * n * count)
    search(budget, False)
    return results
