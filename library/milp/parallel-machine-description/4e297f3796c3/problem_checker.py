import math
import random

OBJECTIVE_SENSE = 'minimize'


def check_solution(data, solution):
    num_jobs = data['num_jobs']
    num_machines = data['num_machines']
    if not isinstance(solution, dict) or not isinstance(solution.get('job_sequences'), list):
        return ['Provide job_sequences as a list with one ordered list per machine.']

    sequences = solution['job_sequences']
    errors = []
    if len(sequences) != num_machines:
        errors.append(f'Expected {num_machines} machine sequences and received {len(sequences)}.')

    occurrences = [0] * num_jobs
    for machine, sequence in enumerate(sequences[:num_machines]):
        if not isinstance(sequence, list):
            errors.append(f'Machine {machine} requires an ordered list of jobs.')
            continue
        for position, job in enumerate(sequence):
            if type(job) is not int or not 0 <= job < num_jobs:
                errors.append(f'Machine {machine}, position {position} requires an integer job ID from 0 through {num_jobs - 1}.')
                continue
            occurrences[job] += 1

    for job, times in enumerate(occurrences):
        if times == 0:
            errors.append(f'Job {job} is missing from the machine sequences.')
        elif times > 1:
            errors.append(f'Job {job} occurs {times} times and must occur exactly once.')
    return errors


def solution_objective(data, solution):
    if check_solution(data, solution):
        return math.inf

    total = 0
    for machine, sequence in enumerate(solution['job_sequences']):
        completion = 0
        previous = None
        for job in sequence:
            if previous is not None:
                completion += data['setup_times'][machine][previous][job]
            completion += data['processing_times'][machine][job]
            total += data['job_weights'][job] * completion
            previous = job
    return float(total)


def random_solutions(data, seed, count):
    if count <= 0:
        return []
    rng = random.Random(seed)
    num_jobs = data['num_jobs']
    num_machines = data['num_machines']

    # Inserting job j among the earlier jobs and machine dividers gives m + j slots.
    remaining = math.prod(range(num_machines, num_machines + num_jobs))
    replacements = {}
    solutions = []
    for _ in range(min(count, remaining)):
        # Draw a schedule rank without replacement using a sparse shuffle.
        slot = rng.randrange(remaining)
        rank = replacements.get(slot, slot)
        remaining -= 1
        last_rank = replacements.pop(remaining, remaining)
        if slot != remaining:
            replacements[slot] = last_rank

        tokens = [None] * (num_machines - 1)
        for job in range(num_jobs):
            rank, position = divmod(rank, num_machines + job)
            tokens.insert(position, job)

        sequences = [[]]
        for token in tokens:
            if token is None:
                sequences.append([])
            else:
                sequences[-1].append(token)
        solutions.append({'job_sequences': sequences})
    return solutions
