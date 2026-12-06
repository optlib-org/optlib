import math
import random
from pyscipopt import Model, quicksum


parameter_schema = [
    {'name': 'num_candidate_stations', 'type': 'integer', 'default': 16, 'minimum': 2, 'maximum': 160, 'role': 'size'},
    {'name': 'fleet_limit', 'type': 'integer', 'default': 12, 'minimum': 1, 'maximum': 32, 'role': 'difficulty'},
    {'name': 'busy_fraction', 'type': 'number', 'default': 0.3, 'minimum': 0.1, 'maximum': 0.6, 'role': 'data'},
    {'name': 'coverage_time_standard', 'type': 'number', 'default': 9, 'minimum': 8, 'maximum': 10, 'role': 'difficulty'},
    {'name': 'pretravel_delay', 'type': 'number', 'default': 1.5, 'minimum': 1, 'maximum': 2, 'role': 'data'},
]

DATA_FIELDS = {
    'num_demand_nodes': 'Number of Priority 1 demand nodes, with IDs 1 through m.',
    'num_candidate_stations': 'Number of candidate ambulance stations, with IDs 1 through n.',
    'fleet_limit': 'Maximum number of whole ambulances available for deployment citywide.',
    'station_capacities': 'Entry j-1 is the capacity of station j in whole ambulances.',
    'demand_rates': 'Entry i-1 is the expected number of Priority 1 calls per year at node i.',
    'busy_fraction': 'Probability that an individual ambulance is busy at call arrival, common to all units with independent busy states.',
    'travel_times': 'Entry [j-1][i-1] is deterministic driving time in minutes from station j to demand node i.',
    'pretravel_delay': 'Common elapsed time in minutes from call receipt until travel begins.',
    'coverage_time_standard': 'Maximum qualifying time in minutes from call receipt to arrival, including pretravel delay.',
    'coverage_pairs': 'All one-based [i, j] demand-node and station IDs meeting the inclusive response standard, sorted by i then j.',
    'node_coordinates': 'Entry i-1 gives the [east, north] coordinates of node i in kilometres.',
    'catchment_population': 'Entry i-1 is the number of residents represented by demand node i.',
    'station_nodes': 'Entry j-1 is the one-based demand-node ID hosting station j.',
}

SOLUTION_FIELDS = {
    'units_at_station': 'Entry j-1 is the number of whole ambulances deployed at station j.',
    'coverage_level': 'Entry [i-1][k-1] is 1 if node i receives credit for coverage level k and 0 otherwise, for levels 1 through the fleet limit.',
}


def _covering_stations(times, node_index, delay, standard):
    return [j for j, row in enumerate(times, start=1) if row[node_index] + delay <= standard]


def _street_distance(origin, destination):
    dx = abs(origin[0] - destination[0])
    dy = abs(origin[1] - destination[1])
    return max(dx, dy) + (math.sqrt(2) - 1) * min(dx, dy)


def _inbound_approaches(center, rng):
    axis = rng.uniform(0, math.tau)
    cross = axis + rng.uniform(1.00, 2.14)
    bearings = [axis, axis + math.pi + rng.uniform(-0.45, 0.45), cross]
    if rng.random() < 0.70:
        bearings.append(cross + math.pi + rng.uniform(-0.45, 0.45))
    approaches = []
    for bearing in bearings:
        length = rng.uniform(3.70, 4.45)
        speed = rng.uniform(52, 60)
        entrance = [center[0] + length * math.cos(bearing),
                    center[1] + length * math.sin(bearing)]
        approaches.append([entrance, 60 * 1.08 * length / speed])
    return approaches


def _district_travel_times(coordinates, station_nodes, rng):
    block = 0.18
    origins = [coordinates[host - 1] for host in station_nodes]
    times = [[] for host in station_nodes]
    approaches_by_zone = {}
    for destination in coordinates:
        col = math.floor(destination[0] / block)
        row = math.floor(destination[1] / block)
        key = f'{col}_{row}'
        center = [(col + 0.5) * block, (row + 0.5) * block]
        if key not in approaches_by_zone:
            approaches_by_zone[key] = _inbound_approaches(center, rng)
        final_drive = 60 * _street_distance(center, destination) / 24
        for j, origin in enumerate(origins):
            minutes = 60 * _street_distance(origin, destination) / 24
            for entrance, arterial_drive in approaches_by_zone[key]:
                access_drive = 60 * _street_distance(origin, entrance) / 32
                minutes = min(minutes, access_drive + arterial_drive + final_drive)
            times[j].append(minutes)
    return times


