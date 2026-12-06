import itertools
import random
import numpy as np

OBJECTIVE_SENSE = None
_TEAMS = ('Clem', 'Duke', 'FSU', 'GT', 'UMD', 'UNC', 'NCSt', 'UVA', 'Wake')
_RIVALS = (('Clem', 'GT'), ('Duke', 'UNC'), ('UMD', 'UVA'), ('NCSt', 'Wake'))
_FEB_PAIRS = (('Duke', 'GT'), ('Duke', 'Wake'), ('GT', 'UNC'), ('UNC', 'Wake'))
_MEETINGS = (('Duke', 'UNC', 11), ('Duke', 'UNC', 18), ('UNC', 'Clem', 2))
_BYES = (('Duke', 16), ('Wake', 1))
_FORBIDDEN = (('Wake', 17, 'H'), ('Clem', 18, 'A'), ('Duke', 18, 'A'), ('UMD', 18, 'A'), ('Wake', 18, 'A'), ('Clem', 1, 'A'), ('FSU', 1, 'A'), ('GT', 1, 'A'), ('Wake', 1, 'A'), ('FSU', 18, 'B'), ('NCSt', 18, 'B'), ('UNC', 1, 'B'))
_WINDOW_LIMITS = (4, 3, 5, 4)


def _mirror_dates():
    # All internal dates are zero-based, including the two published swaps.
    dates = list(range(18))
    dates[8], dates[10] = dates[10], dates[8]
    dates[7], dates[9] = dates[9], dates[7]
    return sorted(tuple(sorted((dates[i], dates[i + 9]))) for i in range(9))


def _integer(x):
    return isinstance(x, (int, np.integer)) and not isinstance(x, (bool, np.bool_))


def _sequence(x):
    return isinstance(x, (tuple, list))


def _array(x, shape):
    try:
        a = np.asarray(x, dtype=object)
    except (ValueError, TypeError, OverflowError):
        return None
    return a if a.shape == shape else None


def _numeric(x):
    return isinstance(x, (int, float, bool, np.integer, np.floating, np.bool_))


def _input_errors(data):
    if not isinstance(data, dict):
        return ['The instance must provide the ACC roster, rounds and television tables.']
    errors = []
    teams = data.get('teams')
    if not _integer(data.get('num_teams')) or data['num_teams'] != 9:
        errors.append('The ACC schedule requires nine teams.')
    if not (_sequence(teams) and len(teams) == 9 and all(isinstance(s, str) for s in teams) and set(teams) == set(_TEAMS)):
        errors.append('The team axis must identify each of the nine ACC schools once.')
    rounds = data.get('rounds')
    if not (_sequence(rounds) and len(rounds) == 18 and all(_integer(t) and t == i for i, t in enumerate(rounds, 1))):
        errors.append('The round axis must identify rounds 1 through 18 in chronological order.')
    for field in ('game_quality_weekday', 'game_quality_weekend'):
        table = _array(data.get(field), (9, 9))
        if table is None or any(not _numeric(table[i, j]) or table[i, j] not in (0, 1, 2) for i in range(9) for j in range(9) if i != j):
            errors.append(f'{field} must give a rating of 0, 1 or 2 for each host and distinct visitor.')
    return errors


def _windows(row, allowed, width):
    return sum(all(cell in allowed for cell in row[start:start + width]) for start in range(len(row) - width + 1))


def _triple_counts(row):
    return tuple(_windows(sequence, allowed, 3) for sequence in (row, row[1::2]) for allowed in ('HB', 'AB'))


def _pattern_errors(team, row):
    errors = []
    for label, sequence, totals, home_bye_limit in (('season', row, (8, 8, 2), 4), ('weekend', row[1::2], (4, 4, 1), 3)):
        for status, target in zip('HAB', totals):
            actual = sum(status in cell for cell in sequence)
            if actual != target:
                errors.append(f'{team} has {actual} {status} rounds in the {label} sequence. Exactly {target} are required.')
        for allowed, limit in (('A', 2), ('H', 2), ('AB', 3), ('HB', home_bye_limit)):
            if _windows(sequence, allowed, limit + 1):
                errors.append(f'{team} exceeds the limit of {limit} consecutive {allowed} rounds in the {label} sequence.')
    first_five = row[1:10:2]
    if sum(cell in ('H', 'B') for cell in first_five) < 2 or not any('H' in cell for cell in first_five):
        errors.append(f'{team} needs two home or bye dates, including a home game, in the first five weekends.')
    if all('A' in cell for cell in row[-2:]):
        errors.append(f'{team} plays away in both rounds of the final week.')
    return errors


