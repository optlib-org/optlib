import random
from itertools import combinations
from pyscipopt import Model, quicksum


parameter_schema = [
    {'name': 'crew_count', 'type': 'integer', 'default': 8, 'minimum': 7, 'maximum': 15, 'role': 'size', 'description': 'Number of crew members aboard, in persons. Eight is the submitted trip size.'}
]

DATA_FIELDS = {
    'crew_count': 'Number of crew members aboard, in persons.',
    'shift_count': 'Duration of the trip, in watch slots.',
    'c': 'Crew member identifiers in increasing order, from 1 through crew_count.',
    't': 'Watch slot identifiers in chronological order, from 0 through shift_count minus one.',
    'w2': 'All candidate two-person watches in lexicographic order, each a list of two increasing crew identifiers.',
    'w3': 'All candidate three-person watches in lexicographic order, each a list of three increasing crew identifiers.'
}

SOLUTION_FIELDS = {
    'crew_on_watch': 'Binary array indexed by c position then t position, equal to one when the member serves.',
    'two_person_watch_selected': 'Binary array indexed by w2 position then t position, equal to one when that pair staffs the entire slot.',
    'three_person_watch_selected': 'Binary array indexed by w3 position then t position, equal to one when that triple staffs the entire slot.',
    'pair_contact_witness': 'Binary array indexed by w2 position then t position. One certifies contact through that slot inclusive. Every final entry is one.',
    'shifts_per_member': 'Common number of watch slots worked by each crew member, in watches per person.'
}


def _gap_cycle(length, offsets, words):
    roster = [[] for _ in range(length)]
    for member, (offset, word) in enumerate(zip(offsets, words)):
        slot = offset % length
        for gap in word:
            roster[slot].append(member)
            slot = (slot + int(gap)) % length
    return roster


