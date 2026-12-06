import math
import random
from pyscipopt import Model, quicksum
from pyscipopt.recipes.nonlinear import set_nonlinear_objective


parameter_schema = [
    {'name': 'junctions', 'type': 'integer', 'default': 16, 'minimum': 4, 'maximum': 144, 'role': 'size'},
    {'name': 'additional_cycles', 'type': 'integer', 'default': 3, 'minimum': 0, 'maximum': 30, 'role': 'size'},
    {'name': 'scenario', 'type': 'integer', 'default': 4, 'minimum': 1, 'maximum': 5, 'role': 'difficulty'},
    {'name': 'perfect_forecast', 'type': 'boolean', 'default': True, 'minimum': False, 'maximum': True, 'role': 'data'},
    {'name': 'sensitivity', 'type': 'boolean', 'default': False, 'minimum': False, 'maximum': True, 'role': 'data'},
    {'name': 'allow_all_red_slack', 'type': 'boolean', 'default': False, 'minimum': False, 'maximum': True, 'role': 'other'}
]

DATA_FIELDS = {
    'num_junctions': 'Number of signalized junctions, indexed by j from zero.',
    'num_links': 'Number of directed approaches, indexed by z or w from zero.',
    'horizon_cycles': 'Number K of control cycles, with K+1 queue states.',
    'links': 'links[z] gives the upstream node and downstream junction in travel order. IDs starting at num_junctions denote external nodes.',
    'stages_by_junction': 'stages_by_junction[j] lists local stage IDs in order, horizontal 0 and vertical 1.',
    'right_of_way_stages': 'right_of_way_stages[z] lists the local stages serving link z at its downstream junction.',
    'cycle_seconds': 'Common signal cycle and control interval in seconds.',
    'lost_seconds': 'lost_seconds[j] is the fixed unavailable time in seconds per cycle at junction j.',
    'allow_all_red_slack': 'True permits extra all-red time within each cycle. False requires full allocation of the available green time.',
    'minimum_green_seconds': 'minimum_green_seconds[j][i] is the minimum green of stage i at junction j in seconds.',
    'saturation_flows': 'saturation_flows[k][z] is discharge in vehicles per second of effective green for link z in cycle k.',
    'turning_rates': 'turning_rates[k][w][str(z)] is the controller fraction of discharge from w directed to z in cycle k. Omitted movements have zero fraction.',
    'exit_rates': 'exit_rates[z] is the fraction of routed inflow exiting within link z before external demand enters.',
    'storage_capacities': 'storage_capacities[z] is the maximum vehicle count on link z.',
    'initial_queues': 'initial_queues[z] is the vehicle count on link z at the beginning of the selected update cycle.',
    'demand_flows': 'demand_flows[k][z] is predicted external demand in vehicles per second in horizon cycle k on link z.',
    'network_geometry': 'coordinates[node] gives integer east and north grid coordinates, length_metres[z] gives road length in metres, and lanes[z] gives the lane count.',
    'scenario_data': 'scenario is the demand case ID, perfect_forecast and sensitivity are controller flags, update_cycle is zero-based, nominal_cycles and clearance_tail_cycles are durations in cycles, true_turning_rates and perturbed_turning_rates are movement fractions [w][str(z)], true_straight_shares and perturbed_straight_shares are fractions [w] including outward movements, relative_intensity[z] is in background demand units, peak_scale is in vehicles/s per unit, feeder_link and receiving_link are link IDs, shape[t] is a dimensionless multiplier, actual_demand_flows[t][z] is in vehicles/s over the full simulation, lost_seconds[j] and minimum_green_seconds[j][i] are in seconds. Scenario 4 reference gives starting_queues[z] in vehicles at cycle zero, blocked_peak_cycles in cycles, clearance_cycle as the first empty cycle boundary after the demand ends, and vehicles_at_nominal_end and final_vehicles as total vehicles on links and waiting for admission.'
}

SOLUTION_FIELDS = {
    'stage_green_seconds': 'Stage green time in seconds by [cycle][junction][local stage]. The first cycle gives the plan to apply.',
    'link_green_seconds': 'Effective link green time in seconds by [cycle][link].',
    'link_queues': 'Vehicle count by [state time][link], including the initial and terminal states.'
}


