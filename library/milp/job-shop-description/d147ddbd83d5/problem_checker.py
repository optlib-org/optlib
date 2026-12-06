import math
import random
from collections import defaultdict
from itertools import combinations


OBJECTIVE_SENSE = 'minimize'
ABS_TOL = 1e-6
REL_TOL = 1e-6


def _leq(left, right):
    return left <= right or left - right <= ABS_TOL + REL_TOL * max(abs(left), abs(right))


def _number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def _integer(value):
    return isinstance(value, int) and not isinstance(value, bool)


def _sequence(value):
    return isinstance(value, (list, tuple))


def check_objects(data):
    if not isinstance(data, dict):
        return ['The instance must contain jobs, operations and a machine count.']
    errors = []
    machines = data.get('num_machines')
    valid_count = _integer(machines) and machines >= 0
    if not valid_count:
        errors.append('num_machines must be a nonnegative integer.')
    operations = data.get('operations')
    if not _sequence(operations):
        errors.append('operations must be an indexed sequence of records.')
        operations = ()
    for a, record in enumerate(operations):
        op = record if isinstance(record, dict) else {}
        machine = op.get('machine_id')
        if not valid_count or not _integer(machine) or not 0 <= machine < machines:
            errors.append(f'Operation {a} must designate one machine in the instance.')
        duration = op.get('processing_time')
        if not _number(duration) or duration <= 0:
            errors.append(f'Operation {a} must have a finite positive processing time.')
    jobs = data.get('jobs')
    if not _sequence(jobs):
        errors.append('jobs must be an indexed sequence of jobs.')
        jobs = ()
    memberships = [[] for _ in operations]
    for j, job in enumerate(jobs):
        if not _sequence(job) or not job:
            errors.append(f'Job {j} must specify a nonempty ordered sequence of operations.')
            continue
        for position, a in enumerate(job):
            if not _integer(a) or not 0 <= a < len(operations):
                errors.append(f'Job {j} has an invalid operation reference at position {position}.')
            else:
                memberships[a].append(j)
    for a, owners in enumerate(memberships):
        if not owners:
            errors.append(f'Operation {a} is missing from all jobs.')
        elif len(owners) > 1:
            errors.append(f'Operation {a} must occur exactly once across the job sequences. Its entries belong to jobs {owners}.')
    return errors


def _machine_layout(data):
    owners = [None] * len(data['operations'])
    for j, job in enumerate(data['jobs']):
        for a in job:
            owners[a] = j
    groups = defaultdict(list)
    for a, op in enumerate(data['operations']):
        groups[op['machine_id']].append(a)
    pairs = sorted((a, b) for group in groups.values() for a, b in combinations(group, 2) if owners[a] != owners[b])
    return groups, pairs


def _vector(solution, field, size, errors):
    values = solution.get(field)
    if not _sequence(values):
        errors.append(f'{field} must be a sequence with {size} entries.')
        return ()
    if len(values) != size:
        errors.append(f'{field} has {len(values)} entries and requires {size}.')
    return values


def _bit(value):
    if isinstance(value, bool):
        return int(value)
    if _number(value):
        for bit in (0, 1):
            if _leq(bit, value) and _leq(value, bit):
                return bit
    return None


def check_solution(data, solution):
    errors = check_objects(data)
    if errors:
        return errors
    if not isinstance(solution, dict):
        return ['The solution must be a record containing start_times, precedes_on_machine and makespan.']
    operations = data['operations']
    groups, pairs = _machine_layout(data)
    horizon = sum(op['processing_time'] for op in operations)
    values = _vector(solution, 'start_times', len(operations), errors)
    orders = _vector(solution, 'precedes_on_machine', len(pairs), errors)
    starts = [None] * len(operations)
    ends = [None] * len(operations)
    for a, (op, start) in enumerate(zip(operations, values)):
        if not _number(start):
            errors.append(f'Operation {a} must have a finite numeric start time.')
            continue
        duration = op['processing_time']
        starts[a] = start
        ends[a] = start + duration
        if not _leq(0, start):
            errors.append(f'Operation {a} starts before time zero.')
        if not _leq(start, horizon - duration):
            errors.append(f'Operation {a} starts too late to finish by the horizon {horizon}.')
    makespan = solution.get('makespan')
    valid_makespan = _number(makespan)
    if not valid_makespan:
        errors.append('makespan must be a finite number.')
    elif not (_leq(0, makespan) and _leq(makespan, horizon)):
        errors.append(f'makespan must lie between zero and the horizon {horizon}.')
    for j, job in enumerate(data['jobs']):
        for a, b in zip(job, job[1:]):
            if ends[a] is not None and starts[b] is not None and not _leq(ends[a], starts[b]):
                errors.append(f'Job {j} starts operation {b} before operation {a} finishes.')
        last = job[-1]
        if valid_makespan and ends[last] is not None and not _leq(ends[last], makespan):
            errors.append(f'makespan is below the completion time of job {j}, operation {last}.')
    for machine, group in groups.items():
        for a, b in combinations(group, 2):
            if starts[a] is None or starts[b] is None:
                continue
            if not (_leq(ends[a], starts[b]) or _leq(ends[b], starts[a])):
                errors.append(f'Operations {a} and {b} overlap on machine {machine}.')
    for (a, b), value in zip(pairs, orders):
        bit = _bit(value)
        if bit is None:
            errors.append(f'The machine order for operations {a} and {b} must be binary.')
            continue
        first, second = (a, b) if bit else (b, a)
        if ends[first] is not None and starts[second] is not None and not _leq(ends[first], starts[second]):
            errors.append(f'The machine order requires operation {first} to finish by the start of operation {second}.')
    return errors


def solution_objective(data, solution):
    return float(solution['makespan'])


def random_solutions(data, seed, count):
    if count <= 0 or check_objects(data):
        return []
    rng = random.Random(seed)
    operations = data['operations']
    jobs = data['jobs']
    _, pairs = _machine_layout(data)
    horizon = sum(op['processing_time'] for op in operations)
    tickets = [j for j, job in enumerate(jobs) for _ in job]
    results = []
    seen = set()
    for _ in range(max(20, 10 * count)):
        rng.shuffle(tickets)
        position = [0] * len(jobs)
        job_ready = [0] * len(jobs)
        machine_ready = defaultdict(int)
        starts = [0] * len(operations)
        rank = [0] * len(operations)
        last = None
        for step, j in enumerate(tickets):
            a = jobs[j][position[j]]
            op = operations[a]
            machine = op['machine_id']
            starts[a] = max(job_ready[j], machine_ready[machine])
            end = starts[a] + op['processing_time']
            job_ready[j] = machine_ready[machine] = end
            position[j] += 1
            rank[a] = step
            last = a
        orders = [int(rank[a] < rank[b]) for a, b in pairs]
        key = (tuple(starts), tuple(orders))
        if key in seen:
            if last is None:
                break
            duration = operations[last]['processing_time']
            room = horizon - (starts[last] + duration)
            if room <= 0:
                continue
            delay = room * (1.0 - rng.random())
            starts[last] = min(horizon - duration, starts[last] + delay)
            key = (tuple(starts), tuple(orders))
            if key in seen:
                continue
        makespan = max((starts[job[-1]] + operations[job[-1]]['processing_time'] for job in jobs), default=0)
        candidate = {'start_times': starts, 'precedes_on_machine': orders, 'makespan': makespan}
        if not check_solution(data, candidate):
            seen.add(key)
            results.append(candidate)
        if len(results) == count or len(jobs) <= 1:
            break
    return results