def _roster(n, longer):
    if n == 7:
        if longer:
            return _gap_cycle(23, [0, 2, 1, 2, 3, 1, 0],
                              ['2424245', '2424245', '4245242', '3442424', '3333524', '3434243', '3433424'])
        return _gap_cycle(20, [0, 2, 4, 6, 1, 5, 17], ['243335'] * 4 + ['242525'] * 3)
    if n == 8:
        if not longer:
            offsets = [3 * ((28 * a) // 8) for a in range(8)]
            return _gap_cycle(28, offsets, ['24245335'] * 8)
        block = [[0, 1], [2, 3, 5], [0, 4], [6, 7]]
        return [[(a + r) % 8 for a in group] for r in range(8) for group in block]
    m = (n - 1) // 2
    v = 2 * m + 1
    roster = []
    for r in list(range(v)) + [v - 1] * longer:
        for j in range(1, m + 1):
            group = [(r - j) % v, (r + j) % v]
            if j == 1:
                group.append(r)
            if j == 2 and n > v:
                group.append(v)
            roster.append(group)
    return roster


def _align_starts(roster, n):
    triple_slot = next(s for s, group in enumerate(roster) if len(group) == 3)
    start = (triple_slot - 1) % len(roster)
    roster = roster[start:] + roster[:start]
    first = sorted(roster[1]) + sorted(roster[2])[:2]
    order = first + [a for a in range(n) if a not in first]
    label = [0] * n
    for i, a in enumerate(order, 1):
        label[a] = i
    return [sorted(label[a] for a in group) for group in roster]


def _planted_solution(data, roster):
    duties = [[int(i in group) for group in roster] for i in data['c']]
    certificates = []
    for i, j in data['w2']:
        met = 0
        history = []
        for group in roster:
            if i in group and j in group:
                met = 1
            history.append(met)
        certificates.append(history)
    return {
        'crew_on_watch': duties,
        'two_person_watch_selected': [[int(pair == group) for group in roster] for pair in data['w2']],
        'three_person_watch_selected': [[int(triple == group) for group in roster] for triple in data['w3']],
        'pair_contact_witness': certificates,
        'shifts_per_member': sum(duties[0])
    }


def generate_data(seed: int, profile: dict) -> dict:
    n = int(profile['crew_count'])
    longer = random.Random(seed).getrandbits(32).bit_count() % 2
    roster = _align_starts(_roster(n, longer), n)
    crew = list(range(1, n + 1))
    data = {
        'crew_count': n, 'shift_count': len(roster), 'c': crew, 't': list(range(len(roster))),
        'w2': [list(pair) for pair in combinations(crew, 2)],
        'w3': [list(triple) for triple in combinations(crew, 3)]
    }
    data['feasibility_witness'] = model_from_solution(data, _planted_solution(data, roster))
    return data


def _row_names(data):
    yield 'crew_on_watch', [f'x_{i}' for i in data['c']]
    yield 'two_person_watch_selected', [f'ytwo_{i}_{j}' for i, j in data['w2']]
    yield 'three_person_watch_selected', [f'ythree_{i}_{j}_{l}' for i, j, l in data['w3']]
    yield 'pair_contact_witness', [f'z_{i}_{j}' for i, j in data['w2']]


def solution_from_model(data, values) -> dict:
    solution = {'shifts_per_member': int(round(values['k']))}
    for field, prefixes in _row_names(data):
        solution[field] = [[int(round(values[f'{prefix}_{s}'])) for s in data['t']] for prefix in prefixes]
    return solution


def model_from_solution(data, solution) -> dict:
    values = {'k': solution['shifts_per_member']}
    for field, prefixes in _row_names(data):
        for prefix, row in zip(prefixes, solution[field]):
            for s, value in zip(data['t'], row):
                values[f'{prefix}_{s}'] = value
    return values


def build_model(data: dict) -> Model:
    model = Model('wachplan')
    crew, slots = data['c'], data['t']
    pairs, triples = data['w2'], data['w3']
    horizon = data['shift_count']
    tables = {}
    for field, prefixes in _row_names(data):
        tables[field] = [[model.addVar(name=f'{prefix}_{s}', vtype='B', lb=0, ub=1) for s in slots] for prefix in prefixes]
    x = tables['crew_on_watch']
    two = tables['two_person_watch_selected']
    three = tables['three_person_watch_selected']
    z = tables['pair_contact_witness']
    k = model.addVar(name='k', vtype='I', lb=0, ub=horizon // 3)

    for s in slots:
        staff = quicksum(row[s] for row in x)
        model.addCons(staff >= 2, name=f'minimumstaff_{s}')
        model.addCons(staff <= 3, name=f'maximumstaff_{s}')

    watches = list(zip(pairs + triples, two + three))
    for i, duty in zip(crew, x):
        eligible = [row for group, row in watches if i in group]
        for s in slots:
            model.addCons(duty[s] == quicksum(row[s] for row in eligible), name=f'membership_{i}_{s}')
            model.addCons(quicksum(duty[(s + d) % horizon] for d in range(6)) <= 2, name=f'rest_{i}_{s}')
            model.addCons(duty[s] + duty[(s + 1) % horizon] <= 1, name=f'adjacency_{i}_{s}')
        model.addCons(quicksum(duty) == k, name=f'workload_{i}')
        if i <= 5:
            start_slot = 1 if i <= 3 else 2
            model.addCons(duty[start_slot] == 1, name=f'start_{i}')

    for p, (i, j) in enumerate(pairs):
        shared = [two[p]] + [row for group, row in zip(triples, three) if i in group and j in group]
        contact = [quicksum(row[s] for row in shared) for s in slots]
        prior = 0
        for first in range(0, horizon, 7):
            if first:
                b = first // 7
                h = model.addVar(name=f'h_{i}_{j}_{b}', vtype='C', lb=0, ub=first)
                model.addCons(h == prior + quicksum(contact[first - 7:first]), name=f'subtotal_{i}_{j}_{b}')
                prior = h
            for s in range(first, min(first + 7, horizon)):
                model.addCons(z[p][s] <= prior + quicksum(contact[first:s + 1]), name=f'certificate_{i}_{j}_{s}')
        model.addCons(z[p][horizon - 1] >= 1, name=f'contact_{i}_{j}')
    model.setObjective(k, 'maximize')
    return model
