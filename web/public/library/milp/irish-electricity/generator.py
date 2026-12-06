import random
from pyscipopt import Model, quicksum

DATA_FIELDS = {
    'T': 'T: number of hourly periods in the planning horizon',
    'G': 'G: number of thermal generation units',
    'S': 'S: number of piecewise-linear fuel cost segments per unit (all units use the same S)',
    'Pmin': 'Pmin[g]: minimum stable generation of unit g (MW)',
    'Pmax': 'Pmax[g]: maximum capacity of unit g (MW)',
    'RU': 'RU[g]: ramp-up limit of unit g (MW/h); chosen equal to Pmin to make the planted flat dispatch feasible',
    'RD': 'RD[g]: ramp-down limit of unit g (MW/h); chosen equal to Pmin to make the planted flat dispatch feasible',
    'SU': 'SU[g]: startup ramp limit of unit g (MW/h); chosen equal to Pmin to make the planted flat dispatch feasible',
    'SD': 'SD[g]: shutdown ramp limit of unit g (MW/h); chosen equal to Pmin to make the planted flat dispatch feasible',
    'UT': 'UT[g]: minimum up time of unit g (hours); set to 1 in generated data',
    'DT': 'DT[g]: minimum down time of unit g (hours); set to 1 in generated data',
    'init_on': 'init_on[g]: binary initial commitment status of unit g before period 1 (1 if on, 0 if off)',
    'init_hours': 'init_hours[g]: signed integer; positive number of consecutive hours unit g has been on before period 1, negative number (absolute value) it has been off. Magnitude is at least 2, so with UT=DT=1 no early-period minimum up/down constraints are added.',
    'init_power': 'init_power[g]: power output (MW) of unit g in the hour immediately before period 1 (=0 if off, else equal to Pmin[g]); used as p_{g,0} in the first ramp constraints',
    'demand': 'demand[t]: total system demand at period t (MW), derived from the planted dispatch',
    'reserve_req': 'reserve_req[t]: spinning reserve requirement at period t (MW), set to half of the planted total available reserve',
    'no_load_cost': 'no_load_cost[g]: fixed operating cost (currency/hour) when unit g is committed; set to 1 to match original objective coefficients',
    'start_cost': 'start_cost[g]: startup cost (currency) of unit g; set to 1 to match original objective coefficients',
    'fuel_slope': 'fuel_slope[g][s]: marginal fuel cost (currency/MWh) of unit g in segment s; set to 1 to match original objective coefficients',
    'seg_len': 'seg_len[g][s]: upper bound (MW) on output of unit g in segment s; drawn from original RHS common values and does not bind because planted z=0'
}


def _weighted_choice(rng, values, weights):
    x = rng.random()
    cum = 0.0
    for v, w in zip(values, weights):
        cum += w
        if x < cum:
            return v
    return values[-1]


