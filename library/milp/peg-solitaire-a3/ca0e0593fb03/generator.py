import random
import pyscipopt


parameter_schema = [
    {'name': 'arm_length', 'type': 'integer', 'default': 2, 'minimum': 0, 'maximum': 16, 'role': 'size', 'description': 'Extension of each arm beyond the central square, in grid spacings.'},
    {'name': 'jump_budget', 'type': 'integer', 'default': 8, 'minimum': 1, 'maximum': 35, 'role': 'difficulty', 'description': 'Maximum number of jumps played to generate the finish.'}
]

DATA_FIELDS = {
    'holes': 'holes[h] is the [column, row] position of hole h in grid spacings, ordered by increasing row then column. All indices are zero-based.',
    'start_occupancy': 'start_occupancy[h] is the initial number of pegs in hole h, either 0 or 1.',
    'finish_occupancy': 'finish_occupancy[h] is the required final number of pegs in hole h, either 0 or 1.',
    'jump_triples': 'jump_triples[j] gives the [departure, jumped-over, landing] hole indices of directed jump j, ordered by departure then east, south, west, north.'
}

SOLUTION_FIELDS = {
    'jump_sequence': 'jump_sequence[t] is the index into jump_triples of the jump played on turn t, in chronological order starting at turn 0.'
}


def _play(state, triple):
    a, b, c = triple
    state[a], state[b], state[c] = 0, 0, 1


def _horizon(data):
    return max(0, sum(data['start_occupancy']) - sum(data['finish_occupancy']))


def _play_game(rng, hole_count, vacancy, jumps, footprints):
    state = [1] * hole_count
    state[vacancy] = 0
    states = [state.copy()]
    line = []
    forward_counts = []
    undo_counts = []
    contests = []
    for _ in range(hole_count - 2):
        legal = [j for j, (a, b, c) in enumerate(jumps) if state[a] and state[b] and not state[c]]
        if not legal:
            break
        linked = [j for j in legal if line and not footprints[j].isdisjoint(footprints[line[-1]])]
        pool = linked if linked and rng.randrange(4) != 0 else legal
        chosen = rng.choice(pool)
        line.append(chosen)
        _play(state, jumps[chosen])
        states.append(state.copy())
        undo = [j for j, (a, b, c) in enumerate(jumps) if not state[a] and not state[b] and state[c]]
        forward_counts.append(len(legal))
        undo_counts.append(len(undo))
        # Every shared hole flips, so playing one of these alternatives disables the other.
        touched = footprints[chosen]
        forward_conflicts = sum(not touched.isdisjoint(footprints[j]) for j in legal) - 1
        undo_conflicts = sum(not touched.isdisjoint(footprints[j]) for j in undo) - 1
        contests.append(min(forward_conflicts, undo_conflicts))
    return states, line, forward_counts, undo_counts, contests


def generate_data(seed: int, profile: dict) -> dict:
    rng = random.Random(seed)
    radius = 1 + int(profile['arm_length'])
    budget = int(profile['jump_budget'])
    span = range(-radius, radius + 1)
    holes = [[col, row] for row in span for col in span
             if abs(col) <= 1 or abs(row) <= 1 or abs(col) == abs(row) == 2]
    jumps = []
    for a, (col, row) in enumerate(holes):
        for dx, dy in [(1, 0), (0, 1), (-1, 0), (0, -1)]:
            middle = [col + dx, row + dy]
            landing = [col + 2 * dx, row + 2 * dy]
            if middle in holes and landing in holes:
                jumps.append([a, holes.index(middle), holes.index(landing)])

    vacancies = sorted({c for a, b, c in jumps})
    footprints = [set(triple) for triple in jumps]
    best_score = None
    for _ in range(6):
        vacancy = rng.choice(vacancies)
        states, line, forward, undo, contests = _play_game(rng, len(holes), vacancy, jumps, footprints)
        length = min(budget, len(line))
        for begin in range(len(line) - length + 1):
            end = begin + length
            score = (length, min(forward[begin], undo[end - 1]), sum(contests[begin:end]))
            if best_score is None or score > best_score:
                best_score = score
                start = states[begin]
                finish = states[end]
                sequence = line[begin:end]

    data = {'holes': holes, 'start_occupancy': start, 'finish_occupancy': finish, 'jump_triples': jumps}
    data['feasibility_witness'] = model_from_solution(data, {'jump_sequence': sequence})
    return data


def build_model(data: dict) -> pyscipopt.Model:
    model = pyscipopt.Model('pegsolitaire')
    jumps = data['jump_triples']
    holes = range(len(data['holes']))
    horizon = _horizon(data)
    p = [[model.addVar(name=f'p_{h}_{t}', vtype='B', lb=0, ub=1) for h in holes]
         for t in range(horizon + 1)]
    incidence = [[] for h in holes]
    for j, (a, b, c) in enumerate(jumps):
        incidence[a].append([j, -1])
        incidence[b].append([j, -1])
        incidence[c].append([j, 1])
    for h in holes:
        model.addCons(p[0][h] == data['start_occupancy'][h], name=f'start_{h}')
        model.addCons(p[horizon][h] == data['finish_occupancy'][h], name=f'finish_{h}')
    for t in range(horizon):
        x = [model.addVar(name=f'x_{j}_{t}', vtype='B', lb=0, ub=1) for j in range(len(jumps))]
        if x:
            model.addCons(pyscipopt.quicksum(x) == 1, name=f'turn_{t}')
        for j, (a, b, c) in enumerate(jumps):
            model.addCons(p[t][a] + p[t][b] - p[t][c] - 3 * x[j] >= -1, name=f'legal_{j}_{t}')
        for h in holes:
            terms = [sign * x[j] for j, sign in incidence[h]]
            change = pyscipopt.quicksum(terms) if terms else 0
            model.addCons(p[t + 1][h] - p[t][h] == change, name=f'balance_{h}_{t}')
    model.setObjective(0, 'minimize')
    return model


def solution_from_model(data, values) -> dict:
    indices = range(len(data['jump_triples']))
    sequence = [next(j for j in indices if values[f'x_{j}_{t}'] > 0.5) for t in range(_horizon(data))]
    return {'jump_sequence': sequence}


def model_from_solution(data, solution) -> dict:
    state = data['start_occupancy'].copy()
    jumps = data['jump_triples']
    values = {f'p_{h}_0': count for h, count in enumerate(state)}
    for t, selected in enumerate(solution['jump_sequence']):
        for j in range(len(jumps)):
            values[f'x_{j}_{t}'] = int(j == selected)
        _play(state, jumps[selected])
        for h, count in enumerate(state):
            values[f'p_{h}_{t + 1}'] = count
    return values
