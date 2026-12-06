import random
from pyscipopt import Model, quicksum


parameter_schema = [{'name': 'additional_listings', 'type': 'integer', 'default': 6, 'minimum': 0, 'maximum': 64, 'role': 'size', 'description': 'Number of additional directed, day-specific television listings.'}]

DATA_FIELDS = {
    'num_teams': 'Number of participating ACC schools.',
    'teams': 'School identifiers in zero-based team index order, also used for both television table axes.',
    'rounds': 'One-based round identifiers in chronological order, two rounds per week.',
    'weekend_rounds': 'One-based weekend round identifiers in chronological order.',
    'february_rounds': 'One-based round identifiers in the February broadcast evaluation period.',
    'mirror_pairs': 'Records [first round, return round] in first-round order, using one-based round identifiers.',
    'rival_pairs': 'Unordered pairs of school identifiers designating traditional rivals.',
    'required_games': 'Records [school, opponent, round] for required meetings at either venue.',
    'february_pairs': 'Unordered pairs of school identifiers requiring a February meeting.',
    'required_byes': 'Records [school, round] requiring that school to have the bye.',
    'forbidden_statuses': 'Records [school, round, status] forbidding home (H), away (A) or bye (B).',
    'consecutive_visit_opponents': 'School identifiers subject to the two-round road-visit limit.',
    'consecutive_game_opponents': 'School identifiers subject to the three-round opponent limit at either venue.',
    'game_quality_weekday': 'Weekday points per game indexed [host][visitor], with A=2, B=1, unlisted=0 and diagonal zero.',
    'game_quality_weekend': 'Weekend points per game indexed [host][visitor], with A=2, B=1, unlisted=0 and diagonal zero.',
    'broadcast_plan': 'Audience[day][team] gives dimensionless audience weights. Recovered records are [host, visitor, weekday points, weekend points], showcases are [round, host, visitor, points], and additional records are [day, host, visitor, points]. Team indices are zero-based, day 0 is weekday and day 1 is weekend.'
}

SOLUTION_FIELDS = {'scheduled_game': 'Binary array [host][visitor][chronological round position], all indices zero-based. One schedules the visitor at the host. Diagonal entries are zero.'}

# Each row lists the four [host, visitor] games on the first date of a mirror pair.
_TEMPLATE = [
    [[0,4],[1,6],[2,5],[3,7]],
    [[0,5],[4,1],[6,2],[7,8]],
    [[1,0],[4,7],[5,3],[8,2]],
    [[2,1],[3,8],[5,4],[7,6]],
    [[0,2],[4,3],[6,5],[8,1]],
    [[1,7],[3,2],[6,0],[8,4]],
    [[0,8],[2,4],[3,6],[7,5]],
    [[0,7],[1,3],[4,6],[8,5]],
    [[3,0],[5,1],[6,8],[7,2]]
]


def _name(family, *indices):
    return '_'.join([family] + [str(i) for i in indices])


def _empty_games(d):
    n = d['num_teams']
    return [[[0] * len(d['rounds']) for j in range(n)] for i in range(n)]


