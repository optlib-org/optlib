import math
import random
import pyscipopt


parameter_schema = [
    {'name': 'aircraft', 'type': 'integer', 'default': 24, 'minimum': 4, 'maximum': 192, 'role': 'size', 'description': 'Number of aircraft, each operating 18 scheduled legs.'},
    {'name': 'pairings_per_leg', 'type': 'integer', 'default': 14, 'minimum': 2, 'maximum': 16, 'role': 'difficulty', 'description': 'Distinct additional pairings sampled per anchor leg before pooling.'}
]

DATA_FIELDS = {
    'airports': 'Airport identifiers in airport-index order, with the hub first and regional spokes following.',
    'crew_bases': 'Airport identifiers of permitted crew bases, in base-index order.',
    'flights': 'Records in flight-ID order. departure_airport and arrival_airport are airport identifiers, departure_minute and arrival_minute are integer minutes from a common midnight, and aircraft is the operating aircraft ID.',
    'duties': 'For each duty ID, a nonempty list of flight IDs in operating order.',
    'pairings': 'For each pairing ID, a nonempty list of duty IDs in chronological order.',
    'pairing_costs': 'Total crew cost in integer monetary units for each pairing in pairing-ID order.',
    'min_connection_minutes': 'Minimum minutes from arrival to the next departure within a duty.',
    'max_landings_per_duty': 'Maximum number of landings in one duty, counting one per operated leg.',
    'max_flying_minutes_per_duty': 'Maximum total scheduled flight duration in minutes in one duty.',
    'max_flights_per_duty': 'Maximum number of operated legs in one duty.',
    'max_duty_span_minutes': 'Maximum minutes from first departure to final arrival in one duty.',
    'min_rest_minutes': 'Minimum minutes from the end of one duty to the start of the next in a pairing.',
    'max_days_per_pairing': 'Maximum inclusive count of calendar days from first departure through final arrival.',
    'max_duties_per_pairing': 'Maximum number of duties in one crew pairing.'
}

SOLUTION_FIELDS = {
    'pairing_selected': 'Binary values in pairing-ID order, equal to 1 when an anonymous crew operates the pairing.'
}