def check_solution(data, solution):
    errors = _input_errors(data)
    if errors:
        return errors
    tensor = _array(solution.get('scheduled_game') if isinstance(solution, dict) else None, (9, 9, 18))
    if tensor is None:
        return ['scheduled_game must have shape [9][9][18] in host, visitor, chronological round order.']
    teams = data['teams']
    index = {name: i for i, name in enumerate(teams)}
    games = [set() for _ in range(18)]
    home = [[set() for _ in games] for _ in teams]
    away = [[set() for _ in games] for _ in teams]
    for h, v, t in np.ndindex(tensor.shape):
        value = tensor[h, v, t]
        if not _numeric(value) or value not in (0, 1):
            errors.append(f'The entry for {teams[h]} hosting {teams[v]} in round {t + 1} must be binary.')
        elif value == 1:
            if h == v:
                errors.append(f'{teams[h]} schedules a self-game in round {t + 1}.')
            else:
                games[t].add((h, v))
                home[h][t].add(v)
                away[v][t].add(h)
    for h, host in enumerate(teams):
        for v, visitor in enumerate(teams):
            if h != v:
                total = sum((h, v) in date for date in games)
                if total != 1:
                    errors.append(f'{host} hosts {visitor} {total} times. Exactly one visit is required.')
    rows = []
    for i, team in enumerate(teams):
        row = []
        for t in range(18):
            if len(home[i][t]) + len(away[i][t]) > 1:
                errors.append(f'{team} plays multiple games in round {t + 1}.')
            cell = ('H' if home[i][t] else '') + ('A' if away[i][t] else '')
            row.append(cell or 'B')
        rows.append(row)
        errors.extend(_pattern_errors(team, row))
    for t, date in enumerate(games):
        if len(date) != 4:
            errors.append(f'Round {t + 1} has {len(date)} games. Exactly four are required.')
        if sum(row[t] == 'B' for row in rows) != 1:
            errors.append(f'Round {t + 1} must have exactly one bye.')
    for t, u in _mirror_dates():
        reversed_return = {(v, h) for h, v in games[u]}
        for h, v in sorted(games[t] ^ reversed_return):
            errors.append(f'The {teams[h]} home fixture against {teams[v]} in round {t + 1} and its return in round {u + 1} disagree.')
        for team, row in zip(teams, rows):
            if (row[t] == 'B') != (row[u] == 'B'):
                errors.append(f'{team} has different bye status in mirror rounds {t + 1} and {u + 1}.')
    if sum(all('A' in cell for cell in row[:2]) for row in rows) > 1:
        errors.append('More than one team begins with two away games.')
    for team, t in _BYES:
        if rows[index[team]][t - 1] != 'B':
            errors.append(f'{team} requires a bye in round {t}.')
    for team, t, status in _FORBIDDEN:
        if status in rows[index[team]][t - 1]:
            errors.append(f'{team} has forbidden status {status} in round {t}.')

    def meet(a, b, t):
        i, j = index[a], index[b]
        return (i, j) in games[t] or (j, i) in games[t]

    for a, b in _RIVALS:
        if rows[index[a]][17] != 'B' and rows[index[b]][17] != 'B' and not meet(a, b, 17):
            errors.append(f'Active rivals {a} and {b} must meet in round 18.')
    for a, b, date in _MEETINGS:
        if not meet(a, b, date - 1):
            errors.append(f'{a} and {b} must meet in round {date}.')
    for a, b in _FEB_PAIRS:
        if not any(meet(a, b, t) for t in range(10, 18)):
            errors.append(f'{a} and {b} require a February meeting.')
    hosts = {index['Duke'], index['UNC']}
    opponents = hosts | {index['Wake']}
    for i, team in enumerate(teams):
        visits = [bool(away[i][t] & hosts) for t in range(18)]
        meetings = [bool((home[i][t] | away[i][t]) & opponents) for t in range(18)]
        for flags, width, description in ((visits, 2, 'visits to Duke or UNC'), (meetings, 3, 'games against Duke, UNC or Wake')):
            for t in range(19 - width):
                if all(flags[t:t + width]):
                    errors.append(f'{team} has consecutive {description} in rounds {t + 1} through {t + width}.')
    scores = []
    for t in range(10, 18):
        quality = data['game_quality_weekend' if t % 2 else 'game_quality_weekday']
        scores.append(sum(int(quality[h][v]) for h, v in games[t]))
    a_rounds = sum(s >= 2 for s in scores)
    bad_rounds = scores.count(0)
    if a_rounds < 3:
        errors.append(f'February has {a_rounds} A rounds. At least three are required.')
    if bad_rounds > 2:
        errors.append(f'February has {bad_rounds} bad rounds. At most two are allowed.')
    counts = [_triple_counts(row) for row in rows]
    labels = ('home-or-bye rounds', 'away-or-bye rounds', 'home-or-bye weekends', 'away-or-bye weekends')
    for values, limit, label in zip(zip(*counts), _WINDOW_LIMITS, labels):
        if sum(values) > limit:
            errors.append(f'There are {sum(values)} three-date windows of {label}. The limit is {limit}.')
    return errors