def generate_data(seed, profile):
    rng = random.Random(seed)
    G = int(profile.get('num_units', 73))
    T = int(profile.get('num_periods', 109))
    S = int(profile.get('num_segments', 4))

    pmin_choices = [15.0, 16.0, 20.0]
    pmin_weights = [0.50, 0.25, 0.25]
    pmax_choices = [20.0, 34.9, 54.0, 93.0, 99.0, 120.0, 200.0, 285.0, 346.333, 480.0]
    pmax_weights = [0.25, 0.15, 0.15, 0.10, 0.10, 0.10, 0.10, 0.03, 0.01, 0.01]
    seg_choices = [13.333333333333334, 25.0, 62.0, 12.666666666666666, 38.666666666666664, 16.666666666666668]
    seg_weights = [1.0/6.0] * 6

    Pmin = []
    Pmax = []
    RU = []
    RD = []
    SU = []
    SD = []
    UT = []
    DT = []
    init_on = []
    init_hours = []
    init_power = []
    no_load_cost = []
    start_cost = []
    fuel_slope = []
    seg_len = []

    U = []
    V = []
    W = []
    P = []
    Z = []

    must_run_count = max(1, G // 4)

    for g in range(G):
        pmin = _weighted_choice(rng, pmin_choices, pmin_weights)
        pmax = max(pmin, float(_weighted_choice(rng, pmax_choices, pmax_weights)))

        ru = rd = su = sd = pmin
        ut = 1
        dt = 1

        seg_val = float(_weighted_choice(rng, seg_choices, seg_weights))
        lens = [seg_val] * S
        slopes = [1.0] * S

        no_load_cost.append(1.0)
        start_cost.append(1.0)
        fuel_slope.append(slopes)
        seg_len.append(lens)
        Pmin.append(pmin)
        Pmax.append(pmax)
        RU.append(ru)
        RD.append(rd)
        SU.append(su)
        SD.append(sd)
        UT.append(ut)
        DT.append(dt)

        if g < must_run_count:
            init_state = 1
            initial_hours = 2 + rng.randint(0, 5)
            u_sched = [1] * T
        else:
            init_state = rng.randint(0, 1)
            if init_state == 1:
                initial_hours = 2 + rng.randint(0, 5)
            else:
                initial_hours = -(2 + rng.randint(0, 5))
            u_sched = []
            state = init_state
            pos = 0
            while pos < T:
                length = rng.randint(2, 8)
                take = min(length, T - pos)
                u_sched.extend([state] * take)
                pos += take
                state = 1 - state

        p_ideal = pmin
        init_p = p_ideal if init_state == 1 else 0.0
        init_on.append(init_state)
        init_hours.append(initial_hours)
        init_power.append(init_p)

        v_sched = []
        w_sched = []
        p_sched = []
        z_sched = []
        prev = init_state
        for t in range(T):
            u_val = u_sched[t]
            start = 1 if u_val == 1 and prev == 0 else 0
            shut = 1 if u_val == 0 and prev == 1 else 0
            v_sched.append(int(start))
            w_sched.append(int(shut))
            prev = u_val
            p_val = p_ideal if u_val == 1 else 0.0
            p_sched.append(p_val)
            z_sched.append([0.0] * S)

        U.append(u_sched)
        V.append(v_sched)
        W.append(w_sched)
        P.append(p_sched)
        Z.append(z_sched)

    demand = [0.0] * T
    reserve_req = [0.0] * T
    for t in range(T):
        total_p = 0.0
        total_res = 0.0
        for g in range(G):
            total_p += P[g][t]
            total_res += Pmax[g] * U[g][t] - P[g][t]
        demand[t] = float(total_p)
        reserve_req[t] = float(0.5 * total_res)

    witness = {}
    for g in range(G):
        for t in range(T):
            witness[f'u_{g}_{t}'] = int(U[g][t])
            witness[f'v_{g}_{t}'] = int(V[g][t])
            witness[f'w_{g}_{t}'] = int(W[g][t])
            witness[f'p_{g}_{t}'] = float(P[g][t])
            for s in range(S):
                witness[f'z_{g}_{t}_{s}'] = float(Z[g][t][s])

    return {
        'T': T,
        'G': G,
        'S': S,
        'Pmin': Pmin,
        'Pmax': Pmax,
        'RU': RU,
        'RD': RD,
        'SU': SU,
        'SD': SD,
        'UT': UT,
        'DT': DT,
        'init_on': init_on,
        'init_hours': init_hours,
        'init_power': init_power,
        'demand': demand,
        'reserve_req': reserve_req,
        'no_load_cost': no_load_cost,
        'start_cost': start_cost,
        'fuel_slope': fuel_slope,
        'seg_len': seg_len,
        'feasibility_witness': witness,
    }


def build_model(data):
    model = Model('irish_electricity_uc')
    G = int(data['G'])
    T = int(data['T'])
    S = int(data['S'])
    Pmin = data['Pmin']
    Pmax = data['Pmax']
    RU = data['RU']
    RD = data['RD']
    SU = data['SU']
    SD = data['SD']
    UT = data['UT']
    DT = data['DT']
    init_on = data['init_on']
    init_hours = data['init_hours']
    init_power = data['init_power']
    demand = data['demand']
    reserve_req = data['reserve_req']
    no_load_cost = data['no_load_cost']
    start_cost = data['start_cost']
    fuel_slope = data['fuel_slope']
    seg_len = data['seg_len']

    u = [[model.addVar(name=f'u_{g}_{t}', vtype='BINARY') for t in range(T)] for g in range(G)]
    v = [[model.addVar(name=f'v_{g}_{t}', vtype='BINARY') for t in range(T)] for g in range(G)]
    w = [[model.addVar(name=f'w_{g}_{t}', vtype='BINARY') for t in range(T)] for g in range(G)]
    p = [[model.addVar(name=f'p_{g}_{t}', vtype='CONTINUOUS', lb=0.0, ub=Pmax[g]) for t in range(T)] for g in range(G)]
    z = [[[model.addVar(name=f'z_{g}_{t}_{s}', vtype='CONTINUOUS', lb=0.0, ub=seg_len[g][s]) for s in range(S)] for t in range(T)] for g in range(G)]

    for g in range(G):
        if init_on[g] == 1:
            rem_up = max(0, UT[g] - init_hours[g])
            for t in range(min(rem_up, T)):
                model.addCons(u[g][t] == 1, name=f'min_uptime_initial_{g}_{t}')
        else:
            rem_down = max(0, DT[g] + init_hours[g])
            for t in range(min(rem_down, T)):
                model.addCons(u[g][t] == 0, name=f'min_downtime_initial_{g}_{t}')

    for g in range(G):
        for t in range(T):
            prev_u = init_on[g] if t == 0 else u[g][t - 1]
            model.addCons(v[g][t] - w[g][t] == u[g][t] - prev_u, name=f'startup_link_{g}_{t}')

            # Mutual exclusion: a unit cannot start and shut down in the same period.
            # This valid inequality tightens the LP relaxation and is part of the standard
            # unit commitment formulation, although the original dense-equation summary omitted it.
            model.addCons(v[g][t] + w[g][t] <= 1, name=f'aux_start_shut_excl_{g}_{t}')

            terms_up = [v[g][tau] for tau in range(max(0, t - UT[g] + 1), t + 1)]
            if terms_up:
                model.addCons(quicksum(terms_up) <= u[g][t], name=f'min_uptime_{g}_{t}')

            terms_down = [w[g][tau] for tau in range(max(0, t - DT[g] + 1), t + 1)]
            if terms_down:
                model.addCons(quicksum(terms_down) <= 1 - u[g][t], name=f'min_downtime_{g}_{t}')

            model.addCons(Pmin[g] * u[g][t] <= p[g][t], name=f'power_limit_low_{g}_{t}')
            model.addCons(p[g][t] <= Pmax[g] * u[g][t], name=f'power_limit_high_{g}_{t}')

            if t == 0:
                p_prev = init_power[g]
                u_prev = init_on[g]
            else:
                p_prev = p[g][t - 1]
                u_prev = u[g][t - 1]
            model.addCons(p[g][t] - p_prev <= RU[g] * u_prev + SU[g] * v[g][t], name=f'ramp_up_{g}_{t}')
            model.addCons(p_prev - p[g][t] <= RD[g] * u[g][t] + SD[g] * w[g][t], name=f'ramp_down_{g}_{t}')

            terms_sum = [z[g][t][s] for s in range(S)]
            if terms_sum:
                model.addCons(quicksum(terms_sum) == p[g][t] - Pmin[g] * u[g][t], name=f'seg_sum_{g}_{t}')
            for s in range(S):
                model.addCons(z[g][t][s] <= seg_len[g][s], name=f'seg_bound_{g}_{t}_{s}')

    for t in range(T):
        terms_balance = [p[g][t] for g in range(G)]
        if terms_balance:
            model.addCons(quicksum(terms_balance) == demand[t], name=f'balance_{t}')
        terms_reserve = [Pmax[g] * u[g][t] - p[g][t] for g in range(G)]
        if terms_reserve:
            model.addCons(quicksum(terms_reserve) >= reserve_req[t], name=f'reserve_{t}')

    objective_terms = []
    for g in range(G):
        for t in range(T):
            fuel_expr = quicksum(fuel_slope[g][s] * z[g][t][s] for s in range(S))
            objective_terms.append(no_load_cost[g] * u[g][t] + start_cost[g] * v[g][t] + fuel_expr)
    model.setObjective(quicksum(objective_terms), sense='minimize')
    return model
