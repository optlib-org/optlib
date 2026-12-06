import math
import random
import pyscipopt


parameter_schema = [
    {'name': 'town_pairs', 'type': 'integer', 'default': 32, 'minimum': 16, 'maximum': 256, 'role': 'size', 'description': 'Number of successive town pairs, with one station on each bank.'},
    {'name': 'route_choices', 'type': 'integer', 'default': 5, 'minimum': 2, 'maximum': 5, 'role': 'difficulty', 'description': 'Number of distinct through routes sampled per middle link.'},
    {'name': 'peak_frequency', 'type': 'integer', 'default': 3, 'minimum': 1, 'maximum': 3, 'role': 'data', 'description': 'Maximum allowed departures per direction per hour on one route.'}
]

DATA_FIELDS = {
    'num_stations': 'Number of stations, indexed from zero in town-pair order, negative bank first.',
    'num_links': 'Number of undirected physical track links, indexed from zero.',
    'num_routes': 'Number of predefined all-stop routes, indexed from zero, with one-link shuttles first in link order.',
    'stations': 'stations[s] gives [longitudinal km, signed lateral km, catchment residents, interchange flag] for station s. The flag is 1 at a hub and 0 elsewhere.',
    'links': 'links[e] gives the two endpoint station indices of undirected link e.',
    'link_km': 'link_km[e] is the length of physical link e in whole km.',
    'routes': 'routes[r] lists the link indices of route r in traversal order. The train calls at every station along this path.',
    'allowed_frequencies': 'Ascending common route frequencies in departures per direction per hour, including zero for an unused route.',
    'min_coaches': 'Minimum number of coaches per train on an operated route.',
    'max_coaches': 'Maximum number of coaches per train on an operated route.',
    'seats_per_coach': 'Common seating capacity in seats per coach.',
    'min_link_frequency': 'min_link_frequency[e] is the minimum trains per direction per hour on link e.',
    'max_link_frequency': 'max_link_frequency[e] is the maximum trains per direction per hour on link e.',
    'link_seat_demand': 'link_seat_demand[e] is the required seats per direction per hour on link e.',
    'link_coach_demand': 'link_coach_demand[e] is the minimum whole coaches per direction per hour needed to carry the seat demand on link e.',
    'option_seat_capacity': 'option_seat_capacity[f-1][c-min_coaches] is the seats per direction per hour supplied on each traversed link by frequency f and consist c.',
    'option_operating_cost': 'option_operating_cost[r][f-1][c-min_coaches] is the annual personnel and rolling-stock cost in instance monetary units for both directions of route r at frequency f with c coaches per train.',
    'cost_scale': 'Common conversion factor in instance monetary units per base monetary unit of annual operating cost.'
}

SOLUTION_FIELDS = {
    'selected_option': 'selected_option[r][f-1][c-min_coaches] is 1 when route r operates f trains per direction per hour with c coaches per train and 0 otherwise. An all-zero route is unused.'
}


def _through_paths(adjacency, links, middle):
    left, right = links[middle]
    candidates = []

    def extend(u, v, visited, path):
        if len(path) == 13:
            return
        for a, left_edge in adjacency[u]:
            if a in visited:
                continue
            for b, right_edge in adjacency[v]:
                if b == a or b in visited:
                    continue
                extended = [left_edge] + path + [right_edge]
                candidates.append(min(extended, extended[::-1]))
                extend(a, b, visited | {a, b}, extended)

    extend(left, right, {left, right}, [middle])
    return sorted(candidates)


def _base_cost(distance, stops, frequency, coaches):
    cycle_minutes = 2 * (distance + stops + 10)
    trainsets = (frequency * cycle_minutes + 59) // 60
    annual_fixed = 6000 * trainsets * (90 + 15 * coaches)
    # The mileage rate is (50 + 11 * coaches) / 20 per train-km.
    annual_mileage = 600 * distance * frequency * (50 + 11 * coaches)
    return annual_fixed + annual_mileage


def _name(r, f, c):
    return f'x_{r}_{f}_{c}'


