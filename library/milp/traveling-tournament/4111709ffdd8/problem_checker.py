import math
import random


OBJECTIVE_SENSE = 'minimize'


def _sequence(value):
    return isinstance(value, (list, tuple))


def _integer(value):
    if type(value) is int:
        return value
    if type(value) is float and value.is_integer():
        return int(value)
    return None


def _team_count(data):
    return _integer(data.get('num_teams')) if isinstance(data, dict) else None


def check_objects(data):
    errors = []
    n = _team_count(data)
    if n is None or n < 0 or n % 2:
        errors.append('Team count num_teams must be an even nonnegative integer.')

    matrix = data.get('venue_distances') if isinstance(data, dict) else None
    if not _sequence(matrix):
        errors.append('Venue distance matrix venue_distances is missing or malformed. Its dimensions and integer metric conditions cannot be verified.')
        return errors

    size = n if n is not None and n >= 0 else len(matrix)
    if n is None or n < 0 or len(matrix) != size or any(not _sequence(row) or len(row) != size for row in matrix):
        errors.append('Venue distance matrix venue_distances must have one row and one column for each team.')

    issues = {}
    values = []
    for i in range(size):
        row = matrix[i] if i < len(matrix) and _sequence(matrix[i]) else ()
        numeric_row = []
        for j in range(size):
            value = row[j] if j < len(row) else None
            whole = _integer(value)
            if whole is not None:
                value = whole
            else:
                issues.setdefault('integer', f'Entry [{i}][{j}] must be a finite integer.')
                if type(value) is not float or not math.isfinite(value):
                    value = None
            numeric_row.append(value)
            if i == j and value != 0:
                issues.setdefault('diagonal', f'Entry [{i}][{j}] must have a known value of zero.')
            if i != j and (value is None or value <= 0):
                issues.setdefault('positive', f'Entry [{i}][{j}] must have a known positive value.')
        values.append(numeric_row)

    for i in range(size):
        for j in range(i + 1, size):
            forward, backward = values[i][j], values[j][i]
            if forward is None or backward is None or forward != backward:
                issues.setdefault('symmetry', f'Symmetry requires known equal distances for {i} to {j} and {j} to {i}.')

    for i in range(size):
        for j in range(size):
            for k in range(size):
                direct, first, second = values[i][j], values[i][k], values[k][j]
                if direct is None or first is None or second is None:
                    issues['triangle'] = f'The triangle inequality from {i} to {j} via {k} cannot be checked because a distance is missing or nonnumeric.'
                    break
                if direct > first + second:
                    issues['triangle'] = f'The distance from {i} to {j} exceeds the distance via {k}.'
                    break
            if 'triangle' in issues:
                break
        if 'triangle' in issues:
            break
    errors.extend('Venue distance matrix venue_distances. ' + message for message in issues.values())
    return errors


def _active(solution, field, bounds, errors):
    rows = solution.get(field) if isinstance(solution, dict) else None
    if not _sequence(rows):
        errors.append(f'{field} must be a list of active indices.')
        return set()
    active = set()
    for position, row in enumerate(rows):
        if not _sequence(row) or len(row) != len(bounds):
            errors.append(f'{field} entry {position} must contain {len(bounds)} indices.')
            continue
        key = tuple(_integer(x) for x in row)
        if any(x is None or x < low or x > high for x, (low, high) in zip(key, bounds)):
            errors.append(f'{field} entry {position} has an index outside its domain: {row!r}.')
            continue
        if field == 'hosted_game' and key[0] == key[1]:
            errors.append(f'Team {key[0]} plays itself in slot {key[2]}.')
            continue
        active.add(key)
    return active


def _schedule(n, solution, errors):
    slots = 2 * (n - 1)
    teams = (0, n - 1)
    games = _active(solution, 'hosted_game', (teams, teams, (1, slots)), errors)
    appearances = [[[] for _ in range(slots)] for _ in range(n)]
    meetings = [[0] * n for _ in range(n)]
    for home, visitor, slot in sorted(games):
        appearances[home][slot - 1].append((visitor, home))
        appearances[visitor][slot - 1].append((home, home))
        meetings[home][visitor] += 1
    return appearances, meetings


def _routes(appearances):
    routes = []
    for team, slots in enumerate(appearances):
        venues = [games[0][1] if len(games) == 1 else None for games in slots]
        routes.append([team] + venues + [team])
    return routes


