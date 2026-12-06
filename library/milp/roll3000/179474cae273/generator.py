import random
from pyscipopt import Model, quicksum

DATA_FIELDS = {
    'stations': 'station IDs (integers) in linear order along the line',
    'train_sequences': 'list of trip dicts; each has origin, destination, start_time, end_time, length (station-index difference), demand1, demand2, min_platform_length, next_trip index; times in minutes',
    'train_unit_types': 'list of dicts: length (carriages), seat1 (first class seats), seat2 (second class seats), fixed_cost (total fixed cost per unit)',
    'compositions': 'list of compositions; each composition is an ordered list of type indices',
    'trips': 'list of trip dicts; each has origin, destination, start_time, end_time, length, demand1, demand2, min_platform_length, next_trip index; times in minutes',
    'transition_pairs': 'list of [trip_idx, next_trip_idx] pairs indicating the cyclic next trip',
    'incompatible_transitions': 'list of [trip_idx, comp_idx_1, comp_idx_2]; transition from comp1 on trip t to comp2 on next_trip(t) is forbidden'
}

SOLUTION_FIELDS = {
    'trip_type_counts': 'x[t][j] integer number of train units of type j allocated to trip t',
    'composition_assignments': 'y[t][c] binary whether composition c is used on trip t',
    'station_flows': 'z[s][j] integer number of units of type j stored at station s at the start of the cycle',
    'total_fleet_counts': 'ytot[j] integer total number of units of type j used'
}


