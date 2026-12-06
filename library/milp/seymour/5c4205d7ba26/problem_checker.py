"""Solution checker for the set-covering problem of seymour.

A case is the patch of cells reached from its start by its length in cells along its axial step; it is covered when
at least one selected pattern is installed at one of those cells (row groups R1, R2, R3, by the number of distinct
patterns in the patch). Every case must be covered, and the objective is the number of selected patterns.
"""
import math
import random


OBJECTIVE_SENSE = 'minimize'
TOLERANCE = 1e-6


def _integer(value):
    if value is None or isinstance(value, (str, bytes)):
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(number) or abs(number - round(number)) > TOLERANCE:
        return None
    return int(round(number))


def _patches(data):
    """The distinct pattern IDs installed in each case's patch."""
    atlas = data['atlas']
    patches = []
    for case in data['cases']:
        ids = set()
        for t in range(int(case['length'])):
            u = case['u'] + t * case['du']
            v = case['v'] + t * case['dv']
            if 0 <= v < len(atlas) and 0 <= u < len(atlas[v]):
                ids.add(atlas[v][u])
        patches.append(sorted(ids))
    return patches


def _selected(data, solution):
    raw = solution.get('selected_patterns') if isinstance(solution, dict) else None
    if not isinstance(raw, (list, tuple)):
        return None, ['selected_patterns must be a list of catalogue IDs.']
    n = len(data['catalogue'])
    issues = []
    chosen = set()
    for value in raw:
        j = _integer(value)
        if j is None or not 1 <= j <= n:
            issues.append(f'selected_patterns entry {value!r} must be a catalogue ID in 1..{n}.')
        elif j in chosen:
            issues.append(f'Pattern {j} is selected more than once.')
        else:
            chosen.add(j)
    return chosen, issues


def check_solution(data, solution):
    chosen, issues = _selected(data, solution)
    if chosen is None:
        return issues
    for i, patch in enumerate(_patches(data), 1):
        if not any(j in chosen for j in patch):
            issues.append(f'Case {i} is not covered: none of its patterns {patch} is selected.')
    return issues


def solution_objective(data, solution):
    chosen, issues = _selected(data, solution)
    if issues:
        raise ValueError('The objective needs distinct valid catalogue IDs.')
    return float(len(chosen))


def random_solutions(data, seed, count):
    if count <= 0:
        return []
    rng = random.Random(seed)
    patches = _patches(data)
    if any(not patch for patch in patches):
        return []
    covering = {}
    for i, patch in enumerate(patches):
        for j in patch:
            covering.setdefault(j, []).append(i)
    solutions = []
    seen = set()
    for _ in range(5 * count):
        if len(solutions) >= count:
            break
        order = list(range(len(patches)))
        rng.shuffle(order)
        greedy = rng.random()
        chosen = set()
        for i in order:
            if any(j in chosen for j in patches[i]):
                continue
            if rng.random() < greedy:
                pick = max(patches[i], key=lambda j: (len(covering[j]), rng.random()))
            else:
                pick = rng.choice(patches[i])
            chosen.add(pick)
        hits = [0] * len(patches)
        for j in chosen:
            for i in covering[j]:
                hits[i] += 1
        spare = sorted(chosen)
        rng.shuffle(spare)
        for j in spare:
            if rng.random() < 0.8 and all(hits[i] > 1 for i in covering[j]):
                chosen.discard(j)
                for i in covering[j]:
                    hits[i] -= 1
        key = tuple(sorted(chosen))
        if key in seen:
            continue
        candidate = {'selected_patterns': list(key)}
        if check_solution(data, candidate):
            continue
        seen.add(key)
        solutions.append(candidate)
    return solutions