def solution_objective(data, solution):
    return 0.0


def check_objects(data):
    if not isinstance(data, dict):
        return ['The calendar rounds, mirror pairs and rival pairs require an instance dictionary.']
    errors = []
    fields = {}
    for field in ('rounds', 'weekend_rounds', 'mirror_pairs', 'rival_pairs', 'teams'):
        value = data.get(field)
        if not _sequence(value):
            errors.append(f'{field} is missing or is not a sequence. Its object conditions cannot be verified.')
            value = []
        fields[field] = value
    rounds = fields['rounds']
    valid_rounds = [int(t) for t in rounds if _integer(t) and 1 <= t <= 18]
    weekends = [int(t) for t in fields['weekend_rounds'] if _integer(t)]
    weekend_known = _sequence(data.get('weekend_rounds'))
    for pos, t in enumerate(rounds, 1):
        if not _integer(t) or not 1 <= t <= 18:
            errors.append(f'Calendar round at position {pos} has invalid identifier {t!r}.')
        elif t != pos or valid_rounds.count(t) != 1 or not weekend_known or weekends.count(t) != int(t % 2 == 0):
            errors.append(f'Calendar round {t} at position {pos} must occur once on its chronological weekday or weekend.')
    for t in range(1, 19):
        if t not in valid_rounds:
            errors.append(f'Calendar round {t} is missing from its competition week.')
    for t in fields['weekend_rounds']:
        if not _integer(t) or t not in valid_rounds:
            errors.append(f'Weekend designation {t!r} does not identify a calendar round.')

    pairs = fields['mirror_pairs']
    members = [int(t) for pair in pairs if _sequence(pair) and len(pair) == 2 for t in pair if _integer(t)]
    for pos, pair in enumerate(pairs, 1):
        label = f'Mirror pair {pos} {pair!r}'
        if not (_sequence(pair) and len(pair) == 2 and all(_integer(t) for t in pair)):
            errors.append(f'{label} needs two round identifiers to verify partition and day type.')
            errors.append(f'{label} lacks two round numbers of verifiable opposite parity.')
            continue
        a, b = pair
        if not (all(valid_rounds.count(t) == 1 and members.count(t) == 1 for t in pair) and weekend_known and sorted((weekends.count(a), weekends.count(b))) == [0, 1]):
            errors.append(f'{label} must use two unique calendar rounds, one weekday and one weekend, in the partition.')
        if a % 2 == b % 2:
            errors.append(f'{label} must have opposite round-number parity.')
    for t in range(1, 19):
        if t not in members:
            errors.append(f'Mirror partition omits round {t}.')

    pairs = fields['rival_pairs']
    teams = [s for s in fields['teams'] if isinstance(s, str)]
    members = [s for pair in pairs if _sequence(pair) and len(pair) == 2 for s in pair if isinstance(s, str)]
    for pos, pair in enumerate(pairs, 1):
        if not (_sequence(pair) and len(pair) == 2 and all(isinstance(s, str) and s in _TEAMS and s != 'FSU' and teams.count(s) == 1 and members.count(s) == 1 for s in pair)):
            errors.append(f'Rival pair {pos} {pair!r} needs two distinct participating schools other than FSU, each in exactly one pair.')
    if len(pairs) != 4:
        errors.append(f'The rivalry partition has {len(pairs)} pairs. Exactly four are required.')
    for team in _TEAMS:
        if team != 'FSU' and team not in members:
            errors.append(f'The rivalry partition omits {team}.')
    return errors


