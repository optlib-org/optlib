import math
import random

OBJECTIVE_SENSE = 'minimize'


def check_solution(data, solution):
    m = data['num_agents']
    n = data['num_jobs']
    if not isinstance(solution, dict) or 'assignment' not in solution:
        return ['The solution must contain an assignment matrix.']
    matrix = solution['assignment']
    if not isinstance(matrix, (list, tuple)) or len(matrix) != m:
        return [f'The assignment matrix must have {m} agent rows.']
    errors = []
    for i, row in enumerate(matrix):
        if not isinstance(row, (list, tuple)) or len(row) != n:
            errors.append(f'Agent {i + 1} must have {n} assignment entries.')
    if errors:
        return errors

    totals = [0] * n
    complete = [True] * n
    consumption = data['resource_consumption']
    for i, row in enumerate(matrix):
        load = 0
        complete_row = True
        for j, value in enumerate(row):
            numeric = isinstance(value, int) or (isinstance(value, float) and math.isfinite(value))
            if not numeric or value not in (0, 1):
                errors.append(f'The assignment for agent {i + 1} and job {j + 1} must be binary.')
            if numeric:
                totals[j] += value
                load += consumption[i][j] * value
            else:
                complete[j] = False
                complete_row = False
        capacity = data['agent_capacities'][i]
        if complete_row and load > capacity:
            errors.append(f'Agent {i + 1} uses {load} resource units and has capacity {capacity}.')
    for j in range(n):
        if complete[j] and totals[j] != 1:
            errors.append(f'Job {j + 1} must be assigned to exactly one agent. Its assignment entries sum to {totals[j]}.')
    return errors


def solution_objective(data, solution):
    costs = data['assignment_costs']
    matrix = solution['assignment']
    return float(sum(costs[i][j] * matrix[i][j]
                     for i in range(data['num_agents'])
                     for j in range(data['num_jobs'])))


def random_solutions(data, seed, count):
    if count <= 0:
        return []
    rng = random.Random(seed)
    m = data['num_agents']
    n = data['num_jobs']
    usage = data['resource_consumption']
    capacities = data['agent_capacities']
    results = []
    seen = set()

    def record(owners):
        key = tuple(owners)
        if key in seen:
            return
        matrix = [[0] * n for _ in range(m)]
        for j, i in enumerate(owners):
            matrix[i][j] = 1
        candidate = {'assignment': matrix}
        if not check_solution(data, candidate):
            seen.add(key)
            results.append(candidate)

    if n == 0:
        record([])
        return results
    eligible = [[i for i in range(m) if usage[i][j] <= capacities[i]] for j in range(n)]
    if any(not agents for agents in eligible):
        return []

    # Try constrained jobs early. Randomize ties and agent choices on each restart.
    stalls = 0
    first_pass = True
    while len(results) < count and stalls < 12:
        start_count = len(results)
        order = list(range(n))
        rng.shuffle(order)
        order.sort(key=lambda j: len(eligible[j]))
        remaining = list(capacities)
        owners = [-1] * n

        def choices(j):
            agents = [i for i in eligible[j] if usage[i][j] <= remaining[i]]
            rng.shuffle(agents)
            return iter(agents)

        # Each stack frame holds the untried agents for one job at its current prefix.
        stack = [choices(order[0])]
        budget = 4 * n + 512
        batch = min(8, max(1, (count - start_count + 3) // 4))
        while stack and budget > 0 and len(results) - start_count < batch:
            budget -= 1
            depth = len(stack) - 1
            j = order[depth]
            i = next(stack[-1], None)
            if i is None:
                stack.pop()
                if stack:
                    parent_job = order[depth - 1]
                    parent_agent = owners[parent_job]
                    remaining[parent_agent] += usage[parent_agent][parent_job]
                    owners[parent_job] = -1
                continue
            owners[j] = i
            if depth + 1 == n:
                record(owners)
                continue
            remaining[i] -= usage[i][j]
            stack.append(choices(order[depth + 1]))

        if not stack:
            break
        if first_pass and len(results) < count:
            # The synthetic generator sizes capacities from a cyclic allocation.
            record([j % m for j in range(n)])
        first_pass = False
        stalls = stalls + 1 if len(results) == start_count else 0
    return results
