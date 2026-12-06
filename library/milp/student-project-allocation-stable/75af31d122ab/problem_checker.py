import itertools
import random

OBJECTIVE_SENSE = 'maximize'


def _sequence(value):
    return isinstance(value, (list, tuple))


def _integer(value):
    return isinstance(value, int) and not isinstance(value, bool)


def check_objects(data):
    errors = []
    if not isinstance(data, dict):
        return ['The instance must provide the entity counts, preference lists and capacities.']
    counts = {}
    for field in ('num_students', 'num_projects', 'num_lecturers'):
        value = data.get(field)
        if _integer(value) and value >= 0:
            counts[field] = value
        else:
            errors.append(f'{field} must be a nonnegative integer.')
            counts[field] = None

    m = counts['num_projects']
    owners = {}
    fields = (
        ('student_preferences', 'num_students', 'Student'),
        ('lecturer_preferences', 'num_lecturers', 'Lecturer'),
        ('project_capacities', 'num_projects', 'Project'),
        ('lecturer_capacities', 'num_lecturers', 'Lecturer'),
    )
    for field, count_field, kind in fields:
        entries = data.get(field)
        if not _sequence(entries):
            errors.append(f'{field} must be an indexed sequence.')
            entries = ()
        count = counts[count_field]
        if count is None:
            count = len(entries)
        for index in range(max(count, len(entries))):
            label = f'{kind} {index}'
            if index >= count:
                errors.append(f'{label} in {field} is outside the declared population.')
                continue
            if index >= len(entries):
                errors.append(f'{label} has no entry in {field}.')
                continue
            value = entries[index]
            if field.endswith('capacities'):
                if not _integer(value) or value < 1:
                    errors.append(f'{label} must have a positive integer capacity.')
                continue
            if not _sequence(value):
                errors.append(f'{label} has no ordered project list in {field}.')
                continue
            if field == 'lecturer_preferences' and not value:
                errors.append(f'{label} must offer at least one project.')
            seen = set()
            for position, j in enumerate(value):
                if not _integer(j) or m is None or not 0 <= j < m:
                    errors.append(f'{label} has an invalid or unverifiable project ID at position {position}.')
                    continue
                if j in seen:
                    errors.append(f'{label} lists project {j} more than once, violating strict order.')
                    continue
                seen.add(j)
                if field == 'lecturer_preferences':
                    owners.setdefault(j, []).append(index)
    if m is not None:
        for j in range(m):
            providers = owners.get(j, [])
            if not providers:
                errors.append(f'Project {j} is missing from every lecturer portfolio.')
            elif len(providers) > 1:
                for k in providers:
                    errors.append(f'Lecturer {k} shares project {j} with another lecturer, violating exclusive ownership.')
    return errors


def _ownership(data):
    owner = [-1] * data['num_projects']
    rank = [-1] * len(owner)
    for k, portfolio in enumerate(data['lecturer_preferences']):
        for position, j in enumerate(portfolio):
            owner[j] = k
            rank[j] = position
    return owner, rank


def _bit(value):
    if isinstance(value, (int, float)) and -1 <= value <= 2:
        for bit in (0, 1):
            if abs(value - bit) <= 1e-6 + 1e-6 * max(abs(value), bit):
                return bit
    return None


def _decode(data, solution):
    rows = solution.get('student_project_assignment') if isinstance(solution, dict) else None
    if not _sequence(rows):
        return [], ['student_project_assignment must contain one binary row per student.']
    n = data['num_students']
    errors = []
    selected = [[] for _ in range(n)]
    if len(rows) != n:
        errors.append(f'The assignment has {len(rows)} student rows and requires {n}.')
    for i in range(min(len(rows), n)):
        row = rows[i]
        prefs = data['student_preferences'][i]
        if not _sequence(row):
            errors.append(f'Student {i} has no binary assignment row.')
            continue
        if len(row) != len(prefs):
            errors.append(f'Student {i} requires exactly {len(prefs)} entries indexed by acceptable preference position.')
        for position, value in enumerate(row):
            bit = _bit(value)
            if bit is None:
                errors.append(f'Student {i} has a nonbinary assignment at position {position}.')
            elif bit:
                if position < len(prefs):
                    selected[i].append(prefs[position])
                else:
                    errors.append(f'Student {i} has an assignment outside the acceptable list at position {position}.')
        if len(selected[i]) > 1:
            errors.append(f'Student {i} is assigned to multiple projects {selected[i]}.')
    return selected, errors


def _coalition(preferences, assignment, project_count):
    # An arc from p to q records a student at p who wants an occupied seat at q.
    # A simple project cycle uses a different student on every arc.
    occupied = set(assignment)
    occupied.discard(-1)
    arcs = [{} for _ in range(project_count)]
    for i, current in enumerate(assignment):
        if current == -1:
            continue
        for desired in preferences[i]:
            if desired == current:
                break
            if desired in occupied:
                arcs[current].setdefault(desired, i)

    state = [0] * project_count
    parent = [-1] * project_count
    for start in range(project_count):
        if state[start] or not arcs[start]:
            continue
        state[start] = 1
        stack = [(start, iter(arcs[start]))]
        while stack:
            current, neighbors = stack[-1]
            desired = next(neighbors, None)
            if desired is None:
                state[current] = 2
                stack.pop()
            elif state[desired] == 0:
                state[desired] = 1
                parent[desired] = current
                stack.append((desired, iter(arcs[desired])))
            elif state[desired] == 1:
                moves = [(arcs[current][desired], desired)]
                while current != desired:
                    previous = parent[current]
                    moves.append((arcs[previous][current], current))
                    current = previous
                moves.reverse()
                return moves
    return []