def _closed_walk_visits(num_trips, num_stations):
    T = num_trips
    S = num_stations
    if T % 2 == 0:
        K = min(S - 1, T // 2)
        visits = list(range(0, K + 1)) + list(range(K - 1, -1, -1))
        rem_edges = T - 2 * K
        for _ in range(rem_edges // 2):
            visits.extend([1, 0])
        return visits
    K = min(S - 1, (T - 1) // 2)
    visits = [0, 0]
    if K > 0:
        visits += list(range(1, K + 1)) + list(range(K - 1, -1, -1))
    rem_edges = T - 1 - 2 * K
    for _ in range(rem_edges // 2):
        visits.extend([1, 0])
    return visits


def generate_data(seed, profile):
    rng = random.Random(seed)
    num_trips = int(profile['num_trips'])
    num_stations = int(profile['num_stations'])
    num_types = int(profile['num_types'])
    max_units = int(profile['max_units_per_train'])

    stations = list(range(num_stations))

    types = []
    for i in range(num_types):
        L = 3 + i
        if i == 0:
            seat1 = 47
            seat2 = 238
        elif i == 1:
            seat1 = 59
            seat2 = 322
        else:
            seat1 = 47 + 12 * (L - 3)
            seat2 = 238 + 84 * (L - 3)
        types.append({
            'length': L,
            'seat1': seat1,
            'seat2': seat2,
            'fixed_cost': L
        })

    compositions = []
    def gen_comp(cur, total_len):
        if cur:
            compositions.append(cur.copy())
        for t in range(num_types):
            if total_len + types[t]['length'] <= max_units:
                gen_comp(cur + [t], total_len + types[t]['length'])
    gen_comp([], 0)

    candidates = [c for c in compositions if sum(types[t]['length'] for t in c) >= max(3, max_units // 2)]
    if not candidates:
        candidates = compositions

    min_cap1 = min(sum(types[t]['seat1'] for t in c) for c in candidates)
    min_cap2 = min(sum(types[t]['seat2'] for t in c) for c in candidates)

    planted_comp = rng.choice(candidates).copy()
    counts = [0] * num_types
    for t in planted_comp:
        counts[t] += 1

    visits = _closed_walk_visits(num_trips, num_stations)

    trips = []
    current_time = 0
    turnaround = 5
    for i in range(num_trips):
        o = visits[i]
        d = visits[i + 1]
        dur = 5 if o == d else 10
        start = current_time
        end = start + dur
        dem1 = rng.randint(0, min_cap1)
        dem2 = rng.randint(0, min_cap2)
        trips.append({
            'origin': o,
            'destination': d,
            'start_time': start,
            'end_time': end,
            'length': abs(o - d),
            'demand1': dem1,
            'demand2': dem2,
            'min_platform_length': max_units,
            'next_trip': (i + 1) % num_trips
        })
        current_time = end + turnaround

    def compatible(c1, c2):
        if c1 == c2:
            return True
        if len(c2) == len(c1) + 1 and c2[1:] == c1:
            return True
        if len(c1) == len(c2) + 1 and c1[:-1] == c2:
            return True
        return False

    C = len(compositions)
    incompatible = []
    for i in range(num_trips):
        for c1_idx in range(C):
            c1 = compositions[c1_idx]
            for c2_idx in range(C):
                c2 = compositions[c2_idx]
                if not compatible(c1, c2):
                    incompatible.append([i, c1_idx, c2_idx])

    transition_pairs = [[i, (i + 1) % num_trips] for i in range(num_trips)]

    witness = {}
    for j in range(num_types):
        witness['ytot_{}'.format(j)] = int(counts[j])
    for s in range(num_stations):
        for j in range(num_types):
            witness['z_{}_{}'.format(s, j)] = int(counts[j]) if s == visits[0] else 0
    for t in range(num_trips):
        for j in range(num_types):
            witness['x_{}_{}'.format(t, j)] = int(counts[j])
        for c_idx in range(C):
            witness['y_{}_{}'.format(t, c_idx)] = 1 if compositions[c_idx] == planted_comp else 0

    return {
        'stations': stations,
        'train_unit_types': types,
        'train_sequences': trips,
        'trips': trips,
        'compositions': compositions,
        'transition_pairs': transition_pairs,
        'incompatible_transitions': incompatible,
        'feasibility_witness': witness
    }


def build_model(data):
    model = Model("rolling_stock")

    stations = data["stations"]
    types = data["train_unit_types"]
    trips = data["train_sequences"]
    compositions = data["compositions"]
    incompatible = data["incompatible_transitions"]

    S = len(stations)
    J = len(types)
    T = len(trips)
    C = len(compositions)

    max_platform = max(trip["min_platform_length"] for trip in trips)
    ub_j = [max_platform // types[j]["length"] for j in range(J)]

    x = {}
    y = {}
    z = {}
    ytot = {}

    for t in range(T):
        for j in range(J):
            x[(t, j)] = model.addVar(name=f"x_{t}_{j}", vtype="I", lb=0, ub=ub_j[j])
        for c in range(C):
            y[(t, c)] = model.addVar(name=f"y_{t}_{c}", vtype="B")

    for s in range(S):
        for j in range(J):
            z[(s, j)] = model.addVar(name=f"z_{s}_{j}", vtype="I", lb=0, ub=None)

    for j in range(J):
        ytot[j] = model.addVar(name=f"ytot_{j}", vtype="I", lb=0, ub=None)

    for t in range(T):
        terms = [y[(t, c)] for c in range(C)]
        model.addCons(quicksum(terms) == 1, name=f"composition_selection_{t}")

    comp_count = [[0] * J for _ in range(C)]
    for c, comp in enumerate(compositions):
        for typ in comp:
            comp_count[c][typ] += 1

    for t in range(T):
        for j in range(J):
            terms = [comp_count[c][j] * y[(t, c)] for c in range(C)]
            model.addCons(x[(t, j)] == quicksum(terms), name=f"composition_link_{t}_{j}")

    for t in range(T):
        trip = trips[t]
        for cls in range(2):
            seat_key = "seat1" if cls == 0 else "seat2"
            demand_key = "demand1" if cls == 0 else "demand2"
            terms = [types[j][seat_key] * x[(t, j)] for j in range(J)]
            model.addCons(quicksum(terms) >= trip[demand_key], name=f"seat_cover_{t}_{cls}")

    for t in range(T):
        trip = trips[t]
        terms = [types[j]["length"] * x[(t, j)] for j in range(J)]
        model.addCons(quicksum(terms) <= trip["min_platform_length"], name=f"length_limit_{t}")

    for idx, (t, c1, c2) in enumerate(incompatible):
        next_t = trips[t]["next_trip"]
        model.addCons(y[(t, c1)] + y[(next_t, c2)] <= 1, name=f"transition_{t}_{c1}_{c2}")

    events_by_station = [[] for _ in range(S)]
    for t_idx, trip in enumerate(trips):
        events_by_station[trip["origin"]].append((trip["start_time"], 'D', t_idx))
        events_by_station[trip["destination"]].append((trip["end_time"], 'A', t_idx))
    for s in range(S):
        events_by_station[s].sort(key=lambda e: (e[0], 0 if e[1] == 'D' else 1))

    for s in range(S):
        events = events_by_station[s]
        if not events:
            continue
        for j in range(J):
            w_vars = []
            for k, (time, typ, t_idx) in enumerate(events):
                w_var = model.addVar(name=f"w_{s}_{j}_{k}", vtype="C", lb=0, ub=None)
                w_vars.append(w_var)
                if k == 0:
                    prev_expr = z[(s, j)]
                else:
                    prev_expr = w_vars[k - 1]
                if typ == 'D':
                    lhs = prev_expr - x[(t_idx, j)]
                else:
                    lhs = prev_expr + x[(t_idx, j)]
                model.addCons(lhs == w_var, name=f"flow_balance_{s}_{j}_{k}")
            model.addCons(w_vars[-1] == z[(s, j)], name=f"flow_balance_cycle_{s}_{j}")

    for j in range(J):
        terms = [z[(s, j)] for s in range(S)]
        model.addCons(ytot[j] == quicksum(terms), name=f"fleet_definition_{j}")

    objective_terms = [types[j]["fixed_cost"] * ytot[j] for j in range(J)]
    model.setObjective(quicksum(objective_terms), sense="minimize")

    return model


def solution_from_model(data, values):
    stations = data['stations']
    types = data['train_unit_types']
    trips = data['train_sequences']
    compositions = data['compositions']
    S = len(stations)
    J = len(types)
    T = len(trips)
    C = len(compositions)

    trip_counts = []
    comp_assign = []
    for t in range(T):
        trip_counts.append([int(round(values.get('x_{}_{}'.format(t, j), 0))) for j in range(J)])
        comp_assign.append([int(round(values.get('y_{}_{}'.format(t, c), 0))) for c in range(C)])

    station_flows = []
    for s in range(S):
        station_flows.append([int(round(values.get('z_{}_{}'.format(s, j), 0))) for j in range(J)])

    total_fleet = [int(round(values.get('ytot_{}'.format(j), 0))) for j in range(J)]

    return {
        'trip_type_counts': trip_counts,
        'composition_assignments': comp_assign,
        'station_flows': station_flows,
        'total_fleet_counts': total_fleet
    }


def model_from_solution(data, solution):
    stations = data['stations']
    trips = data['train_sequences']
    S = len(stations)
    J = len(data['train_unit_types'])
    T = len(trips)
    C = len(data['compositions'])

    trip_counts = solution.get('trip_type_counts', [[0] * J for _ in range(T)])
    comp_assign = solution.get('composition_assignments', [[0] * C for _ in range(T)])
    total_fleet = solution.get('total_fleet_counts', [0] * J)

    values = {}
    x_fixed = [[0] * J for _ in range(T)]

    for t in range(T):
        row = trip_counts[t] if t < len(trip_counts) else []
        comp_row = comp_assign[t] if t < len(comp_assign) else []
        for j in range(J):
            x_val = int(round(row[j])) if j < len(row) else 0
            x_fixed[t][j] = x_val
            values['x_{}_{}'.format(t, j)] = x_val
        for c in range(C):
            y_val = int(round(comp_row[c])) if c < len(comp_row) else 0
            values['y_{}_{}'.format(t, c)] = y_val

    for j in range(J):
        z_min = [0] * S
        for s in range(S):
            deltas = []
            for t_idx, trip in enumerate(trips):
                if trip["origin"] == s:
                    deltas.append((trip["start_time"], 0, t_idx, -x_fixed[t_idx][j]))
                if trip["destination"] == s:
                    deltas.append((trip["end_time"], 1, t_idx, x_fixed[t_idx][j]))
            deltas.sort(key=lambda e: (e[0], e[1]))
            cur = 0
            min_prefix = 0
            for _, _, _, delta in deltas:
                cur += delta
                if cur < min_prefix:
                    min_prefix = cur
            z_min[s] = max(0, -min_prefix)

        sum_z_min = sum(z_min)
        if j < len(total_fleet):
            ytot_j = int(total_fleet[j])
        else:
            ytot_j = sum_z_min
        if ytot_j < sum_z_min:
            ytot_j = sum_z_min

        extra = ytot_j - sum_z_min
        z_vals = z_min[:]
        for k in range(extra):
            z_vals[k % S] += 1

        for s in range(S):
            values['z_{}_{}'.format(s, j)] = int(z_vals[s])
        values['ytot_{}'.format(j)] = int(ytot_j)

    return values
