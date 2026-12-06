import numpy as np
from pyscipopt import Model, quicksum
from pyscipopt.recipes.nonlinear import set_nonlinear_objective


parameter_schema = {
    'num_zones': {'type': 'integer', 'minimum': 1, 'maximum': 24, 'default': 3,
                  'description': 'Number of physical zones in the neonatal intensive care unit.'}
}

DATA_FIELDS = {
    'num_zones': 'Number of physical zones in the unit during the shift.',
    'patients_per_zone': 'Entry k-1 counts the infants located in zone k during the shift.',
    'num_infants': 'Number of infants requiring care during the shift, equal to the length of infants.',
    'num_nurses': 'Total number of interchangeable nurses available for the shift across all zones.',
    'infants': 'Entry i-1 describes infant i. Its zone_id is the fixed one-based zone ID and its acuity is the integer care requirement in acuity points for the shift.',
    'acuity': 'Entry i-1 gives infant i\'s care requirement for the shift in integer acuity points, in the same order as infants.',
    'children_max': 'Maximum number of infants assigned to one nurse during the shift.',
    'acuity_max': 'Maximum workload of one nurse during the shift, in acuity points.'
}

SOLUTION_FIELDS = {
    'infant_nurse_assignment': 'Binary array with entry [i-1][j-1] equal to 1 when nurse j cares for infant i.',
    'nurse_zone_assignment': 'Binary array with entry [j-1][k-1] equal to 1 when nurse j works in zone k.'
}


def generate_data(seed: int, profile: dict) -> dict:
    rng = np.random.default_rng(seed)
    num_zones = int(profile['num_zones'])
    children_max = 3
    acuity_max = 105
    patients_per_zone = [10 + int(rng.poisson(3.8)) for k in range(num_zones)]
    infants = []
    assigned_nurse = []
    nurse_zones = []
    counts = []
    loads = []

    for zone_id, census in enumerate(patients_per_zone, start=1):
        first_infant = len(infants)
        for _ in range(census):
            band = int(rng.binomial(8, 0.23))
            acuity = 10 * (band + 1) + int(rng.integers(10))
            infants.append({'zone_id': zone_id, 'acuity': acuity})
            assigned_nurse.append(0)

        first_nurse = len(loads)
        positions = range(first_infant, len(infants))
        # Stable sorting preserves infant ID order for equal acuities.
        for i in sorted(positions, key=lambda i: -infants[i]['acuity']):
            acuity = infants[i]['acuity']
            for j in range(first_nurse, len(loads)):
                if counts[j] < children_max and loads[j] + acuity <= acuity_max:
                    break
            else:
                j = len(loads)
                nurse_zones.append(zone_id)
                counts.append(0)
                loads.append(0)
            counts[j] += 1
            loads[j] += acuity
            assigned_nurse[i] = j + 1

    num_nurses = len(loads)
    witness = {f'x_{i}_{j}': int(owner == j)
               for i, owner in enumerate(assigned_nurse, start=1)
               for j in range(1, num_nurses + 1)}
    for j, zone_id in enumerate(nurse_zones, start=1):
        for k in range(1, num_zones + 1):
            witness[f'z_{j}_{k}'] = int(zone_id == k)
        witness[f'L_{j}'] = loads[j - 1]
    return {'num_zones': num_zones, 'patients_per_zone': patients_per_zone,
            'num_infants': len(infants), 'num_nurses': num_nurses, 'infants': infants,
            'acuity': [infant['acuity'] for infant in infants],
            'children_max': children_max, 'acuity_max': acuity_max,
            'feasibility_witness': witness}


def build_model(data: dict) -> Model:
    model = Model('NICU')
    infants = data['infants']
    nurses = range(data['num_nurses'])
    zones = range(data['num_zones'])
    x = [[model.addVar(name=f'x_{i+1}_{j+1}', vtype='B', lb=0, ub=1) for j in nurses]
         for i in range(data['num_infants'])]
    z = [[model.addVar(name=f'z_{j+1}_{k+1}', vtype='B', lb=0, ub=1) for k in zones]
         for j in nurses]
    loads = [model.addVar(name=f'L_{j+1}', vtype='C', lb=0, ub=data['acuity_max'])
             for j in nurses]

    for i, infant in enumerate(infants):
        model.addCons(quicksum(x[i]) == 1, name=f'cover_{i+1}')
        k = infant['zone_id'] - 1
        for j in nurses:
            model.addCons(x[i][j] <= z[j][k], name=f'link_{i+1}_{j+1}')
    for j in nurses:
        model.addCons(quicksum(z[j]) == 1, name=f'zone_{j+1}')
        model.addCons(quicksum(row[j] for row in x) <= data['children_max'],
                      name=f'capacity_{j+1}')
        total = quicksum(acuity * x[i][j] for i, acuity in enumerate(data['acuity']))
        model.addCons(loads[j] == total, name=f'workload_{j+1}')
    set_nonlinear_objective(model, quicksum(load * load for load in loads), 'minimize')
    return model


def solution_from_model(data: dict, values: dict) -> dict:
    nurses = range(1, data['num_nurses'] + 1)
    zones = range(1, data['num_zones'] + 1)
    return {
        'infant_nurse_assignment': [[int(values[f'x_{i}_{j}'] > 0.5) for j in nurses]
                                    for i in range(1, data['num_infants'] + 1)],
        'nurse_zone_assignment': [[int(values[f'z_{j}_{k}'] > 0.5) for k in zones]
                                  for j in nurses]
    }


def model_from_solution(data: dict, solution: dict) -> dict:
    values = {}
    loads = [0] * data['num_nurses']
    for i, row in enumerate(solution['infant_nurse_assignment']):
        acuity = data['acuity'][i]
        for j, assigned in enumerate(row):
            values[f'x_{i+1}_{j+1}'] = assigned
            loads[j] += acuity * assigned
    for j, row in enumerate(solution['nurse_zone_assignment']):
        for k, assigned in enumerate(row):
            values[f'z_{j+1}_{k+1}'] = assigned
        values[f'L_{j+1}'] = loads[j]
    return values
