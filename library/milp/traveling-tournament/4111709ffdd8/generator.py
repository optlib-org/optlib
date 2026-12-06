import math
import random
from pyscipopt import Model, quicksum


parameter_schema = [
    {'name': 'expansion_pairs', 'type': 'integer', 'default': 1, 'minimum': 0, 'maximum': 8, 'role': 'size', 'description': 'Number of team pairs added to the four-team league.'}
]

DATA_FIELDS = {
    'num_teams': 'Even count n of teams, with team i based at venue i for i from 0 through n-1. The season has R = 2(n-1) slots.',
    'venue_distances': 'venue_distances[u][v] is the integer distance from venue u to venue v in the layout unit. Distances form a symmetric metric.',
    'layout': 'Venue layout and distance unit: regional_km uses kilometers, circular_steps uses unit cycle edges, and constant_units uses one unit between distinct venues.',
    'city_coordinates': 'city_coordinates[i] gives [east, north] in kilometers for regional team i. The list is empty for circular and constant layouts.'
}

SOLUTION_FIELDS = {
    'hosted_game': 'Active [home team, visiting team, slot] triples for slots 1 through R. Each listed binary indicator is one and all others are zero.',
    'travel_leg': 'Active [team, transition, origin venue, destination venue] entries, including stays. Transition 0 leaves home and R returns home. Unlisted indicators are zero.'
}


def _games(n):
    for i in range(n):
        for j in range(n):
            if i != j:
                for s in range(1, 2 * (n - 1) + 1):
                    yield i, j, s


def _transitions(n):
    last = 2 * (n - 1)
    venues = range(n)
    for i in venues:
        for t in range(last + 1):
            origins = [i] if t == 0 else venues
            destinations = [i] if t == last else venues
            yield i, t, origins, destinations


def _legs(n):
    for i, t, origins, destinations in _transitions(n):
        for u in origins:
            for v in destinations:
                yield i, t, u, v


def _name(family, indices):
    return family + '_' + '_'.join(map(str, indices))


def solution_from_model(data, values) -> dict:
    n = data['num_teams']
    return {
        'hosted_game': [list(k) for k in _games(n) if values[_name('x', k)] > 0.5],
        'travel_leg': [list(k) for k in _legs(n) if values[_name('y', k)] > 0.5]
    }


def model_from_solution(data, solution) -> dict:
    n = data['num_teams']
    values = {}
    for field, family, indices in [('hosted_game', 'x', _games(n)), ('travel_leg', 'y', _legs(n))]:
        active = {tuple(entry) for entry in solution[field]}
        for k in indices:
            values[_name(family, k)] = int(k in active)
    return values


def _witness(n):
    m = n - 1
    first_half = []
    for r in range(m):
        games = [[m, r]] if r % 2 == 0 else [[r, m]]
        for a in range(1, n // 2):
            plus, minus = (r + a) % m, (r - a) % m
            games.append([plus, minus] if a % 2 else [minus, plus])
        first_half.append(games)

    hosted = []
    routes = [[i] for i in range(n)]
    for stage in range(2 * m):
        r = stage if stage < m else (stage - 2) % m
        for home, visitor in first_half[r]:
            if stage >= m:
                home, visitor = visitor, home
            hosted.append([home, visitor, stage + 1])
            routes[home].append(home)
            routes[visitor].append(home)
    legs = []
    for i, route in enumerate(routes):
        route.append(i)
        for t in range(len(route) - 1):
            legs.append([i, t, route[t], route[t + 1]])
    return model_from_solution({'num_teams': n}, {'hosted_game': hosted, 'travel_leg': legs})


def generate_data(seed: int, profile: dict) -> dict:
    n = 4 + 2 * int(profile['expansion_pairs'])
    witness = _witness(n)
    rng = random.Random(seed)
    layout = 'circular_steps'
    if n in (6, 8, 10):
        layout = rng.choice(['regional_km', 'regional_km', 'circular_steps', 'constant_units'])
    coordinates = []
    if layout == 'regional_km':
        for i in range(n):
            east = 400 * (i // 2) + 100 * (i % 2)
            coordinates.append([rng.randint(east, east + 70), rng.randint(0, 120)])
        distances = [[math.ceil(math.hypot(x - u, y - v)) for u, v in coordinates] for x, y in coordinates]
    elif layout == 'circular_steps':
        distances = [[min(abs(i - j), n - abs(i - j)) for j in range(n)] for i in range(n)]
    else:
        distances = [[int(i != j) for j in range(n)] for i in range(n)]
    return {'num_teams': n, 'venue_distances': distances, 'layout': layout, 'city_coordinates': coordinates, 'feasibility_witness': witness}


def build_model(data: dict) -> Model:
    n = data['num_teams']
    teams = range(n)
    last = 2 * (n - 1)
    slots = range(1, last + 1)
    distance = data['venue_distances']
    model = Model('TTP3')
    x = {k: model.addVar(name=_name('x', k), vtype='B', lb=0, ub=1) for k in _games(n)}
    y = {k: model.addVar(name=_name('y', k), vtype='B', lb=0, ub=1) for k in _legs(n)}
    home = {}
    for i in teams:
        opponents = [j for j in teams if j != i]
        for j in opponents:
            model.addCons(quicksum(x[i, j, s] for s in slots) == 1, name=f'fixture_{i}_{j}')
            if i < j:
                for s in range(1, last):
                    meetings = quicksum(x[i, j, a] + x[j, i, a] for a in (s, s + 1))
                    model.addCons(meetings <= 1, name=f'spacing_{i}_{j}_{s}')
        for s in slots:
            home[i, s] = quicksum(x[i, j, s] for j in opponents)
            away = quicksum(x[j, i, s] for j in opponents)
            model.addCons(home[i, s] + away == 1, name=f'participation_{i}_{s}')
        for s in range(1, last - 2):
            count = quicksum(home[i, a] for a in range(s, s + 4))
            model.addCons(count <= 3, name=f'homelimit_{i}_{s}')
            model.addCons(count >= 1, name=f'roadlimit_{i}_{s}')

    def occupancy(i, stage, venue):
        if stage == 0 or stage == last + 1:
            return int(venue == i)
        if venue == i:
            return home[i, stage]
        return x[venue, i, stage]

    for i, t, origins, destinations in _transitions(n):
        for u in origins:
            outgoing = quicksum(y[i, t, u, v] for v in destinations)
            model.addCons(outgoing == occupancy(i, t, u), name=f'departure_{i}_{t}_{u}')
        for v in destinations:
            incoming = quicksum(y[i, t, u, v] for u in origins)
            model.addCons(incoming == occupancy(i, t + 1, v), name=f'arrival_{i}_{t}_{v}')
    model.setObjective(quicksum(distance[u][v] * leg for (i, t, u, v), leg in y.items()), 'minimize')
    return model