def _pattern_sets(mirrors, rng):
    # A bye in one leg fixes its return bye. Eight venue choices determine the rest.
    groups = []
    for bye in range(9):
        group = []
        for venues in itertools.product('HA', repeat=8):
            choices = iter(venues)
            cells = [''] * 18
            for k, (t, u) in enumerate(mirrors):
                c = 'B' if k == bye else next(choices)
                cells[t] = c
                cells[u] = {'H': 'A', 'A': 'H', 'B': 'B'}[c]
            row = ''.join(cells)
            if (row[0] == 'B' and row[16] == 'H') or (row[15] == 'B' and row[17] == 'A'):
                continue
            if _pattern_errors('Team', row):
                continue
            contributions = (int(row.startswith('AA')),) + _triple_counts(row) + tuple(int(row[t] == 'H') for t, u in mirrors)
            group.append((row, contributions))
        rng.shuffle(group)
        groups.append(group)
    rng.shuffle(groups)
    groups.sort(key=len)
    limits = (1,) + _WINDOW_LIMITS + (4,) * 9

    def extend(rows, totals):
        if len(rows) == 9:
            yield rows
            return
        remaining = 8 - len(rows)
        for row, contribution in groups[len(rows)]:
            new = tuple(a + b for a, b in zip(totals, contribution))
            if any(x > cap for x, cap in zip(new, limits)) or any(x + remaining < 4 for x in new[5:]):
                continue
            yield from extend(rows + (row,), new)

    yield from extend((), (0,) * len(limits))


def _timetables(rows, mirrors, rng):
    rounds = []
    for t, u in mirrors:
        hosts = [i for i, row in enumerate(rows) if row[t] == 'H']
        visitors = [i for i, row in enumerate(rows) if row[t] == 'A']
        options = []
        for order in itertools.permutations(visitors):
            games = tuple(zip(hosts, order))
            # Each unordered pair occupies one bit and can use only one mirror pair.
            mask = sum(1 << (9 * min(i, j) + max(i, j)) for i, j in games)
            options.append((mask, games))
        rng.shuffle(options)
        rounds.append((t, u, options))
    rng.shuffle(rounds)

    def extend(pending, chosen):
        if not pending:
            yield chosen
            return
        t, u, options = pending[0]
        for mask, games in options:
            rest = []
            for a, b, candidates in pending[1:]:
                compatible = [item for item in candidates if not (item[0] & mask)]
                if not compatible:
                    break
                rest.append((a, b, compatible))
            else:
                rest.sort(key=lambda item: len(item[2]))
                yield from extend(rest, chosen + ((t, u, games),))

    yield from extend(rounds, ())


def _assign_teams(rows, timetable, rng):
    opponent = [[-1] * 18 for _ in rows]
    for t, u, games in timetable:
        for i, j in games:
            for date in (t, u):
                opponent[i][date] = j
                opponent[j][date] = i
    duke = next(i for i, row in enumerate(rows) if row[15] == 'B')
    wake = next(i for i, row in enumerate(rows) if row[0] == 'B')
    unc = opponent[duke][17]
    if unc < 0:
        return
    clem = opponent[unc][1]
    fixed = {'Duke': duke, 'Wake': wake, 'UNC': unc, 'Clem': clem}
    if clem < 0 or len(set(fixed.values())) != 4:
        return
    for i, row in enumerate(rows):
        road = [row[t] == 'A' and j in (duke, unc) for t, j in enumerate(opponent[i])]
        strong = [j in (duke, unc, wake) for j in opponent[i]]
        if any(a and b for a, b in zip(road, road[1:])) or any(a and b and c for a, b, c in zip(strong, strong[1:], strong[2:])):
            return
    free_teams = [s for s in _TEAMS if s not in fixed]
    free_rows = [i for i in range(9) if i not in fixed.values()]
    rng.shuffle(free_rows)
    for order in itertools.permutations(free_rows):
        assignment = dict(fixed)
        assignment.update(zip(free_teams, order))
        if any(rows[assignment[s]][t - 1] == c for s, t, c in _FORBIDDEN):
            continue
        if any(assignment[b] not in opponent[assignment[a]][10:] for a, b in _FEB_PAIRS):
            continue
        if any(opponent[assignment[a]][17] not in (-1, assignment[b]) and opponent[assignment[b]][17] != -1 for a, b in _RIVALS):
            continue
        yield assignment


def random_solutions(data, seed, count):
    if count <= 0 or _input_errors(data):
        return []
    rng = random.Random(seed)
    mirrors = _mirror_dates()
    results = []
    for rows in _pattern_sets(mirrors, rng):
        for timetable in _timetables(rows, mirrors, rng):
            for assignment in _assign_teams(rows, timetable, rng):
                axis = {assignment[s]: i for i, s in enumerate(data['teams'])}
                tensor = [[[0] * 18 for _ in range(9)] for _ in range(9)]
                for t, u, games in timetable:
                    for host, visitor in games:
                        h, v = axis[host], axis[visitor]
                        tensor[h][v][t] = tensor[v][h][u] = 1
                candidate = {'scheduled_game': tensor}
                if not check_solution(data, candidate):
                    results.append(candidate)
                    if len(results) == count:
                        return results
    return results