def _grid(n, rng):
    width = math.ceil(math.sqrt(n))
    height = (n + width - 1) // width
    middle = height // 2
    feeder = 4 * (width - 1) + 1
    coords = [[j % width, j // width] for j in range(n)]
    nodes = {f'{x}_{y}': j for j, (x, y) in enumerate(coords)}
    east = [rng.randint(100, 210) for _ in range(width + 1)]
    north = [rng.randint(100, 210) for _ in range(height + 1)]
    links, lengths, lanes, onward = [], [], [], []
    for j in range(n):
        x, y = coords[j]
        for direction, (dx, dy) in enumerate([[1, 0], [-1, 0], [0, 1], [0, -1]]):
            a, b = x - dx, y - dy
            key = f'{a}_{b}'
            if key not in nodes:
                nodes[key] = len(coords)
                coords.append([a, b])
            z = len(links)
            links.append([nodes[key], j])
            lengths.append(east[1 + min(a, x)] if dx else north[1 + min(b, y)])
            lanes.append(2 if z == feeder or (dx and y == middle) else 1)
            neighbor = nodes.get(f'{x + dx}_{y + dy}', n)
            onward.append(4 * neighbor + direction if neighbor < n else None)
    return links, {'coordinates': coords, 'length_metres': lengths, 'lanes': lanes}, onward, middle, feeder


def _perturb(shares, onward, rng):
    shifted = []
    for w, p in enumerate(shares):
        sign = rng.choice([-1, 1])
        straight_inside = onward[w] is not None
        turn_inside = onward[w ^ 2] is not None
        if straight_inside != turn_inside:
            base = p if straight_inside else 1 - p
            relative = sign * 0.4
            if 1.4 * base >= 1:
                relative = -0.39 if sign < 0 else -0.41
            movement = base * (1 + relative)
            shifted.append(movement if straight_inside else 1 - movement)
        else:
            # This transfer equalizes the two absolute errors from a 40% relative change.
            shifted.append(p + sign * 0.8 * p * (1 - p))
    return shifted


def _turn_table(shares, onward):
    rows = []
    for w, p in enumerate(shares):
        row = {}
        for z, fraction in [[onward[w], p], [onward[w ^ 2], 1 - p]]:
            if z is not None:
                row[str(z)] = fraction
        rows.append(row)
    return rows


def _throughflow(arrivals, turns, exits, order):
    flow = arrivals.copy()
    for w in order:
        for dest, fraction in turns[w].items():
            z = int(dest)
            flow[z] += (1 - exits[z]) * fraction * flow[w]
    return flow


def _background_scale(reserved, background, tables, exits, order, saturation, cycle, lost, minima):
    limit = math.inf
    for turns in tables:
        fixed = _throughflow(reserved, turns, exits, order)
        extra = _throughflow(background, turns, exits, order)
        for j, minimum in enumerate(minima):
            candidates = []
            for i, lower in enumerate(minimum):
                lines = [[lower, 0.0]]
                for z in range(4*j + 2*i, 4*j + 2*i + 2):
                    lines.append([cycle * fixed[z] / saturation[z], cycle * extra[z] / saturation[z]])
                candidates.append(lines)
            for a, b in candidates[0]:
                for c, d in candidates[1]:
                    if b + d > 0:
                        limit = min(limit, (cycle - lost[j] - a - c) / (b + d))
    return limit


def _corridor(links, n, flow, turns):
    z = max((z for z, (u, _) in enumerate(links) if u < n), key=lambda z: flow[z])
    corridor = {z}
    while links[z][0] < n:
        first = 4 * links[z][0]
        upstream = [w for w in range(first, first + 4) if str(z) in turns[w]]
        z = max(upstream, key=lambda w: flow[w] * turns[w][str(z)])
        corridor.add(z)
    return corridor


def _active_shape(scenario, rng):
    plateau = [1.0] * 20
    if scenario == 5:
        for band in range(10):
            level = rng.uniform(0.30, 0.50) if band % 2 else rng.uniform(0.85, 1.0)
            plateau[2*band:2*band + 2] = [level, level]
    return [0.25, 0.5, 0.75] + plateau + [0.75, 0.5, 0.25]


def _clearance_tail(start_bound, peak, shape, turns, exits, order, links, caps, saturation, minima, cycle):
    """Bound physical clearance for any sequence of admissible stage plans in the five-second simulator."""
    total_seconds = cycle * sum(shape)
    arrivals = [total_seconds * rate for rate in peak]
    visits = _throughflow([x + a for x, a in zip(start_bound, arrivals)], turns, exits, order)
    service = [5 * saturation[z] * minima[j][(z % 4) // 2] / cycle for z, (_, j) in enumerate(links)]
    largest_minimum = max(service)
    depth = [1] * len(links)
    work = [0.0, 0.0]
    for w in order:
        for dest in turns[w]:
            z = int(dest)
            depth[z] = max(depth[z], depth[w] + 1)
        # The two directional streams have disjoint links and receiving spaces.
        work[w % 2] += visits[w] / service[w] + arrivals[w] / (caps[w] - largest_minimum)
    # A step with a binding service limit spends one unit of discharge work.
    # A binding receiving share fills at least 15% of a link, also spending a unit.
    # A chain of blocked links ends at a serviceable congested link in this DAG.
    # In a step spending less than a unit, all link contents advance, and all
    # waiting traffic enters: a partial admission alone would spend a unit.
    # Thus at most one admission plus a longest route can consist of such steps.
    steps = math.ceil(max(work)) + max(depth) + 2
    return max(40 - len(shape), (steps + cycle // 5 - 1) // (cycle // 5))


def _reference(start, actual, active_cycles, update, turns, exits, caps, saturation, links, lost, cycle, feeder, receiver):
    counts = start.copy()
    waiting = [0.0] * len(links)
    service = [5 * saturation[z] * (cycle - lost[j]) / (2 * cycle) for z, (_, j) in enumerate(links)]
    moves = [[[int(d), (1 - exits[int(d)]) * p] for d, p in row.items()] for row in turns]
    blocked_cycles = 0
    nominal_residual = 0.0
    snapshot = counts.copy()
    for t, demand in enumerate(actual):
        if t == update:
            snapshot = counts.copy()
        blocked = False
        for _ in range(cycle // 5):
            if counts[receiver] >= 0.85 * caps[receiver] and counts[feeder] > 0:
                blocked = True
            send = [0.0 if any(counts[z] >= 0.85 * caps[z] for z, _ in row) else min(counts[w], service[w]) for w, row in enumerate(moves)]
            offered = [0.0] * len(links)
            for w, row in enumerate(moves):
                for z, fraction in row:
                    offered[z] += fraction * send[w]
            shares = [min(1.0, max(0.0, cap - x) / a) if a > 0 else 1.0 for cap, x, a in zip(caps, counts, offered)]
            out = [amount * min([1.0] + [shares[z] for z, _ in moves[w]]) for w, amount in enumerate(send)]
            next_counts = [x - amount for x, amount in zip(counts, out)]
            for w, row in enumerate(moves):
                for z, fraction in row:
                    next_counts[z] += fraction * out[w]
            for z, cap in enumerate(caps):
                waiting[z] += 5 * demand[z]
                admitted = min(waiting[z], max(0.0, cap - next_counts[z]))
                waiting[z] -= admitted
                counts[z] = min(cap, next_counts[z] + admitted)
        if 3 <= t < 23 and blocked:
            blocked_cycles += 1
        residual = sum(counts) + sum(waiting)
        if t + 1 == 40:
            nominal_residual = residual
        if t + 1 >= active_cycles and residual == 0:
            break
    return snapshot, {'starting_queues': start, 'blocked_peak_cycles': blocked_cycles, 'clearance_cycle': t + 1,
                      'vehicles_at_nominal_end': nominal_residual, 'final_vehicles': residual}


def generate_data(seed: int, profile: dict) -> dict:
    rng = random.Random(seed)
    n = int(profile['junctions'])
    K = 10 + int(profile['additional_cycles'])
    scenario = int(profile['scenario'])
    perfect = bool(profile['perfect_forecast'])
    sensitivity = bool(profile['sensitivity'])
    slack = bool(profile['allow_all_red_slack'])
    cycle = 90
    links, geometry, onward, middle, feeder = _grid(n, rng)
    receiver = onward[feeder]
    Z = len(links)
    coords, lanes = geometry['coordinates'], geometry['lanes']
    caps = [length * count // 7 for length, count in zip(geometry['length_metres'], lanes)]
    saturation = [0.5 * count for count in lanes]
    stages = [[0, 1] for _ in range(n)]
    rights = [[(z % 4) // 2] for z in range(Z)]
    lost = [rng.randint(6, 10) for _ in stages]
    minima = [[rng.randint(5, 9) for _ in local] for local in stages]
    straight = [rng.uniform(0.72, 0.78) if z == feeder else rng.uniform(0.45, 0.60) for z in range(Z)]
    shifted = _perturb(straight, onward, rng)
    true_turns = _turn_table(straight, onward)
    perturbed = _turn_table(shifted, onward)
    controller = perturbed if sensitivity else true_turns
    exits = [rng.uniform(0.03, 0.12) for _ in links]
    intensity = []
    for z, (u, j) in enumerate(links):
        if u >= n:
            arterial = coords[j][1] == middle and z % 4 < 2
            intensity.append(rng.uniform(0.7, 1.3) * lanes[z] * (2 if arterial else 1))
        elif coords[j][1] == middle:
            intensity.append(rng.uniform(0.1, 0.2) * lanes[z])
        else:
            intensity.append(0.0)
    order = sorted(range(Z), key=lambda z: (1 if z % 2 == 0 else -1) * sum(coords[links[z][1]]))
    reserved = [0.0] * Z
    equal_service = saturation[receiver] * (cycle - lost[links[receiver][1]]) / (2 * cycle)
    retained = true_turns[feeder][str(receiver)] * (1 - exits[receiver])
    reserved[feeder] = 1.20 * equal_service / retained
    background = [a * (1.0 if links[z][0] >= n else 0.5) for z, a in enumerate(intensity)]
    background[feeder] = 0.0
    scale = _background_scale(reserved, background, [true_turns, perturbed], exits, order, saturation, cycle, lost, minima)
    origin_factor = [0.30, 0.375, 0.5625, 1.0, 1.0][scenario - 1]
    peak = [(reserved[z] + scale * a) * (origin_factor if links[z][0] >= n else 1.0) for z, a in enumerate(background)]
    update = rng.randint(2, 12)
    corridor = _corridor(links, n, _throughflow(peak, true_turns, exits, order), true_turns)
    corridor.update([feeder, receiver])
    initial = []
    for z, cap in enumerate(caps):
        if scenario <= 2:
            share = rng.uniform(0.05, 0.20)
        elif scenario == 4 and z == receiver:
            share = rng.uniform(0.87, 0.90)
        elif scenario >= 4 and z in corridor:
            share = rng.uniform(0.75, 0.90)
        else:
            share = rng.uniform(0.20, 0.45)
        initial.append(cap * share)
    shape = _active_shape(scenario, rng)
    active_cycles = len(shape)
    tail = _clearance_tail(initial if scenario == 4 else caps, peak, shape, true_turns, exits, order, links, caps, saturation, minima, cycle)
    actual = [[level * rate for rate in peak] for level in shape]
    zero = [0] * Z
    actual.extend([zero] * tail)
    shape.extend([0] * tail)
    forecast = [actual[t].copy() if perfect and t < len(actual) else zero.copy() for t in range(update, update + K)]
    case = {'scenario': scenario, 'perfect_forecast': perfect, 'sensitivity': sensitivity, 'update_cycle': update,
            'nominal_cycles': 40, 'clearance_tail_cycles': tail, 'true_turning_rates': true_turns,
            'perturbed_turning_rates': perturbed, 'true_straight_shares': straight, 'perturbed_straight_shares': shifted,
            'relative_intensity': intensity, 'peak_scale': scale, 'feeder_link': feeder, 'receiving_link': receiver,
            'shape': shape, 'actual_demand_flows': actual, 'lost_seconds': lost, 'minimum_green_seconds': minima}
    if scenario == 4:
        initial, case['reference'] = _reference(initial, actual, active_cycles, update, true_turns, exits, caps, saturation, links, lost, cycle, feeder, receiver)
    data = {'num_junctions': n, 'num_links': Z, 'horizon_cycles': K, 'links': links, 'stages_by_junction': stages,
            'right_of_way_stages': rights, 'cycle_seconds': cycle, 'lost_seconds': lost, 'allow_all_red_slack': slack,
            'minimum_green_seconds': minima, 'saturation_flows': [saturation.copy() for _ in range(K)],
            'turning_rates': [controller for _ in range(K)], 'exit_rates': exits, 'storage_capacities': caps,
            'initial_queues': initial, 'demand_flows': forecast, 'network_geometry': geometry, 'scenario_data': case}
    stage_plan, link_plan = [], []
    for k, demand in enumerate(forecast):
        flow = _throughflow(demand, data['turning_rates'][k], exits, order)
        greens = [cycle * b / s for b, s in zip(flow, data['saturation_flows'][k])]
        link_plan.append(greens)
        allocation = []
        for j in range(n):
            required = [max(minima[j][i], greens[4*j + 2*i], greens[4*j + 2*i + 1]) for i in stages[j]]
            spare = cycle - lost[j] - sum(required)
            allocation.append([r + spare / 2 for r in required])
        stage_plan.append(allocation)
    witness = {'stage_green_seconds': stage_plan, 'link_green_seconds': link_plan, 'link_queues': [initial.copy() for _ in range(K + 1)]}
    data['feasibility_witness'] = model_from_solution(data, witness)
    return data


def build_model(data: dict) -> Model:
    model = Model('SignalControl')
    K = data['horizon_cycles']
    links = data['links']
    stages = data['stages_by_junction']
    caps = data['storage_capacities']
    cycle = data['cycle_seconds']
    budgets = [cycle - lost for lost in data['lost_seconds']]
    x = [[model.addVar(name=f'x_{h}_{z}', vtype='C', lb=0, ub=cap) for z, cap in enumerate(caps)] for h in range(K + 1)]
    for z, count in enumerate(data['initial_queues']):
        model.addCons(x[0][z] == count, name=f'initial_{z}')
    for k in range(K):
        g = []
        for j, local in enumerate(stages):
            greens = [model.addVar(name=f'g_{k}_{j}_{i}', vtype='C', lb=data['minimum_green_seconds'][j][i], ub=budgets[j]) for i in local]
            g.append(greens)
            if greens:
                total = quicksum(greens)
                row = total <= budgets[j] if data['allow_all_red_slack'] else total == budgets[j]
                model.addCons(row, name=f'budget_{k}_{j}')
        G = [model.addVar(name=f'G_{k}_{z}', vtype='C', lb=0, ub=budgets[j]) for z, (_, j) in enumerate(links)]
        discharge = [s * green for s, green in zip(data['saturation_flows'][k], G)]
        incoming = [[] for _ in links]
        for w, movements in enumerate(data['turning_rates'][k]):
            for destination, fraction in movements.items():
                z = int(destination)
                if links[w][1] == links[z][0]:
                    incoming[z].append(fraction * discharge[w])
        for z, (_, j) in enumerate(links):
            offered = [g[j][i] for i in data['right_of_way_stages'][z]]
            model.addCons(G[z] <= (quicksum(offered) if offered else 0), name=f'availability_{k}_{z}')
            change = cycle * data['demand_flows'][k][z] - discharge[z]
            if incoming[z]:
                change = change + (1 - data['exit_rates'][z]) * quicksum(incoming[z])
            model.addCons(x[k + 1][z] == x[k][z] + change, name=f'balance_{k}_{z}')
    cost = quicksum((0.5 / caps[z]) * count * count for state in x for z, count in enumerate(state))
    set_nonlinear_objective(model, cost, 'minimize')
    return model


def solution_from_model(data, values) -> dict:
    K = data['horizon_cycles']
    links = range(data['num_links'])
    stages = data['stages_by_junction']
    return {
        'stage_green_seconds': [[[float(values[f'g_{k}_{j}_{i}']) for i in local] for j, local in enumerate(stages)] for k in range(K)],
        'link_green_seconds': [[float(values[f'G_{k}_{z}']) for z in links] for k in range(K)],
        'link_queues': [[float(values[f'x_{h}_{z}']) for z in links] for h in range(K + 1)]
    }


def model_from_solution(data, solution) -> dict:
    values = {}
    for k in range(data['horizon_cycles']):
        for j, local in enumerate(data['stages_by_junction']):
            for i in local:
                values[f'g_{k}_{j}_{i}'] = solution['stage_green_seconds'][k][j][i]
        for z in range(data['num_links']):
            values[f'G_{k}_{z}'] = solution['link_green_seconds'][k][z]
    for h in range(data['horizon_cycles'] + 1):
        for z in range(data['num_links']):
            values[f'x_{h}_{z}'] = solution['link_queues'][h][z]
    return values
