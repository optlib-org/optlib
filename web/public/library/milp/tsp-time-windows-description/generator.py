import heapq
import math
import random
import pyscipopt


DATA_FIELDS = {
    'num_customers': 'Number of customers, with IDs 1 through n and depot ID 0.',
    'travel_times': 'travel_times[i][j] gives minutes from stop i to stop j, including service at i. Diagonal entries are zero. Row 0 gives departures and column 0 gives returns.',
    'customer_windows': 'customer_windows[i-1] gives the inclusive [opening, closing] visit-start times for customer i, in minutes from depot departure.',
    'locations': 'locations[i] gives the [east, north] coordinates of stop i in city blocks, with the depot first.',
    'service_minutes': 'service_minutes[i] gives the handling duration at stop i in minutes, with the depot first.'
}
SOLUTION_FIELDS = {
    'tour': 'Ordered list of stop IDs beginning at depot 0, visiting every customer once, and ending at depot 0.'
}
parameter_schema = [
    {'name': 'num_customers', 'type': 'integer', 'default': 16, 'minimum': 1, 'maximum': 240, 'role': 'size', 'description': 'Number of customer addresses.'},
    {'name': 'window_margin', 'type': 'integer', 'default': 24, 'minimum': 0, 'maximum': 120, 'role': 'difficulty', 'description': 'Minutes of flexibility on either side of a planned visit, with opening time bounded below by zero.'}
]


def _driving_times(origin):
    east, north = origin
    dist = [[math.inf] * 25 for _ in range(25)]
    dist[east][north] = 0
    queue = [(0, east, north)]
    while queue:
        minutes, east, north = heapq.heappop(queue)
        if minutes != dist[east][north]:
            continue
        east_cost = 1 if north % 2 == 0 else 3
        north_cost = 1 if east % 2 == 0 else 3
        neighbors = ((east + 1, north, east_cost), (east - 1, north, 4 - east_cost),
                     (east, north + 1, north_cost), (east, north - 1, 4 - north_cost))
        for x, y, cost in neighbors:
            if 0 <= x < 25 and 0 <= y < 25 and minutes + cost < dist[x][y]:
                dist[x][y] = minutes + cost
                heapq.heappush(queue, (dist[x][y], x, y))
    return dist


def generate_data(seed: int, profile: dict) -> dict:
    n = int(profile['num_customers'])
    margin = int(profile['window_margin'])
    rng = random.Random(seed)
    order = list(range(1, n + 1))
    rng.shuffle(order)
    tour = [0] + order + [0]

    pools = []
    for east, north in ((6, 6), (18, 6), (18, 18), (6, 18)):
        pools.append([[x, y] for x in range(east - 4, east + 5)
                      for y in range(north - 4, north + 5)])
    locations = [[12, 12]]
    for i in range(1, n + 1):
        pool = pools[(i - 1) % 4]
        locations.append(pool.pop(rng.randrange(len(pool))))
    service = [0] + [rng.randint(2, 6) for _ in range(n)]
    travel = []
    for i, origin in enumerate(locations):
        dist = _driving_times(origin)
        travel.append([0 if i == j else service[i] + dist[x][y]
                       for j, (x, y) in enumerate(locations)])

    planned = [0] * (n + 1)
    for i, j in zip(tour, order):
        planned[j] = planned[i] + travel[i][j]
    last = order[-1]
    return_minute = planned[last] + travel[last][0]
    shift_end = 60 * ((return_minute + 59) // 60)
    full_shift = set(rng.sample(range(1, n + 1), n // 3))
    windows = []
    for i in range(1, n + 1):
        if i in full_shift:
            opening, closing = 0, shift_end
        else:
            # Dispatch offers two-hour receiving slots centered on whole hours.
            center = 60 * ((planned[i] + 30) // 60)
            opening, closing = center - 60, center + 60
        windows.append([max(0, opening - margin), closing + margin])

    data = {'num_customers': n, 'travel_times': travel, 'customer_windows': windows,
            'locations': locations, 'service_minutes': service}
    data['feasibility_witness'] = model_from_solution(data, {'tour': tour})
    return data


def build_model(data: dict) -> pyscipopt.Model:
    n = data['num_customers']
    stops = range(n + 1)
    customers = range(1, n + 1)
    travel = data['travel_times']
    windows = data['customer_windows']
    horizon = max(0, max(windows[i - 1][1] + travel[i][0] for i in customers))
    bounds = [[0, 0]] + windows + [[0, horizon]]

    model = pyscipopt.Model('TSPTW')
    x = [[model.addVar(name=f'x_{i}_{j}', vtype='B', lb=0, ub=1) if i != j else None
          for j in stops] for i in stops]
    t = [model.addVar(name=f't_{k}', vtype='C', lb=lo, ub=hi)
         for k, (lo, hi) in enumerate(bounds)]
    u = [None] + [model.addVar(name=f'u_{i}', vtype='C', lb=1, ub=n) for i in customers]

    for i in stops:
        outgoing = [x[i][j] for j in stops if i != j]
        incoming = [x[j][i] for j in stops if i != j]
        model.addCons(pyscipopt.quicksum(outgoing) == 1, name=f'departure_{i}')
        model.addCons(pyscipopt.quicksum(incoming) == 1, name=f'arrival_{i}')
    for i in stops:
        for j in stops:
            if i == j:
                continue
            dest = n + 1 if j == 0 else j
            m = max(0, bounds[i][1] + travel[i][j] - bounds[dest][0])
            model.addCons(t[dest] >= t[i] + travel[i][j] - m * (1 - x[i][j]),
                          name=f'timing_{i}_{j}')
            if i != 0 and j != 0:
                model.addCons(u[j] >= u[i] + 1 - n * (1 - x[i][j]),
                              name=f'sequence_{i}_{j}')
    cost = pyscipopt.quicksum(travel[i][j] * x[i][j] for i in stops for j in stops if i != j)
    model.setObjective(cost, 'minimize')
    return model


def solution_from_model(data, values) -> dict:
    stops = range(data['num_customers'] + 1)
    successor = [next(j for j in stops if i != j and values[f'x_{i}_{j}'] > 0.5) for i in stops]
    tour = [0]
    for _ in stops:
        tour.append(successor[tour[-1]])
    return {'tour': tour}


def model_from_solution(data, solution) -> dict:
    stops = range(data['num_customers'] + 1)
    tour = solution['tour']
    successor = [0] * len(stops)
    for i, j in zip(tour, tour[1:]):
        successor[i] = j
    return {f'x_{i}_{j}': int(successor[i] == j) for i in stops for j in stops if i != j}