def generate_data(seed: int, profile: dict) -> dict:
    rng = random.Random(seed)
    n = int(profile['num_candidate_stations'])
    r = int(profile['fleet_limit'])
    p = float(profile['busy_fraction'])
    standard = float(profile['coverage_time_standard'])
    delay = float(profile['pretravel_delay'])
    m = 180 * n // 16

    town_count = (n + 15) // 16
    columns = math.ceil(math.sqrt(town_count))
    base, extra = divmod(n, town_count)
    sectors = []
    for town in range(town_count):
        count = base + int(town < extra)
        east = 6 + 11 * (town % columns)
        north = 6 + 11 * (town // columns)
        scale = math.sqrt(count / 16)
        angle_step = math.tau / count
        rotation = rng.uniform(0, math.tau)
        for sector in range(count):
            sectors.append([east, north, scale, rotation + sector * angle_step, angle_step])

    station_nodes = list(range(1, n + 1))
    coordinates = []
    population = []
    for i in range(m):
        sector = i if i < n else rng.randrange(n)
        east, north, scale, bearing, angle_step = sectors[sector]
        if i < n:
            radius = rng.uniform(4.2, 4.6)
            offset = 0.22
        else:
            if rng.random() < 0.88:
                radius = 1.35 * math.sqrt(rng.random())
            else:
                radius = math.sqrt(rng.uniform(1.35 ** 2, 5.1 ** 2))
            offset = 0.5
        angle = bearing + angle_step * rng.uniform(-offset, offset)
        coordinates.append([east + scale * radius * math.cos(angle),
                            north + scale * radius * math.sin(angle)])
        density = 1 + 0.8 * math.exp(-radius ** 2 / 8)
        population.append(math.floor(650 + 1100 * density * rng.random() ** 2))

    capacities = [rng.randint(2, 4) for j in range(n)]
    times = _district_travel_times(coordinates, station_nodes, rng)
    pairs = [[i + 1, j] for i in range(m) for j in _covering_stations(times, i, delay, standard)]
    data = {
        'num_demand_nodes': m,
        'num_candidate_stations': n,
        'fleet_limit': r,
        'station_capacities': capacities,
        'demand_rates': [0.012 * residents for residents in population],
        'busy_fraction': p,
        'travel_times': times,
        'pretravel_delay': delay,
        'coverage_time_standard': standard,
        'coverage_pairs': pairs,
        'node_coordinates': coordinates,
        'catchment_population': population,
        'station_nodes': station_nodes,
    }
    data['feasibility_witness'] = model_from_solution(data, {
        'units_at_station': [0] * n,
        'coverage_level': [[0] * r for i in range(m)],
    })
    return data


def build_model(data: dict) -> Model:
    model = Model('MEXCLP')
    r = data['fleet_limit']
    p = data['busy_fraction']
    z = [model.addVar(name=f'z_{j}', vtype='I', lb=0, ub=capacity)
         for j, capacity in enumerate(data['station_capacities'], start=1)]
    model.addCons(quicksum(z) <= r, name='fleet')
    marginal = [(1 - p) * p ** k for k in range(r)]
    objective = []
    for i, demand in enumerate(data['demand_rates'], start=1):
        credits = [model.addVar(name=f'y_{i}_{k}', vtype='B', lb=0, ub=1) for k in range(1, r + 1)]
        stations = _covering_stations(data['travel_times'], i - 1, data['pretravel_delay'], data['coverage_time_standard'])
        units = [z[j - 1] for j in stations]
        available = quicksum(units) if units else 0
        model.addCons(quicksum(credits) <= available, name=f'cover_{i}')
        objective.extend(demand * weight * credit for weight, credit in zip(marginal, credits))
    model.setObjective(quicksum(objective), sense='maximize')
    return model


def solution_from_model(data: dict, values: dict) -> dict:
    return {
        'units_at_station': [int(round(values[f'z_{j}'])) for j in range(1, data['num_candidate_stations'] + 1)],
        'coverage_level': [[int(round(values[f'y_{i}_{k}'])) for k in range(1, data['fleet_limit'] + 1)]
                           for i in range(1, data['num_demand_nodes'] + 1)],
    }


def model_from_solution(data: dict, solution: dict) -> dict:
    values = {f'z_{j}': count for j, count in enumerate(solution['units_at_station'], start=1)}
    for i, row in enumerate(solution['coverage_level'], start=1):
        values.update({f'y_{i}_{k}': credit for k, credit in enumerate(row, start=1)})
    return values