def _timetable(rng, n, data):
    flights = data['flights']
    spoke_count = len(data['airports']) - 1
    groups = []
    for bank in range(9):
        start = 1440 * (bank // 3) + 360 + 200 * (bank % 3)
        order = list(range(n))
        rng.shuffle(order)
        station = [0] * n
        for rank, aircraft in enumerate(order):
            station[aircraft] = 1 + rank % spoke_count
        by_station = [[] for _ in data['airports']]
        for aircraft, spoke in enumerate(station):
            by_station[spoke].append(len(flights))
            block = 42 + (spoke - 1) % 19
            outbound = start + rng.randint(0, 8)
            inbound = start + rng.randint(96, 103)
            for origin, destination, departure in [(0, spoke, outbound), (spoke, 0, inbound)]:
                flights.append({'departure_airport': origin, 'arrival_airport': destination,
                               'departure_minute': departure, 'arrival_minute': departure + block + rng.randint(-3, 3),
                               'aircraft': aircraft})
        groups.append(by_station)
    return groups


def _raw_cents(data, blocks):
    if not blocks or len(blocks) > data['max_duties_per_pairing'] or any(not duty for duty in blocks):
        return None
    legs = [f for duty in blocks for f in duty]
    if len(legs) > 8 or len(set(legs)) != len(legs):
        return None
    flights = data['flights']
    first, last = flights[legs[0]], flights[legs[-1]]
    base = first['departure_airport']
    if base not in data['crew_bases'] or last['arrival_airport'] != base:
        return None
    days = 1 + last['arrival_minute'] // 1440 - first['departure_minute'] // 1440
    if days > data['max_days_per_pairing']:
        return None
    credit = 0
    hotels = 0
    previous = None
    for duty in blocks:
        if len(duty) > data['max_landings_per_duty'] or len(duty) > data['max_flights_per_duty']:
            return None
        flying = 0
        for position, f in enumerate(duty):
            leg = flights[f]
            duration = leg['arrival_minute'] - leg['departure_minute']
            if duration <= 0:
                return None
            if previous is not None:
                minimum = data['min_rest_minutes'] if position == 0 else data['min_connection_minutes']
                if previous['arrival_airport'] != leg['departure_airport'] or leg['departure_minute'] - previous['arrival_minute'] < minimum:
                    return None
                if position == 0 and leg['departure_airport'] != base:
                    hotels += 1
            previous = leg
            flying += duration
        span = flights[duty[-1]]['arrival_minute'] - flights[duty[0]]['departure_minute']
        if flying > data['max_flying_minutes_per_duty'] or span > data['max_duty_span_minutes']:
            return None
        credit += max(16500, 100 * flying, 60 * span)
    away = last['arrival_minute'] - first['departure_minute']
    return 6500 + max(credit, 15 * away) + 4 * away + 11000 * hotels


def _pick(rng, flights, endpoint, candidates, forward):
    leg = flights[endpoint]
    if forward:
        waits = [flights[f]['departure_minute'] - leg['arrival_minute'] for f in candidates]
    else:
        waits = [leg['departure_minute'] - flights[f]['arrival_minute'] for f in candidates]
    return rng.choices(candidates, weights=[1.0 / (30 + wait) for wait in waits], k=1)[0]


def _mate(rng, flights, groups, n, f, allow_overnight):
    bank = f // (2 * n)
    outbound = f % 2 == 0
    spoke = flights[f]['arrival_airport' if outbound else 'departure_airport']
    banks = [bank]
    if allow_overnight:
        if outbound and bank % 3 == 2 and bank < 8:
            banks.append(bank + 1)
        if not outbound and bank % 3 == 0 and bank > 0:
            banks.append(bank - 1)
    candidates = [out + int(outbound) for b in banks for out in groups[b][spoke]]
    return _pick(rng, flights, f, candidates, outbound)


def _proposal(rng, flights, groups, n, anchor):
    mate = _mate(rng, flights, groups, n, anchor, False)
    legs = [anchor, mate] if anchor % 2 == 0 else [mate, anchor]
    for _ in range(rng.randrange(4)):
        first = legs[0] // (2 * n)
        last = legs[-1] // (2 * n)
        if first == 0 and last == 8:
            break
        forward = last < 8 and (first == 0 or rng.randrange(2) == 0)
        if forward:
            banks = [last + 1]
            if last < 6 and last % 3 != 2:
                banks.append(3 * (last // 3 + 1))
            endpoint = legs[-1]
        else:
            banks = [first - 1]
            if first >= 3 and first % 3 != 0:
                banks.append(3 * (first // 3) - 1)
            endpoint = legs[0]
        candidates = [2 * (b * n + a) + int(not forward) for b in banks for a in range(n)]
        join = _pick(rng, flights, endpoint, candidates, forward)
        mate = _mate(rng, flights, groups, n, join, True)
        if forward:
            legs.extend([join, mate])
        else:
            legs = [mate, join] + legs
    blocks = []
    day = -1
    for f in legs:
        departure_day = flights[f]['departure_minute'] // 1440
        if departure_day != day:
            blocks.append([])
            day = departure_day
        blocks[-1].append(f)
    return blocks


def generate_data(seed: int, profile: dict) -> dict:
    rng = random.Random(seed)
    n = int(profile['aircraft'])
    k = int(profile['pairings_per_leg'])
    data = {'airports': list(range(1 + n // 3)), 'crew_bases': [0], 'flights': [],
            'duties': [], 'pairings': [], 'pairing_costs': [], 'min_connection_minutes': 20,
            'max_landings_per_duty': 6, 'max_flying_minutes_per_duty': 380,
            'max_flights_per_duty': 6, 'max_duty_span_minutes': 600, 'min_rest_minutes': 600,
            'max_days_per_pairing': 3, 'max_duties_per_pairing': 3}
    flights = data['flights']
    groups = _timetable(rng, n, data)
    duty_ids = {}
    pairing_ids = {}
    raw = []

    def register(blocks):
        cost = _raw_cents(data, blocks)
        if cost is None:
            return None
        pairing = []
        for duty in blocks:
            key = str(duty)
            if key not in duty_ids:
                duty_ids[key] = len(data['duties'])
                data['duties'].append(duty)
            pairing.append(duty_ids[key])
        key = str(pairing)
        if key not in pairing_ids:
            pairing_ids[key] = len(data['pairings'])
            data['pairings'].append(pairing)
            raw.append(cost)
        return pairing_ids[key]

    planted = set()
    for out in range(0, len(flights), 2):
        p = register([[out, out + 1]])
        if p is None:
            raise ValueError('Illegal aircraft round trip')
        planted.add(p)
        if (out // (2 * n)) % 3 == 0:
            later = out + 2 * n
            if register([[out, out + 1, later, later + 1]]) is None:
                raise ValueError('Illegal combined aircraft trips')
    reserved = len(data['pairings'])
    for anchor in range(len(flights)):
        credited = set()
        for _ in range(4 * k):
            p = register(_proposal(rng, flights, groups, n, anchor))
            if p is not None and p >= reserved:
                credited.add(p)
            if len(credited) == k:
                break
        if len(credited) < k:
            day = anchor // (6 * n)
            adjacent = day + 1 if day < 2 else day - 1
            own = anchor - anchor % 2
            for code in rng.sample(range(6 * n), 6 * n):
                out = 6 * n * adjacent + 2 * (code // 2)
                group = groups[out // (2 * n)][flights[out]['arrival_airport']]
                back = group[(group.index(out) + code % 2) % len(group)] + 1
                blocks = [[own, own + 1], [out, back]]
                if adjacent < day:
                    blocks.reverse()
                p = register(blocks)
                if p is None:
                    raise ValueError('Illegal adjacent-day pairing')
                credited.add(p)
                if len(credited) == k:
                    break
        if len(credited) != k:
            raise ValueError('Incomplete anchor pool')

    ordered = sorted(raw)
    targets = [(5, 240), (25, 408), (50, 490), (75, 648), (95, 975)]
    log_ratios = []
    for percent, target in targets:
        rank = (percent * len(ordered) + 99) // 100
        log_ratios.append(math.log(target / ordered[rank - 1]))
    scale = math.exp(sum(log_ratios) / len(log_ratios))
    data['pairing_costs'] = [round(cost * scale) for cost in raw]
    data['feasibility_witness'] = {f'x_{p}': int(p in planted) for p in range(len(raw))}
    return data


def build_model(data: dict) -> pyscipopt.Model:
    model = pyscipopt.Model('CrewPairing')
    rows = [[] for _ in data['flights']]
    x = []
    for p, pairing in enumerate(data['pairings']):
        var = model.addVar(name=f'x_{p}', vtype='B', lb=0, ub=1)
        x.append(var)
        for duty in pairing:
            for f in data['duties'][duty]:
                rows[f].append(var)
    for f, terms in enumerate(rows):
        if terms:
            model.addCons(pyscipopt.quicksum(terms) == 1, name=f'cover_{f}')
        else:
            raise ValueError('Generated pool has an uncovered leg')
    model.setObjective(pyscipopt.quicksum(cost * var for cost, var in zip(data['pairing_costs'], x)), 'minimize')
    return model


def solution_from_model(data, values) -> dict:
    return {'pairing_selected': [round(values[f'x_{p}']) for p in range(len(data['pairings']))]}


def model_from_solution(data, solution) -> dict:
    return {f'x_{p}': solution['pairing_selected'][p] for p in range(len(data['pairings']))}