def _broadcast(d, games, rng, count):
    n = d['num_teams']
    weekend = d['weekend_rounds']
    recovered = [[rng.choice(range(1, n)), 0, 1, 2]]
    duke_hosts = sorted(rng.sample(range(2, n), 5))
    for h, scores in zip(duke_hosts, [[1,1],[2,2],[0,2],[1,1],[1,1]]):
        recovered.append([h, 1, scores[0], scores[1]])
    audience = [[rng.uniform(1, 2) for i in range(n)] for day in range(2)]
    showcases = []
    for index, t in enumerate(rng.sample(d['february_rounds'], 6)):
        day = int(t in weekend)
        choices = [[h, v] for h in range(n) for v in range(3, n) if games[h][v][t-1]]
        weights = [audience[day][h] * audience[day][v] for h, v in choices]
        h, v = rng.choices(choices, weights=weights, k=1)[0]
        showcases.append([t, h, v, 2 if index < 3 else 1])
    reserved = [[int(t in weekend), h, v] for t, h, v, points in showcases]
    pool = [[day, h, v] for day in range(2) for h in range(n) for v in range(3, n) if h != v and [day, h, v] not in reserved]
    weights = []
    schools = d['teams']
    for day, h, v in pool:
        rivals = [schools[h], schools[v]] in d['rival_pairs'] or [schools[v], schools[h]] in d['rival_pairs']
        weights.append(audience[day][h] * audience[day][v] * (2 if rivals else 1))
    additional = []
    for slot in range(count):
        index = rng.choices(range(len(pool)), weights=weights, k=1)[0]
        day, h, v = pool.pop(index)
        weights.pop(index)
        additional.append([day, h, v, 2 if audience[day][h] * audience[day][v] > 2.5 else 1])
    plan = {'audience': audience, 'recovered': recovered, 'showcases': showcases, 'additional': additional}
    quality = [[[0] * n for h in range(n)] for day in range(2)]
    for h, v, weekday_points, weekend_points in recovered:
        quality[0][h][v] = weekday_points
        quality[1][h][v] = weekend_points
    for t, h, v, points in showcases:
        quality[int(t in weekend)][h][v] = points
    for day, h, v, points in additional:
        quality[day][h][v] = points
    return plan, quality[0], quality[1]


def generate_data(seed: int, profile: dict) -> dict:
    rng = random.Random(seed)
    count = int(profile['additional_listings'])
    schools = ['Clem', 'Duke', 'FSU', 'GT', 'UMD', 'UNC', 'NCSt', 'UVA', 'Wake']
    n = len(schools)
    rounds = list(range(1, 2*n + 1))
    perm = list(range(2*n))
    perm[8], perm[10] = perm[10], perm[8]
    perm[7], perm[9] = perm[9], perm[7]
    pairs = sorted(sorted([perm[p]+1, perm[p+n]+1]) for p in range(n))
    forbidden = [['Wake', 17, 'H']]
    forbidden.extend([[s, 18, 'A'] for s in ['Clem','Duke','UMD','Wake']])
    forbidden.extend([[s, 1, 'A'] for s in ['Clem','FSU','GT','Wake']])
    forbidden.extend([['FSU',18,'B'], ['NCSt',18,'B'], ['UNC',1,'B']])
    d = {'num_teams': n, 'teams': schools, 'rounds': rounds, 'weekend_rounds': rounds[1::2], 'february_rounds': rounds[10:], 'mirror_pairs': pairs,
         'rival_pairs': [['Clem','GT'],['Duke','UNC'],['UMD','UVA'],['NCSt','Wake']],
         'required_games': [['Duke','UNC',11],['Duke','UNC',18],['UNC','Clem',2]],
         'february_pairs': [['Duke','GT'],['Duke','Wake'],['GT','UNC'],['UNC','Wake']],
         'required_byes': [['Duke',16],['Wake',1]], 'forbidden_statuses': forbidden,
         'consecutive_visit_opponents': ['Duke','UNC'], 'consecutive_game_opponents': ['Duke','UNC','Wake']}
    games = _empty_games(d)
    for p, (t, u) in enumerate(pairs):
        for h, v in _TEMPLATE[p]:
            games[h][v][t-1] = 1
            games[v][h][u-1] = 1
    d['broadcast_plan'], d['game_quality_weekday'], d['game_quality_weekend'] = _broadcast(d, games, rng, count)
    d['feasibility_witness'] = model_from_solution(d, {'scheduled_game': games})
    return d


def _orientations(d):
    def allowed(host, visitor, t):
        if [host,t] in d['required_byes'] or [visitor,t] in d['required_byes']:
            return False
        if [host,t,'H'] in d['forbidden_statuses'] or [visitor,t,'A'] in d['forbidden_statuses']:
            return False
        for a, b, date in d['required_games']:
            if date == t and (host in (a,b) or visitor in (a,b)) and {host,visitor} != {a,b}:
                return False
        return True
    for p, (t, u) in enumerate(d['mirror_pairs']):
        for i, host in enumerate(d['teams']):
            for j, visitor in enumerate(d['teams']):
                if i != j and allowed(host, visitor, t) and allowed(visitor, host, u):
                    yield i, j, p


