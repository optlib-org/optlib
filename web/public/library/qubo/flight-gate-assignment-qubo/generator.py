"""Flight gate assignment using the supplied Stollenwerk–Lobe–Jung QUBO.

The walking objective, strict occupancy conflicts and penalty formulas follow
 the supplied problem definition. The timetable, terminal, agents and bookings
are synthetic. The incoming-flow margin in epsilon is an inferred choice.
"""

import math
import random
from pyscipopt import Model, quicksum
from pyscipopt.recipes.nonlinear import set_nonlinear_objective


parameter_schema = {
    'num_flights': {'type': 'integer', 'default': 36, 'minimum': 2, 'maximum': 288},
    'spare_gates': {'type': 'integer', 'default': 1, 'minimum': 0, 'maximum': 10},
}

DATA_FIELDS = {
    'flights': 'flights[i] is the unique identifier of aircraft visit i in schedule order.',
    'gates': 'gates[a] is the unique identifier of gate a in terminal order.',
    'arrival_times': 'arrival_times[i] is the arrival minute of visit i from the start of the day.',
    'departure_times': 'departure_times[i] is the departure minute of visit i from the start of the day.',
    'buffer_time': 'Airport-wide clearance allowance in minutes after departure.',
    'arriving_passengers': 'arriving_passengers[i] counts passengers walking from visit i to baggage claim.',
    'departing_passengers': 'departing_passengers[i] counts passengers walking from check-in to visit i.',
    'transfer_passengers': 'transfer_passengers[i][j] counts passengers arriving on visit i and departing on visit j.',
    'gate_to_baggage_times': 'gate_to_baggage_times[a] is the walking time in minutes from gate a to baggage claim.',
    'check_in_to_gate_times': 'check_in_to_gate_times[a] is the walking time in minutes from check-in to gate a.',
    'gate_to_gate_times': 'gate_to_gate_times[a][b] is the walking time in minutes from gate a to gate b including gate-area circulation.',
    'terminal': 'pier_positions[p] is the attachment of pier p in metres from check-in along the hall, gate_piers[a] is the pier index of gate a, gate_depths[a] is its distance in metres from that attachment, pedestrian_speeds[h] is the speed of pedestrian h in metres per minute, and clearance_durations[c] is the service time of clearance agent c in minutes.',
    'flight_loads': 'flight_loads[i] gives the inbound and outbound onboard passenger counts of visit i in that order.',
}

SOLUTION_FIELDS = {
    'flight_gate_assignment': 'flight_gate_assignment[i][a] is 1 when aircraft visit i uses gate a for both arrival and departure, and 0 otherwise.',
}


def _name(i, a):
    return f'x_{i}_{a}'


def _schedule(rng, count, bank_count, gate_count):
    banks = []
    arrivals = []
    departures = []
    witness = {}
    for k in range(bank_count):
        size = count // bank_count + int(k < count % bank_count)
        planted = rng.sample(range(gate_count), size)
        bank = list(range(len(arrivals), len(arrivals) + size))
        banks.append(bank)
        available = list(range(55))
        offsets = []
        for _ in bank:
            weights = [1 + min(t, 54 - t) for t in available]
            offset = rng.choices(available, weights=weights, k=1)[0]
            offsets.append(offset)
            available.remove(offset)
        # Even the last arrival clears its gate by bank start + 54 + 120 + 20.
        for i, offset, gate in zip(bank, sorted(offsets), planted):
            arrival = 60 + 215 * k + offset
            arrivals.append(arrival)
            departures.append(arrival + rng.randint(30, 120))
            for a in range(gate_count):
                witness[_name(i, a)] = int(a == gate)
    return banks, arrivals, departures, witness


