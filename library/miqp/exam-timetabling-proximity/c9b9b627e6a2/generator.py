import math
import random
from itertools import combinations
from pyscipopt import Model, quicksum
from pyscipopt.recipes.nonlinear import set_nonlinear_objective


parameter_schema = [
    {'name': 'num_programs', 'type': 'integer', 'default': 3, 'minimum': 1, 'maximum': 26, 'role': 'size', 'description': 'Number of academic programs. Each contributes ten specialist exams alongside forty campus foundation exams.'},
    {'name': 'density_level', 'type': 'integer', 'default': 2, 'minimum': 0, 'maximum': 9, 'role': 'difficulty', 'description': 'Levels 0 through 8 target 6% through 46% in five-percentage-point steps. Level 9 selects the stated 47% endpoint.'}
]

DATA_FIELDS = {
    'num_exams': 'Number E of distinct exams, with IDs 0 through E-1.',
    'num_timeslots': 'Number T of available chronological timeslots, indexed from 0 through T-1.',
    'num_students': 'Number S of students, including single-exam students, with IDs 0 through S-1.',
    'student_exams': 'student_exams[s] lists the distinct exam IDs taken by student s. Identical lists for different students represent separate enrollments.',
    'proximity_weights': 'proximity_weights[g] gives penalty points per student per unordered exam pair with g intervening slots, for g from 0 through 4. Larger gaps cost zero.',
    'conflict_density': 'Dimensionless fraction of the E-by-E conflict matrix occupied by conflicting ordered exam pairs, with zeros on the diagonal.',
    'program_catalogs': 'program_catalogs[p] lists the exam IDs offered by program p, first its twenty foundation exams in circular curriculum order, then its ten specialist exams.'
}

SOLUTION_FIELDS = {
    'exam_timeslot_assignment': 'exam_timeslot_assignment[e][t] is 1 if exam e occupies chronological slot t and 0 otherwise.'
}


def _pairs(plan):
    return combinations(sorted(set(plan)), 2)


def _pair_counts(records, exam_count):
    counts = [{} for _ in range(exam_count)]
    for plan in records:
        for i, j in _pairs(plan):
            key = str(j)
            counts[i][key] = counts[i].get(key, 0) + 1
    return counts


def _regular_plan(rng, catalog, band):
    load = rng.randint(3, 5)
    pools = [catalog[20:], catalog[:20]]
    for pool in pools:
        rng.shuffle(pool)
    plan = []
    used = set()
    turn = 0
    while len(plan) < load and (pools[0] or pools[1]):
        pool = pools[turn]
        while pool:
            exam = pool.pop()
            if band[exam] not in used:
                plan.append(exam)
                used.add(band[exam])
                break
        turn = 1 - turn
    return plan


def generate_data(seed: int, profile: dict) -> dict:
    rng = random.Random(seed)
    programs = int(profile['num_programs'])
    level = int(profile['density_level'])
    target_percent = (6, 11, 16, 21, 26, 31, 36, 41, 46, 47)[level]
    exam_count = 40 + 10 * programs
    target_pairs = (target_percent * exam_count ** 2 + 100) // 200
    k = math.isqrt(exam_count)
    slots = k + 2

    ids = list(range(exam_count))
    rng.shuffle(ids)
    foundation = ids[:40]
    rng.shuffle(foundation)
    catalogs = []
    for p in range(programs):
        start = 40 * p // programs
        shared = [foundation[(start + j) % 40] for j in range(20)]
        catalogs.append(shared + ids[40 + 10 * p:50 + 10 * p])

    core_order = catalogs[0].copy()
    rng.shuffle(core_order)
    core = core_order[:k]
    core_ids = set(core)
    others = [e for e in ids if e not in core_ids]
    rng.shuffle(others)
    band = [0] * exam_count
    for index, e in enumerate(core + others):
        band[e] = index % k
    band_slot = rng.sample(range(slots), k)
    witness = {f'x_{e}_{t}': int(t == band_slot[band[e]])
               for e in range(exam_count) for t in range(slots)}

    blocks = [core[j:j + 2] for j in range(0, k, 2)]
    students = [left + right for left, right in combinations(blocks, 2)]
    seen = [set(map(int, row)) for row in _pair_counts(students, exam_count)]
    remaining = target_pairs - sum(len(row) for row in seen)
    for _ in range(20 * exam_count):
        if remaining == 0:
            break
        plan = _regular_plan(rng, rng.choice(catalogs), band)
        while len(plan) >= 2:
            extra = [[i, j] for i, j in _pairs(plan) if j not in seen[i]]
            if len(extra) <= remaining:
                students.append(plan)
                for i, j in extra:
                    seen[i].add(j)
                remaining -= len(extra)
                break
            plan.pop()

    for catalog in catalogs + [ids]:
        if remaining == 0:
            break
        order = catalog.copy()
        rng.shuffle(order)
        for a, b in combinations(order, 2):
            i, j = sorted([a, b])
            if band[i] != band[j] and j not in seen[i]:
                students.append([i, j])
                seen[i].add(j)
                remaining -= 1
                if remaining == 0:
                    break

    enrolled = {e for plan in students for e in plan}
    students.extend([e] for e in range(exam_count) if e not in enrolled)
    multi_exam = [plan for plan in students if len(plan) >= 2]
    student_floor = (4360 * exam_count + 130) // 261
    for _ in range(student_floor - len(students)):
        students.append(rng.choice(multi_exam).copy())
    counts = _pair_counts(students, exam_count)
    return {
        'num_exams': exam_count,
        'num_timeslots': slots,
        'num_students': len(students),
        'student_exams': students,
        'proximity_weights': [16, 8, 4, 2, 1],
        'conflict_density': 2 * sum(len(row) for row in counts) / exam_count ** 2,
        'program_catalogs': catalogs,
        'feasibility_witness': witness
    }


def build_model(data: dict) -> Model:
    model = Model('Toronto')
    exams = data['num_exams']
    slots = data['num_timeslots']
    students = data['num_students']
    counts = _pair_counts(data['student_exams'], exams)
    conflicts = [(i, int(j), shared) for i, row in enumerate(counts)
                 for j, shared in row.items()]
    x = [[model.addVar(name=f'x_{e}_{t}', vtype='B', lb=0, ub=1)
          for t in range(slots)] for e in range(exams)]
    for e, row in enumerate(x):
        model.addCons(quicksum(row) == 1, name=f'assignment_{e}')
    for i, j, _ in conflicts:
        for t in range(slots):
            model.addCons(x[i][t] + x[j][t] <= 1, name=f'conflict_{i}_{j}_{t}')
    cost = quicksum(
        (shared * weight / students) * (x[i][t] * x[j][t + d] + x[j][t] * x[i][t + d])
        for i, j, shared in conflicts
        for d, weight in enumerate(data['proximity_weights'], 1)
        for t in range(slots - d)
    )
    set_nonlinear_objective(model, cost, 'minimize')
    return model


def solution_from_model(data, values) -> dict:
    return {'exam_timeslot_assignment': [
        [values[f'x_{e}_{t}'] for t in range(data['num_timeslots'])]
        for e in range(data['num_exams'])
    ]}


def model_from_solution(data, solution) -> dict:
    assignment = solution['exam_timeslot_assignment']
    return {f'x_{e}_{t}': assignment[e][t] for e in range(data['num_exams'])
            for t in range(data['num_timeslots'])}
