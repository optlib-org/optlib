import random
from collections import Counter


OBJECTIVE_SENSE = 'minimize'


def _array(value):
    return isinstance(value, (list, tuple))


def _integer(value):
    return isinstance(value, int) and not isinstance(value, bool)


def _venue_bit(value):
    if not isinstance(value, (int, float)) or not -1 <= value <= 2:
        return None
    for bit in (0, 1):
        tolerance = 1e-6 + 1e-6 * max(abs(value), bit)
        if abs(value - bit) <= tolerance:
            return bit
    return None


def check_objects(data):
    errors = []
    fields = data if isinstance(data, dict) else {}
    n = fields.get('num_teams')
    games = fields.get('games')
    schedule = fields.get('schedule')
    known_league = _integer(n) and n >= 2
    if not known_league or n % 2:
        errors.append('The timetable requires an even integer number of teams of at least two.')

    pairs = {}
    if not _array(games):
        errors.append('The games array is missing or malformed, so the scheduled opponents cannot be checked.')
    else:
        if known_league and len(games) != n * (n - 1) // 2:
            errors.append('The games array must contain one game ID for every unordered pair of league teams.')
        for game_id, game in enumerate(games):
            if not (_array(game) and len(game) == 2 and known_league
                    and all(_integer(t) and 1 <= t <= n for t in game)
                    and game[0] != game[1]):
                errors.append(f'Game {game_id} requires two distinct, identifiable league teams.')
                continue
            lower, higher = sorted(game)
            pairs[game_id] = (lower, higher)
            preceding = (lower - 1) * (2 * n - lower) // 2
            expected_id = preceding + higher - lower - 1
            if game[0] != lower or game_id != expected_id:
                errors.append(f'Game {game_id} must list the lower team first and occupy the lexicographic ID {expected_id} for teams {lower} and {higher}.')

    if not _array(schedule):
        errors.append('The timetable needs a chronological week array to establish the season length.')
        errors.append('The timetable lacks the weekly games needed to verify team appearances and season pairings.')
        return errors
    if not known_league or len(schedule) != n - 1:
        errors.append('The timetable must span exactly one fewer week than there are league teams.')

    meetings = Counter()
    unresolved = False
    for week_number, week in enumerate(schedule, start=1):
        if not _array(week):
            errors.append(f'Timetable week {week_number} lacks a game list to verify one appearance per team.')
            unresolved = True
            continue
        appearances = Counter()
        invalid_refs = []
        for position, game_id in enumerate(week):
            if not _integer(game_id) or game_id not in pairs:
                invalid_refs.append(position)
                continue
            pair = pairs[game_id]
            appearances.update(pair)
            meetings[pair] += 1
        if invalid_refs:
            unresolved = True
            errors.append(f'Timetable week {week_number} contains unresolved games at positions {invalid_refs}.')
        if (not known_league or invalid_refs or len(appearances) != n
                or any(total != 1 for total in appearances.values())):
            errors.append(f'Timetable week {week_number} must account for every team exactly once.')

    if (not known_league or unresolved or len(meetings) != n * (n - 1) // 2
            or any(total != 1 for total in meetings.values())):
        errors.append('The timetable must account for exactly one meeting of every unordered pair during the season.')
    return errors


def check_solution(data, solution):
    errors = check_objects(data)
    values = solution.get('lower_team_home') if isinstance(solution, dict) else None
    if not _array(values):
        errors.append('The solution requires a lower_team_home list indexed by game ID.')
        return errors
    n = data.get('num_teams') if isinstance(data, dict) else None
    if _integer(n) and n >= 2:
        expected = n * (n - 1) // 2
        if len(values) != expected:
            errors.append(f'Expected {expected} venue assignments, one per fixed game, and received {len(values)}.')
    for game_id, value in enumerate(values):
        if _venue_bit(value) is None:
            errors.append(f'Game {game_id} requires a binary venue assignment to select one home team and one away team.')
    return errors


def solution_objective(data, solution):
    errors = check_solution(data, solution)
    if errors:
        raise ValueError('\n'.join(errors))
    bits = [_venue_bit(value) for value in solution['lower_team_home']]
    last_home = [None] * (data['num_teams'] + 1)
    breaks = 0
    for week in data['schedule']:
        for game_id in week:
            lower, higher = data['games'][game_id]
            lower_home = bits[game_id]
            higher_home = 1 - lower_home
            breaks += last_home[lower] == lower_home
            breaks += last_home[higher] == higher_home
            last_home[lower] = lower_home
            last_home[higher] = higher_home
    return float(breaks)


def random_solutions(data, seed, count):
    if count <= 0 or check_objects(data):
        return []
    rng = random.Random(seed)
    game_count = len(data['games'])
    space = 1 << game_count
    full_mask = space - 1
    remaining_pairs = space // 2
    target = min(count, space)
    solutions = []
    swaps = {}
    while len(solutions) < target:
        # One representative per complementary pair has its highest bit clear.
        slot = rng.randrange(remaining_pairs)
        representative = swaps.get(slot, slot)
        remaining_pairs -= 1
        swaps[slot] = swaps.get(remaining_pairs, remaining_pairs)
        swaps.pop(remaining_pairs, None)
        first = representative ^ (full_mask if rng.getrandbits(1) else 0)
        for mask in (first, first ^ full_mask):
            bits = [int(digit) for digit in format(mask, f'0{game_count}b')]
            solutions.append({'lower_team_home': bits})
            if len(solutions) == target:
                break
    return solutions