def _check_assignment(data, selected, decoding_errors, owner, rank):
    errors = list(decoding_errors)
    loads = [0] * data['num_projects']
    supervised = [0] * data['num_lecturers']
    for projects in selected:
        for j in projects:
            loads[j] += 1
        for k in {owner[j] for j in projects}:
            supervised[k] += 1
    capacities = data['project_capacities']
    limits = data['lecturer_capacities']
    for j, load in enumerate(loads):
        if load > capacities[j]:
            errors.append(f'Project {j} has {load} students and capacity {capacities[j]}.')
    for k, load in enumerate(supervised):
        if load > limits[k]:
            errors.append(f'Lecturer {k} supervises {load} students and has capacity {limits[k]}.')
    if decoding_errors:
        return errors

    assignment = [projects[0] if projects else -1 for projects in selected]
    worst = [-1] * len(limits)
    for j, load in enumerate(loads):
        if load:
            k = owner[j]
            worst[k] = max(worst[k], rank[j])
    preferences = data['student_preferences']
    for i, current in enumerate(assignment):
        for j in preferences[i]:
            if j == current:
                break
            if loads[j] >= capacities[j]:
                continue
            k = owner[j]
            if current >= 0 and owner[current] == k:
                if rank[j] >= rank[current]:
                    continue
                reason = f'lecturer {k} prefers it to the current project {current}'
            elif supervised[k] < limits[k]:
                reason = f'lecturer {k} has a free place for an outside student'
            elif rank[j] < worst[k]:
                reason = f'lecturer {k} prefers it to an occupied project and the student is outside their supervision'
            else:
                continue
            errors.append(f'Student {i} and undersubscribed project {j} block because {reason}.')
    cycle = _coalition(preferences, assignment, len(loads))
    if cycle:
        students = [i for i, desired in cycle]
        errors.append(f'Students {students} form a coalition in cyclic exchange order.')
    return errors


def check_solution(data, solution):
    errors = check_objects(data)
    if errors:
        return errors
    selected, errors = _decode(data, solution)
    if not selected and errors:
        return errors
    owner, rank = _ownership(data)
    return _check_assignment(data, selected, errors, owner, rank)


def solution_objective(data, solution):
    selected, errors = _decode(data, solution)
    if errors:
        raise ValueError(' '.join(errors))
    return float(sum(bool(projects) for projects in selected))


def _encode(preferences, assignment):
    return {'student_project_assignment': [[int(j == current) for j in row] for row, current in zip(preferences, assignment)]}


def _propose(data, owner, rank, rng):
    preferences = data['student_preferences']
    capacities = data['project_capacities']
    limits = data['lecturer_capacities']
    portfolios = data['lecturer_preferences']
    seats = [[] for _ in capacities]
    load = [0] * len(limits)
    assignment = [-1] * len(preferences)
    position = [0] * len(preferences)
    free = list(range(len(preferences)))
    rng.shuffle(free)
    while free:
        i = free.pop()
        if position[i] == len(preferences[i]):
            continue
        j = preferences[i][position[i]]
        position[i] += 1
        k = owner[j]
        assignment[i] = j
        seats[j].append(i)
        load[k] += 1
        if len(seats[j]) > capacities[j]:
            rejected_project = j
        elif load[k] > limits[k]:
            rejected_project = next(p for p in reversed(portfolios[k]) if seats[p])
        else:
            continue
        occupants = seats[rejected_project]
        victim_index = rng.randrange(len(occupants))
        rejected = occupants[victim_index]
        occupants[victim_index] = occupants[-1]
        occupants.pop()
        assignment[rejected] = -1
        load[k] -= 1
        free.append(rejected)

    # Each rotation preserves every load and strictly improves every participant.
    while True:
        cycle = _coalition(preferences, assignment, len(capacities))
        if not cycle:
            return tuple(assignment)
        for i, desired in cycle:
            assignment[i] = desired


def random_solutions(data, seed, count):
    if count <= 0 or check_objects(data):
        return []
    rng = random.Random(seed)
    preferences = data['student_preferences']
    owner, rank = _ownership(data)
    results = []
    seen = set()

    def record(assignment):
        if assignment in seen:
            return
        candidate = _encode(preferences, assignment)
        if not check_solution(data, candidate):
            seen.add(assignment)
            results.append(candidate)

    first = _propose(data, owner, rank, rng)
    record(first)
    if len(results) == count:
        return results

    # For small choice spaces, visit every assignment if necessary to find rare alternatives.
    space = 1
    for row in preferences:
        space *= len(row) + 1
        if space > 2048:
            break
    if space <= 2048:
        # Keep singleton choices implicit so many empty lists need little storage.
        active = [i for i, row in enumerate(preferences) if row]
        choices = [(-1, *preferences[i]) for i in active]
        candidates = list(itertools.product(*choices))
        rng.shuffle(candidates)
        for values in candidates:
            assignment = [-1] * len(preferences)
            for i, j in zip(active, values):
                assignment[i] = j
            record(tuple(assignment))
            if len(results) == count:
                break
        return results

    for attempt in range(max(20, 8 * count)):
        base = first if attempt == 0 else _propose(data, owner, rank, rng)
        record(base)
        if len(results) == count:
            break
        # A lecturer may prefer another project even when the student ranks it lower.
        # Try such transfers to reach stable outcomes missed by proposal order alone.
        transfers = [(i, j) for i, current in enumerate(base) if current >= 0 for j in preferences[i] if owner[j] == owner[current] and rank[j] < rank[current]]
        rng.shuffle(transfers)
        for i, j in transfers[:8]:
            changed = list(base)
            changed[i] = j
            record(tuple(changed))
            if len(results) == count:
                return results
    return results
