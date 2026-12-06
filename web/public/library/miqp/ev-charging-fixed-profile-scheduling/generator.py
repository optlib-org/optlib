import math
import random
from pyscipopt import Model, quicksum
from pyscipopt.recipes.nonlinear import set_nonlinear_objective


parameter_schema = [
    {'name': 'num_evs', 'type': 'integer', 'default': 100, 'minimum': 1, 'maximum': 800, 'role': 'size', 'description': 'Number of EVs requiring a charging session.'},
    {'name': 'penetration_percent', 'type': 'integer', 'default': 100, 'minimum': 20, 'maximum': 240, 'role': 'data', 'description': 'Target number of EVs per 100 households.'},
]

DATA_FIELDS = {
    'num_evs': 'Number of EVs, indexed by i from zero.',
    'num_slots': 'Number of consecutive time slots, indexed by t from zero at 20:00 on February 13, 2011.',
    'slot_minutes': 'Duration of each time slot in minutes.',
    'num_households': 'Number of households represented by the base load. EV penetration in vehicles per household equals num_evs / num_households.',
    'base_load_kw': 'base_load_kw[t] is the aggregate inelastic residential demand in kW during slot t.',
    'charging_power_kw': 'Power in kW drawn by one EV throughout its charging session.',
    'charging_duration_slots': 'Number of consecutive slots occupied by one complete charging session.',
    'admissible_start_slots': 'admissible_start_slots[i][k] is the zero-based start slot of the kth admissible session for EV i, in chronological order.',
    'residential_components_kw': 'Three synthetic load components in kW per household, ordered as overnight baseload, morning peak increment, and evening peak increment.',
}

SOLUTION_FIELDS = {
    'starts_charging': 'starts_charging[i][k] is 1 if EV i starts at admissible_start_slots[i][k] and 0 otherwise. Each EV selects exactly one start.',
}


def _daily_peak(hour, center, width):
    distance = abs(hour - center)
    distance = min(distance, 24 - distance)
    return math.exp(-distance ** 2 / (2 * width ** 2))


def generate_data(seed: int, profile: dict) -> dict:
    n = int(profile['num_evs'])
    percent = int(profile['penetration_percent'])
    households = (100 * n + percent - 1) // percent
    minutes = 15
    slots = 24 * 60 // minutes
    duration = 4 * 60 // minutes
    starts = [list(range(slots - duration + 1)) for i in range(n)]
    witness = {f's_{i}_{tau}': int(tau == row[0])
               for i, row in enumerate(starts) for tau in row}

    rng = random.Random(seed)
    components = [rng.uniform(0.26, 0.34), rng.uniform(0.18, 0.28), rng.uniform(0.45, 0.65)]
    overnight, morning, evening = components
    base = []
    for t in range(slots):
        hour = (20 + (t + 0.5) * minutes / 60) % 24
        per_household = overnight + morning * _daily_peak(hour, 8, 2) + evening * _daily_peak(hour, 19, 3)
        base.append(households * per_household)
    return {
        'num_evs': n,
        'num_slots': slots,
        'slot_minutes': minutes,
        'num_households': households,
        'base_load_kw': base,
        'charging_power_kw': 3.3,
        'charging_duration_slots': duration,
        'admissible_start_slots': starts,
        'residential_components_kw': components,
        'feasibility_witness': witness,
    }


def build_model(data: dict) -> Model:
    model = Model('evcharging')
    power = data['charging_power_kw']
    duration = data['charging_duration_slots']
    active = [[] for t in range(data['num_slots'])]
    for i, starts in enumerate(data['admissible_start_slots']):
        choices = []
        for tau in starts:
            start = model.addVar(name=f's_{i}_{tau}', vtype='B', lb=0, ub=1)
            choices.append(start)
            for t in range(tau, tau + duration):
                active[t].append(start)
        if choices:
            model.addCons(quicksum(choices) == 1, name=f'choice_{i}')

    demand = []
    for t, base in enumerate(data['base_load_kw']):
        total = model.addVar(name=f'd_{t}', vtype='C', lb=base, ub=base + power * data['num_evs'])
        charging = power * quicksum(active[t]) if active[t] else 0
        model.addCons(total == base + charging, name=f'balance_{t}')
        demand.append(total)
    objective = quicksum(total * total for total in demand)
    set_nonlinear_objective(model, objective, 'minimize')
    return model


def solution_from_model(data: dict, values: dict) -> dict:
    return {'starts_charging': [
        [int(values[f's_{i}_{tau}'] > 0.5) for tau in starts]
        for i, starts in enumerate(data['admissible_start_slots'])
    ]}


def model_from_solution(data: dict, solution: dict) -> dict:
    values = {}
    active_count = [0] * data['num_slots']
    for i, starts in enumerate(data['admissible_start_slots']):
        for k, tau in enumerate(starts):
            selected = solution['starts_charging'][i][k]
            values[f's_{i}_{tau}'] = selected
            if selected:
                for t in range(tau, tau + data['charging_duration_slots']):
                    active_count[t] += selected
    for t, base in enumerate(data['base_load_kw']):
        values[f'd_{t}'] = base + data['charging_power_kw'] * active_count[t]
    return values