def _calendar(d, x, h, a):
    games, home, away = {}, {}, {}
    for (i, j, p), value in x.items():
        t, u = d['mirror_pairs'][p]
        games[i,j,t] = games[j,i,u] = value
    for (i, p), value in h.items():
        t, u = d['mirror_pairs'][p]
        home[i,t] = away[i,u] = value
        away[i,t] = home[i,u] = a[i,p]
    return games, home, away


def _quality(d, t):
    return d['game_quality_weekend'] if t in d['weekend_rounds'] else d['game_quality_weekday']


def solution_from_model(data, values) -> dict:
    games = _empty_games(data)
    for i, j, p in _orientations(data):
        t, u = data['mirror_pairs'][p]
        bit = int(values[_name('x', i, j, p)] > 0.5)
        games[i][j][t-1] = games[j][i][u-1] = bit
    return {'scheduled_game': games}


def model_from_solution(data, solution) -> dict:
    schedule = solution['scheduled_game']
    teams = range(data['num_teams'])
    pairs = data['mirror_pairs']
    x = {(i,j,p): int(schedule[i][j][pairs[p][0]-1]) for i,j,p in _orientations(data)}
    h = {(i,p): sum(x.get((i,j,p), 0) for j in teams) for i in teams for p in range(len(pairs))}
    a = {(i,p): sum(x.get((j,i,p), 0) for j in teams) for i in teams for p in range(len(pairs))}
    games, home, away = _calendar(data, x, h, a)
    values = {_name(family, *key): value for family, entries in [('x',x),('h',h),('a',a)] for key,value in entries.items()}
    for l, dates in enumerate([data['rounds'], data['weekend_rounds']]):
        for i in teams:
            for s in range(len(dates)-2):
                for k, opposite in enumerate([away, home]):
                    values[_name('run',i,l,s,k)] = int(all(opposite[i,t] == 0 for t in dates[s:s+3]))
    for t in data['february_rounds']:
        quality = _quality(data, t)
        score = sum(quality[i][j] * value for (i,j,date), value in games.items() if date == t)
        for k in (1,2):
            values[_name('tv',t,k)] = int(score >= k)
    return values


