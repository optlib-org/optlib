"""Clear synthetic kidney exchanges with the supplied bounded-cycle formulation.

The benchmark requires cycles of at most three pairs and unit transplant utility.
The prospective ABO marginal is a supplied calibration. The sex, relationship,
PRA and crossmatch rates come from the supplied simulation description. The
sampling assumptions are independent prospective attributes, a husband donor
for a female patient with a spouse donor, and independent exchange crossmatches
conditional on recipient PRA. Pair records and test outcomes are synthetic.
"""

import itertools
import random
import pyscipopt


parameter_schema = [
    {'name': 'num_pairs', 'type': 'integer', 'default': 250, 'minimum': 25,
     'maximum': 1000, 'role': 'size',
     'description': 'Number of incompatible patient-donor pairs admitted to one clearing batch.'}
]

DATA_FIELDS = {
    'num_pairs': 'Number of admitted incompatible pairs, including pairs without a feasible exchange.',
    'pairs': 'Integer pair identifiers in admission order from zero through num_pairs minus one.',
    'patient_blood_types': 'Patient ABO group by pair identifier, one of O, A, B or AB.',
    'donor_blood_types': 'Intended donor ABO group by pair identifier, one of O, A, B or AB.',
    'patient_sex': 'Patient sex category by pair identifier, female or male.',
    'donor_relationships': 'Intended donor relationship by pair identifier, spouse or other unrelated donor.',
    'patient_pra_levels': 'Patient panel-reactive antibody category by pair identifier, low, medium or high.',
    'crossmatch_failure_probabilities': 'Probability from zero to one of a positive random-donor crossmatch by recipient pair identifier.',
    'own_crossmatch_failure_probabilities': 'Pre-admission probability from zero to one of a positive intended-donor crossmatch by pair identifier.',
    'own_crossmatch_positive': 'Realized intended-donor crossmatch by admitted pair identifier, true for a positive result.',
    'compatibility_arcs': 'Directed donations [i, j] from donor i to patient j in lexicographic order. For distinct ABO-compatible pairs, presence records a negative crossmatch and absence a positive one.',
    'arc_weights': 'Transplant utility per directed donation, in compatibility_arcs order.',
    'max_cycle_length': 'Maximum number of pairs in one exchange cycle, fixed at three.',
    'candidate_cycles': 'All simple directed cycles of two through max_cycle_length pairs, in donation order with the smallest identifier first and the closing arc implicit, sorted by length then lexicographically.',
    'pair_incidence': 'Entry i lists the zero-based indices of all candidate cycles containing pair i in increasing order, including an empty list for a pair on no cycle.'
}

SOLUTION_FIELDS = {
    'cycle_selected': 'Binary decisions in candidate_cycles order. One selects every donation on that cycle and zero leaves the cycle unselected.'
}


def _abo_compatible(donor, patient):
    return donor == 'O' or patient == 'AB' or donor == patient


def _admitted_pairs(rng, n):
    """Sample directly from the prospective record law conditional on admission."""
    abo = {'O': 0.4814, 'A': 0.3373, 'B': 0.1428, 'AB': 0.0385}
    sex = {'female': 0.4090, 'male': 0.5910}
    relationship = {'spouse': 0.4897, 'other': 0.5103}
    pra = {'low': 0.7019, 'medium': 0.2000, 'high': 0.0981}
    failure = {'low': 0.05, 'medium': 0.45, 'high': 0.90}
    records = []
    masses = []
    for patient, donor, s, r, level in itertools.product(abo, abo, sex, relationship, pra):
        prior = abo[patient] * abo[donor] * sex[s] * relationship[r] * pra[level]
        p = failure[level]
        q = 1 - 0.75 * (1 - p) if s == 'female' and r == 'spouse' else p
        for positive in [False, True]:
            if positive or not _abo_compatible(donor, patient):
                records.append([patient, donor, s, r, level, p, q, positive])
                masses.append(prior * (q if positive else 1 - q))
    return rng.choices(records, weights=masses, k=n)


def _cycles(data):
    outgoing = [set() for i in data['pairs']]
    incoming = [set() for i in data['pairs']]
    for i, j in data['compatibility_arcs']:
        outgoing[i].add(j)
        incoming[j].add(i)
    for a in data['pairs']:
        for b in sorted(outgoing[a] & incoming[a]):
            if a < b:
                yield [a, b]
    if data['max_cycle_length'] == 3:
        for a in data['pairs']:
            for b in sorted(outgoing[a]):
                if a < b:
                    for d in sorted(outgoing[b] & incoming[a]):
                        if a < d and d != b:
                            yield [a, b, d]


def _pair_incidence(pairs, cycles):
    incidence = [[] for i in pairs]
    for c, cycle in enumerate(cycles):
        for i in cycle:
            incidence[i].append(c)
    return incidence


def generate_data(seed: int, profile: dict) -> dict:
    rng = random.Random(seed)
    n = int(profile['num_pairs'])
    data = {'num_pairs': n, 'pairs': list(range(n)), 'max_cycle_length': 3}
    records = _admitted_pairs(rng, n)
    fields = ['patient_blood_types', 'donor_blood_types', 'patient_sex',
              'donor_relationships', 'patient_pra_levels', 'crossmatch_failure_probabilities',
              'own_crossmatch_failure_probabilities', 'own_crossmatch_positive']
    for column, field in enumerate(fields):
        data[field] = [record[column] for record in records]
    arcs = []
    for i, donor in enumerate(data['donor_blood_types']):
        for j, patient in enumerate(data['patient_blood_types']):
            if i != j and _abo_compatible(donor, patient):
                if rng.random() >= data['crossmatch_failure_probabilities'][j]:
                    arcs.append([i, j])
    data['compatibility_arcs'] = arcs
    data['arc_weights'] = [1] * len(arcs)
    cycles = list(_cycles(data))
    data['candidate_cycles'] = cycles
    data['pair_incidence'] = _pair_incidence(data['pairs'], cycles)
    data['feasibility_witness'] = model_from_solution(data, {'cycle_selected': [0] * len(cycles)})
    return data


def build_model(data: dict) -> pyscipopt.Model:
    model = pyscipopt.Model('KidneyExchange')
    weights = [{} for i in data['pairs']]
    for (i, j), weight in zip(data['compatibility_arcs'], data['arc_weights']):
        weights[i][j] = weight
    cycles = data['candidate_cycles']
    variables = [model.addVar(name=f'x_{c}', vtype='B', lb=0, ub=1) for c in range(len(cycles))]
    for i, indices in enumerate(data['pair_incidence']):
        terms = [variables[c] for c in indices]
        if terms:
            model.addCons(pyscipopt.quicksum(terms) <= 1, name=f'disjoint_{i}')
    if not variables:
        model.addVar(name='matched_0', vtype='B', lb=0, ub=0)
    objective = pyscipopt.quicksum(
        variables[c] * sum(weights[cycle[t - 1]][i] for t, i in enumerate(cycle))
        for c, cycle in enumerate(cycles)
    )
    model.setObjective(objective, 'maximize')
    return model


def solution_from_model(data: dict, values: dict) -> dict:
    selected = [int(round(values[f'x_{c}'])) for c in range(len(data['candidate_cycles']))]
    return {'cycle_selected': selected}


def model_from_solution(data: dict, solution: dict) -> dict:
    if not data['candidate_cycles']:
        return {'matched_0': 0}
    return {f'x_{c}': int(bit) for c, bit in enumerate(solution['cycle_selected'])}