def check_solution(data, solution):
    n = _team_count(data)
    if n is None or n < 1 or n % 2:
        return ['The tournament requires an even team count with a nonnegative number of slots.']
    slots = 2 * (n - 1)
    errors = []
    appearances, meetings = _schedule(n, solution, errors)
    for home in range(n):
        for visitor in range(n):
            if home != visitor and meetings[home][visitor] != 1:
                errors.append(f'Team {home} hosts team {visitor} {meetings[home][visitor]} times. Exactly one game is required.')

    for team, season in enumerate(appearances):
        previous_opponents = set()
        home_run = away_run = 0
        for slot, games in enumerate(season, 1):
            if len(games) != 1:
                errors.append(f'Team {team} has {len(games)} games in slot {slot}. Exactly one is required.')
            opponents = {opponent for opponent, venue in games}
            for opponent in sorted(previous_opponents & opponents):
                if team < opponent:
                    errors.append(f'Teams {team} and {opponent} meet in successive slots {slot - 1} and {slot}.')
            previous_opponents = opponents
            home_run = home_run + 1 if any(venue == team for _, venue in games) else 0
            away_run = away_run + 1 if any(venue != team for _, venue in games) else 0
            if home_run == 4:
                errors.append(f'Team {team} plays four consecutive home games in slots {slot - 3} through {slot}.')
            if away_run == 4:
                errors.append(f'Team {team} plays four consecutive away games in slots {slot - 3} through {slot}.')

    teams = (0, n - 1)
    legs = _active(solution, 'travel_leg', (teams, (0, slots), teams, teams), errors)
    recorded = {}
    for team, transition, origin, destination in legs:
        recorded.setdefault((team, transition), []).append((origin, destination))
    for team, route in enumerate(_routes(appearances)):
        for transition, (origin, destination) in enumerate(zip(route, route[1:])):
            moves = recorded.get((team, transition), ())
            if len(moves) != 1:
                errors.append(f'Team {team} has {len(moves)} active legs at transition {transition}. Exactly one is required.')
            for u, v in sorted(moves):
                if (origin is not None and u != origin) or (destination is not None and v != destination):
                    expected_u = str(origin) if origin is not None else 'an undetermined game venue'
                    expected_v = str(destination) if destination is not None else 'an undetermined game venue'
                    errors.append(f'Team {team} records {u} to {v} at transition {transition}. Its itinerary requires {expected_u} to {expected_v}.')
    return errors


def solution_objective(data, solution):
    n = _team_count(data)
    if n is None or n < 1 or n % 2:
        raise ValueError('An even positive team count is required to score a tournament.')
    errors = []
    appearances, _ = _schedule(n, solution, errors)
    routes = _routes(appearances)
    if errors or any(None in route for route in routes):
        raise ValueError('Travel distance requires a well-defined game venue for every team in every slot.')
    distances = data['venue_distances']
    return float(sum(distances[u][v] for route in routes for u, v in zip(route, route[1:])))


def _circle_season(n, rng):
    labels = list(range(n))
    rng.shuffle(labels)
    m = n - 1
    first = []
    pivot_phase = rng.randrange(2)
    side_phase = rng.randrange(2)
    for center in range(m):
        pivot = (labels[m], labels[center])
        games = [pivot if (center + pivot_phase) % 2 else pivot[::-1]]
        for offset in range(1, n // 2):
            pair = (labels[(center + offset) % m], labels[(center - offset) % m])
            games.append(pair if (offset + side_phase) % 2 else pair[::-1])
        first.append(games)
    # Opening the return half with the last two rounds in their original order
    # bounds any run that crosses the midpoint and avoids a repeated opponent.
    second = [[(v, h) for h, v in games] for games in first[-2:] + first[:-2]]
    season = first + second
    if rng.randrange(2):
        season.reverse()
    return season


def _encode(n, season):
    games = []
    legs = []
    previous = list(range(n))
    for transition, round_games in enumerate(season):
        for home, visitor in round_games:
            games.append([home, visitor, transition + 1])
            for team in (home, visitor):
                legs.append([team, transition, previous[team], home])
                previous[team] = home
    legs.extend([team, len(season), previous[team], team] for team in range(n))
    return {'hosted_game': games, 'travel_leg': legs}


def random_solutions(data, seed, count):
    n = _team_count(data)
    if count <= 0 or n is None or n < 4 or n % 2:
        return []
    rng = random.Random(seed)
    results = []
    seen = set()
    for _ in range(10 * count):
        season = _circle_season(n, rng)
        # Try a change in round order for additional schedule diversity.
        a, b = rng.sample(range(len(season)), 2)
        changed = season.copy()
        changed[a], changed[b] = changed[b], changed[a]
        for rounds in (changed, season):
            key = tuple(tuple(sorted(games)) for games in rounds)
            if key in seen:
                continue
            candidate = _encode(n, rounds)
            if not check_solution(data, candidate):
                results.append(candidate)
                seen.add(key)
                break
        if len(results) == count:
            break
    return results