def build_model(data: dict) -> Model:
    d = data
    model = Model('ACC')
    def binary(family, *indices):
        return model.addVar(name=_name(family, *indices), vtype='B', lb=0, ub=1)
    def row(expr, family, *indices):
        model.addCons(expr, name=_name(family, *indices))
    schools = d['teams']
    teams = range(d['num_teams'])
    pairs = range(len(d['mirror_pairs']))
    rounds, weekends, feb = d['rounds'], d['weekend_rounds'], d['february_rounds']
    x = {key: binary('x', *key) for key in _orientations(d)}
    h = {(i,p): binary('h',i,p) for i in teams for p in pairs}
    a = {(i,p): binary('a',i,p) for i in teams for p in pairs}
    games, home, away = _calendar(d, x, h, a)
    def bye(i, t):
        return 1 - home[i,t] - away[i,t]
    def match_terms(i, j, dates):
        return [games[key] for t in dates for key in [(i,j,t),(j,i,t)] if key in games]
    for p in pairs:
        for i in teams:
            hosts = [x[i,j,p] for j in teams if (i,j,p) in x]
            visitors = [x[j,i,p] for j in teams if (j,i,p) in x]
            row(h[i,p] == (quicksum(hosts) if hosts else 0), 'host',i,p)
            row(a[i,p] == (quicksum(visitors) if visitors else 0), 'visitor',i,p)
            row(h[i,p] + a[i,p] <= 1, 'participation',i,p)
        row(quicksum(h[i,p] for i in teams) == 4, 'roundload',p)
    first_dates = [t for t,u in d['mirror_pairs']]
    for i in teams:
        for j in range(i+1, len(schools)):
            terms = match_terms(i, j, first_dates)
            if terms:
                row(quicksum(terms) == 1, 'meeting',i,j)
            row(away[i,1] + away[i,2] + away[j,1] + away[j,2] <= 3, 'opening',i,j)
        for k, status in enumerate([home, away]):
            row(quicksum(status[i,t] for t in weekends) == 4, 'weekend',i,k)
        row(quicksum(1-away[i,t] for t in weekends[:5]) >= 2, 'recruiting',i)
        row(away[i,17] + away[i,18] <= 1, 'finalweek',i)
    for l, dates in enumerate([rounds, weekends]):
        runs = [[], []]
        limits = [2,2,3,4] if l == 0 else [2,2,3,3]
        for i in teams:
            statuses = [[home[i,t] for t in dates], [away[i,t] for t in dates], [1-home[i,t] for t in dates], [1-away[i,t] for t in dates]]
            for k, limit in enumerate(limits):
                for s in range(len(dates)-limit):
                    row(quicksum(statuses[k][s:s+limit+1]) <= limit, 'sequence',i,l,s,k)
            for s in range(len(dates)-2):
                for k, status in enumerate([statuses[3], statuses[2]]):
                    bit = binary('run',i,l,s,k)
                    runs[k].append(bit)
                    total = quicksum(status[s:s+3])
                    row(3*bit <= total, 'recognition',i,l,s,k,0)
                    row(total <= 2+bit, 'recognition',i,l,s,k,1)
        for k, cap in enumerate([[4,3],[5,4]][l]):
            row(quicksum(runs[k]) <= cap, 'patterncap',l,k)
    for school, opponent in d['rival_pairs']:
        i, j = schools.index(school), schools.index(opponent)
        terms = match_terms(i,j,[18])
        meeting = quicksum(terms) if terms else 0
        row(bye(i,18) + bye(j,18) + meeting >= 1, 'rivalry',i,j)
    for school, opponent, t in d['required_games']:
        i, j = schools.index(school), schools.index(opponent)
        terms = match_terms(i,j,[t])
        if terms:
            row(quicksum(terms) == 1, 'booking',i,j,t)
    for school, opponent in d['february_pairs']:
        i, j = schools.index(school), schools.index(opponent)
        terms = match_terms(i,j,feb)
        if terms:
            row(quicksum(terms) >= 1, 'february',i,j)
    for school, t in d['required_byes']:
        i = schools.index(school)
        row(bye(i,t) == 1, 'bye',i,t)
    for school, t, status in d['forbidden_statuses']:
        i, k = schools.index(school), 'HAB'.index(status)
        row([home[i,t], away[i,t], bye(i,t)][k] == 0, 'unavailable',i,t,k)
    for k, field in enumerate(['consecutive_visit_opponents','consecutive_game_opponents']):
        width = k+2
        for i in teams:
            rivals = [schools.index(school) for school in d[field] if school != schools[i]]
            for s in range(len(rounds)-width+1):
                dates = rounds[s:s+width]
                if k == 0:
                    terms = [games[j,i,t] for t in dates for j in rivals if (j,i,t) in games]
                else:
                    terms = [term for j in rivals for term in match_terms(i,j,dates)]
                if terms:
                    row(quicksum(terms) <= width-1, 'opposition',i,s,k)
    tv = {}
    for t in feb:
        quality = _quality(d, t)
        terms = [quality[i][j]*value for (i,j,date),value in games.items() if date == t and quality[i][j]]
        score = quicksum(terms) if terms else 0
        for k in (1,2):
            bit = binary('tv',t,k)
            tv[t,k] = bit
            row(k*bit <= score, 'rating',t,k,0)
            row(score <= k-1+(9-k)*bit, 'rating',t,k,1)
    for k, required in [(1,6),(2,3)]:
        row(quicksum(tv[t,k] for t in feb) >= required, 'broadcast',k)
    model.setObjective(0, 'minimize')
    return model