def generate_data(seed: int, profile: dict) -> dict:
    rng = random.Random(seed)
    pairs = int(profile['town_pairs'])
    choices = int(profile['route_choices'])
    peak = int(profile['peak_frequency'])
    stations = []
    links = []
    position = 0
    for i in range(pairs):
        if i > 0:
            position += rng.randint(4, 9)
        hub = int(i % 3 == 0 or i == pairs - 1)
        for bank in range(2):
            lateral = (2 * bank - 1) * rng.randint(2, 4)
            residents = rng.randint(15000, 55000) if hub else rng.randint(2000, 15000)
            stations.append([position, lateral, residents, hub])
            if i > 0:
                s = 2 * i + bank
                links.append([s - 2, s])
        if hub:
            links.append([2 * i, 2 * i + 1])

    frequencies = list(range(peak + 1))
    min_coaches, max_coaches, seats = 1, 7, 80
    coaches = range(min_coaches, max_coaches + 1)
    adjacency = [[] for station in stations]
    link_km = []
    shuttle_frequency = []
    minimum = []
    maximum = []
    demand = []
    for e, (u, v) in enumerate(links):
        adjacency[u].append([v, e])
        adjacency[v].append([u, e])
        a, b = stations[u], stations[v]
        link_km.append(math.ceil(math.hypot(a[0] - b[0], a[1] - b[1])))
        population_sum = a[2] + b[2]
        q = min(peak, 1 + population_sum // 36000)
        shuttle_frequency.append(q)
        minimum.append(2 if population_sum >= 70000 and q >= 2 else 1)
        maximum.append(q + max(a[3], b[3]))
        demand.append(min(6 * q * seats, (3 * population_sum + 999) // 1000))

    routes = [[e] for e in range(len(links))]
    for e in range(len(links)):
        routes.extend(rng.sample(_through_paths(adjacency, links, e), choices))

    base_costs = []
    for path in routes:
        distance = sum(link_km[e] for e in path)
        stops = len(path) - 1
        base_costs.append([[_base_cost(distance, stops, f, c) for c in coaches] for f in frequencies[1:]])
    ordered = sorted(cost for route in base_costs for row in route for cost in row)
    n = len(ordered)
    median = (ordered[(n - 1) // 2] + ordered[n // 2]) / 2
    scale = 18648600 / median
    witness = {
        _name(r, f, c): int(r < len(links) and f == shuttle_frequency[r] and c == max_coaches)
        for r in range(len(routes)) for f in frequencies[1:] for c in coaches
    }
    return {
        'num_stations': len(stations), 'num_links': len(links), 'num_routes': len(routes),
        'stations': stations, 'links': links, 'link_km': link_km, 'routes': routes,
        'allowed_frequencies': frequencies, 'min_coaches': min_coaches, 'max_coaches': max_coaches,
        'seats_per_coach': seats, 'min_link_frequency': minimum, 'max_link_frequency': maximum,
        'link_seat_demand': demand, 'link_coach_demand': [(d + seats - 1) // seats for d in demand],
        'option_seat_capacity': [[seats * f * c for c in coaches] for f in frequencies[1:]],
        'option_operating_cost': [[[cost * scale for cost in row] for row in route] for route in base_costs],
        'cost_scale': scale, 'feasibility_witness': witness
    }


def build_model(data: dict) -> pyscipopt.Model:
    model = pyscipopt.Model('railway')
    frequencies = data['allowed_frequencies'][1:]
    first = data['min_coaches']
    coaches = range(first, data['max_coaches'] + 1)
    covering = [[] for e in range(data['num_links'])]
    route_service = []
    route_capacity = []
    objective = []
    for r, path in enumerate(data['routes']):
        options = []
        service = []
        capacity = []
        for f in frequencies:
            for c in coaches:
                x = model.addVar(name=_name(r, f, c), vtype='B', lb=0, ub=1)
                options.append(x)
                service.append(f * x)
                capacity.append((f * c) * x)
                objective.append(data['option_operating_cost'][r][f - 1][c - first] * x)
        if options:
            model.addCons(pyscipopt.quicksum(options) <= 1, name=f'choice_{r}')
        route_service.append(pyscipopt.quicksum(service))
        route_capacity.append(pyscipopt.quicksum(capacity))
        for e in path:
            covering[e].append(r)

    for e, routes in enumerate(covering):
        service = [route_service[r] for r in routes]
        capacity = [route_capacity[r] for r in routes]
        if service:
            trains = pyscipopt.quicksum(service)
            model.addCons(trains >= data['min_link_frequency'][e], name=f'minimumservice_{e}')
            model.addCons(trains <= data['max_link_frequency'][e], name=f'maximumservice_{e}')
        if capacity:
            model.addCons(pyscipopt.quicksum(capacity) >= data['link_coach_demand'][e], name=f'capacity_{e}')
    model.setObjective(pyscipopt.quicksum(objective), 'minimize')
    return model


def solution_from_model(data, values) -> dict:
    frequencies = data['allowed_frequencies'][1:]
    coaches = range(data['min_coaches'], data['max_coaches'] + 1)
    return {'selected_option': [
        [[int(round(values[_name(r, f, c)])) for c in coaches] for f in frequencies]
        for r in range(data['num_routes'])
    ]}


def model_from_solution(data, solution) -> dict:
    selected = solution['selected_option']
    first = data['min_coaches']
    return {
        _name(r, f, c): selected[r][f - 1][c - first]
        for r in range(data['num_routes']) for f in data['allowed_frequencies'][1:]
        for c in range(first, data['max_coaches'] + 1)
    }