def _terminal(rng, gate_count):
    positions = [20, 100]
    piers = [a % 2 for a in range(gate_count)]
    depths = []
    for a, pier in enumerate(piers):
        bay_length = 450 / ((gate_count + 1 - pier) // 2)
        depths.append((a // 2 + rng.uniform(0.25, 0.75)) * bay_length)
    speeds = [rng.randint(60, 84) for _ in range(3)]
    durations = [rng.randint(10, 20) for _ in range(3)]
    terminal = {'pier_positions': positions, 'gate_piers': piers, 'gate_depths': depths,
                'pedestrian_speeds': speeds, 'clearance_durations': durations}

    def minutes(distance):
        return math.ceil(1 + sum(distance / speed for speed in speeds) / len(speeds))

    baggage = [minutes(depths[a] + 120 - positions[p]) for a, p in enumerate(piers)]
    check_in = [minutes(positions[p] + depths[a]) for a, p in enumerate(piers)]
    walks = []
    for a, p in enumerate(piers):
        row = []
        for b, q in enumerate(piers):
            if p == q:
                distance = abs(depths[a] - depths[b])
            else:
                distance = depths[a] + abs(positions[p] - positions[q]) + depths[b]
            row.append(minutes(distance))
        walks.append(row)
    return terminal, baggage, check_in, walks


def _bookings(rng, banks, arrivals, departures):
    count = len(arrivals)
    loads = [[rng.randint(90, 200), rng.randint(90, 200)] for _ in arrivals]
    destinations = [[] for _ in arrivals]
    origins_per_visit = [0] * count
    links = 0
    for k in range(0, len(banks), 2):
        left = banks[k].copy()
        right = banks[k + 1].copy()
        rng.shuffle(left)
        rng.shuffle(right)
        for h in range(max(len(left), len(right))):
            i = left[h % len(left)]
            j = right[h % len(right)]
            destinations[i].append(j)
            origins_per_visit[j] += 1
            links += 1

    target = round(80 * count / 89)
    if links < target:
        candidates = []
        for i, arrival in enumerate(arrivals):
            for j, departure in enumerate(departures):
                wait = departure - arrival
                if i != j and 30 <= wait <= 390 and j not in destinations[i]:
                    # Exponential clocks order candidates with inverse-wait weights.
                    candidates.append([rng.expovariate(1 / wait), i, j])
        for _, i, j in sorted(candidates):
            if len(destinations[i]) < 3 and origins_per_visit[j] < 3:
                destinations[i].append(j)
                origins_per_visit[j] += 1
                links += 1
                if links == target:
                    break

    transfers = [[0] * count for _ in arrivals]
    for i, row in enumerate(destinations):
        for j in row:
            transfers[i][j] = rng.randint(1, 30)
    arriving = [loads[i][0] - sum(row) for i, row in enumerate(transfers)]
    departing = [loads[j][1] - sum(col) for j, col in enumerate(zip(*transfers))]
    return loads, transfers, arriving, departing


def generate_data(seed: int, profile: dict) -> dict:
    rng = random.Random(seed)
    count = int(profile['num_flights'])
    spare = int(profile['spare_gates'])
    bank_count = min(6, 2 * (count // 2))
    gate_count = max(2, (count + bank_count - 1) // bank_count) + spare
    banks, arrivals, departures, witness = _schedule(rng, count, bank_count, gate_count)
    terminal, baggage, check_in, walks = _terminal(rng, gate_count)
    loads, transfers, arriving, departing = _bookings(rng, banks, arrivals, departures)
    return {
        'flights': [f'F{i}' for i in range(count)], 'gates': [f'G{a}' for a in range(gate_count)],
        'arrival_times': arrivals, 'departure_times': departures,
        'buffer_time': max(terminal['clearance_durations']), 'terminal': terminal,
        'gate_to_baggage_times': baggage, 'check_in_to_gate_times': check_in, 'gate_to_gate_times': walks,
        'flight_loads': loads, 'transfer_passengers': transfers,
        'arriving_passengers': arriving, 'departing_passengers': departing,
        'feasibility_witness': witness,
    }


def build_model(data: dict) -> Model:
    flights = range(len(data['flights']))
    gates = range(len(data['gates']))
    model = Model('FlightGate')
    x = [[model.addVar(name=_name(i, a), vtype='B', lb=0, ub=1) for a in gates] for i in flights]
    transfers = data['transfer_passengers']
    walks = data['gate_to_gate_times']
    local_cost = [[data['arriving_passengers'][i] * data['gate_to_baggage_times'][a]
                   + data['departing_passengers'][i] * data['check_in_to_gate_times'][a]
                   for a in gates] for i in flights]
    longest = [max(row) for row in walks]
    shortest = [min(row) for row in walks]
    upper = []
    lower = []
    for i in flights:
        outgoing = sum(transfers[i])
        upper.append(max(local_cost[i][a] + outgoing * longest[a] for a in gates))
        lower.append(min(local_cost[i][a] + outgoing * shortest[a] for a in gates))
    epsilon = 1 + max(map(sum, zip(*transfers))) * max(longest)
    lambda_one = max(upper) + epsilon
    lambda_not = max(upper[i] - lower[i] for i in flights) + epsilon

    local_time = quicksum(local_cost[i][a] * x[i][a] for i in flights for a in gates)
    transfer_time = quicksum(group * walks[a][b] * x[i][a] * x[j][b]
                             for i in flights for j, group in enumerate(transfers[i]) if group
                             for a in gates for b in gates)
    # Expand each assignment square, retaining its constant and diagonal terms.
    diagonal = quicksum(v * v - 2 * v for row in x for v in row)
    gate_pairs = quicksum(row[a] * row[b] for row in x for b in gates for a in range(b))
    assignment_penalty = len(x) + diagonal + 2 * gate_pairs
    arrivals = data['arrival_times']
    departures = data['departure_times']
    buffer = data['buffer_time']
    conflict_penalty = quicksum(x[i][a] * x[j][a] for i in flights for j in flights
                                if arrivals[i] < arrivals[j] < departures[i] + buffer for a in gates)
    objective = local_time + transfer_time + lambda_one * assignment_penalty + lambda_not * conflict_penalty
    set_nonlinear_objective(model, objective, 'minimize')
    return model


def solution_from_model(data, values) -> dict:
    matrix = [[int(round(values[_name(i, a)])) for a in range(len(data['gates']))]
              for i in range(len(data['flights']))]
    return {'flight_gate_assignment': matrix}


def model_from_solution(data, solution) -> dict:
    matrix = solution['flight_gate_assignment']
    return {_name(i, a): matrix[i][a] for i in range(len(data['flights']))
            for a in range(len(data['gates']))}
