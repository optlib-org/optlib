import random
from pyscipopt import Model, quicksum


parameter_schema = [
    {'name': 'physician_count', 'type': 'integer', 'default': 36, 'minimum': 6, 'maximum': 288},
    {'name': 'specialty', 'type': 'integer', 'default': 0, 'minimum': 0, 'maximum': 2},
    {'name': 'entered_fraction', 'type': 'number', 'default': 0.15, 'minimum': 0.0, 'maximum': 0.6}
]

DATA_FIELDS = {
    'physicians': 'physicians[p] is the physician identifier. Physician references are zero-based positions p.',
    'assignments': 'assignments[a] is the service and duty identifier or Vacation. Assignment references are zero-based positions a.',
    'dates': 'dates[d] is the ISO calendar date at zero-based day position d, in chronological order.',
    'fte_percentage': 'fte_percentage[p] is the contracted full-time equivalent of physician p in percent.',
    'eligible': 'eligible[p][a] is true when physician p is credentialed for assignment a.',
    'assignment_exists': 'assignment_exists[a][d] is true when assignment a occurs on day d.',
    'minimum_staff': 'minimum_staff[a][d] is the requested minimum headcount, zero on absent dates. Its rule ID is 2*a.',
    'maximum_staff': 'maximum_staff[a][d] is the permitted maximum headcount, zero on absent dates. Its rule ID is 2*a+1.',
    'incompatible_pairs': 'Each record gives a rule ID, two assignment positions and the day positions on which the same physician cannot hold both.',
    'entered_assignments': 'Each [p,d,a] is a previously approved assignment of physician p on day d, including approved Vacation.',
    'equalization_rules': 'Each record gives a rule ID, compared physician positions, counted assignment positions and counted day positions.',
    'assignment_weights': 'assignment_weights[r][a][d] is workload units per shift for comparison record position r, assignment a and day d. Values outside its scope are zero.',
    'equalization_tolerance': 'equalization_tolerance[r] is the allowed difference in workload units for comparison record position r.',
    'conditional_rules': 'Each record has an ID, physicians, anchor dates, trigger assignment, trigger offset in days and positive polarity flag. Branches in true, false order contain clauses with kind require or forbid, assignment choices and target offset in days from the anchor.',
    'block_rules': 'Each record specifies physician, assignment and day positions, lower and upper run lengths in days and separate rule IDs for those bounds.',
    'numeric_rules': 'Each record specifies a physician position, counted assignments and dates, and lower or upper shift counts with their bound IDs. An omitted bound imposes no limit.',
    'rule_is_hard': 'For each decimal rule ID string, true means its requirement is mandatory.',
    'rule_penalties': 'For each soft rule ID string, the objective units charged per missing or excess shift, workload unit or block day.'
}

SOLUTION_FIELDS = {
    'physician_assignment': 'List of selected [physician position, day position, assignment position] triples. Each listed legal triple has value one and every other legal triple has value zero.',
    'rule_violation': 'Map from ruleID_occurrence to relaxation in the units of that rule. Occurrences are numbered from zero within a rule, in lexicographic order of applicable day, physician/day, ordered physician pair, or physician/anchor/clause as appropriate. A numeric bound has one occurrence.'
}


def _name(prefix, *indices):
    return '_'.join([prefix] + [str(i) for i in indices])


def _triples(data):
    for p, credentials in enumerate(data['eligible']):
        duties = [a for a, ok in enumerate(credentials) if ok]
        for d in range(len(data['dates'])):
            for a in duties:
                if data['assignment_exists'][a][d]:
                    yield p, d, a


def _members(data):
    for r, rule in enumerate(data['block_rules']):
        for p in sorted(rule['physicians']):
            for d in sorted(rule['dates']):
                members = [(j, _name('x', p, d, a)) for j, a in enumerate(rule['assignments'])
                           if data['eligible'][p][a] and data['assignment_exists'][a][d]]
                yield r, p, d, members


def _workloads(data):
    for r, rule in enumerate(data['equalization_rules']):
        weights = data['assignment_weights'][r]
        for p in sorted(rule['physicians']):
            terms = [(weights[a][d], _name('x', p, d, a)) for a in rule['assignments']
                     if data['eligible'][p][a] for d in rule['dates']
                     if data['assignment_exists'][a][d] and weights[a][d]]
            yield r, p, terms


def _binary_values(data, records):
    selected = {_name('x', p, d, a) for p, d, a in records}
    result = {}
    for p, d, a in _triples(data):
        key = _name('x', p, d, a)
        result[key] = int(key in selected)
    for r, p, d, members in _members(data):
        result[_name('work', r, p, d)] = int(any(key in selected for j, key in members))
    return result


def generate_data(seed: int, profile: dict) -> dict:
    rng = random.Random(seed)
    n = int(profile['physician_count'])
    specialty = int(profile['specialty'])
    fraction = float(profile['entered_fraction'])
    duties = [['Day', 'Night', 'Admitting', 'Swing'],
              ['Daytime reading', 'Overnight reading', 'Procedures', 'Late reading'],
              ['Inpatient consults', 'Night call', 'Dialysis rounds', 'Clinic']][specialty]
    services = max(1, n // 8)
    people = list(range(n))
    shuffled = people.copy()
    rng.shuffle(shuffled)
    teams = [sorted(shuffled[s::services]) for s in range(services)]
    assignments = [f'Service {s + 1} {duty}' for s in range(services) for duty in duties] + ['Vacation']
    vacation = len(assignments) - 1
    dates = [f'2024-{m:02d}-{j:02d}' for m, length in [[4, 30], [5, 31], [6, 30]] for j in range(1, length + 1)]
    days = list(range(len(dates)))
    months = [[d for d in days if int(dates[d][5:7]) == m] for m in [4, 5, 6]]
    mondays = [d for d in days if d % 7 == 0]
    fte = [rng.choice([60, 80, 100]) for p in people]
    eligible = [[False] * len(assignments) for p in people]
    for s, team in enumerate(teams):
        for p in team:
            eligible[p][4*s] = eligible[p][vacation] = True
        for j in [1, 2, 3]:
            for p in rng.sample(team, (3*len(team) + 3) // 4):
                eligible[p][4*s+j] = True
    leave = [-1] * len(days)
    approved = []
    for month in months:
        first = rng.choice([d for d in month if d % 7 == 0 and d + 4 <= month[-1]])
        p = rng.choice(people)
        for d in range(first, first + 5):
            leave[d] = p
            approved.append([p, d, vacation])
    exists = [[(leave[d] >= 0 if a == vacation else a % 4 < 2 or d % 7 < 5) for d in days] for a in range(len(assignments))]
    minimum = [[int(ok and (a == vacation or a % 4 < 2)) for ok in row] for a, row in enumerate(exists)]
    maximum = [[int(ok) for ok in row] for row in exists]
    clinical = []
    for s, team in enumerate(teams):
        for month in months:
            maximum[4*s][rng.choice([d for d in month if d % 7 < 5])] = 2
        for d in days:
            busy = [leave[d]]
            for a in [4*s+1, 4*s]:
                p = rng.choice([p for p in team if eligible[p][a] and p not in busy])
                clinical.append([p, d, a])
                busy.append(p)
    entered = approved + rng.sample(clinical, int(fraction * len(clinical)))
    hard = {}
    penalties = {}

    def register(price):
        rid = len(hard)
        hard[str(rid)] = price == 0
        if price:
            penalties[str(rid)] = price
        return rid

    for a in range(len(assignments)):
        register(1000000)
        register(0)
    pairs = [{'id': register(0), 'assignments': [a, b], 'dates': days}
             for a in range(len(assignments)) for b in range(a + 1, len(assignments))]
    comparisons = []
    weights = []
    tolerances = [4, 6, 3, 4, 4]
    for kinds in [[2], [0], [1], [3], [0, 1]]:
        scope = [a for a in range(vacation) if a % 4 in kinds]
        group = [p for p in people if any(eligible[p][a] for a in scope)]
        comparisons.append({'id': register(1000), 'physicians': group, 'assignments': scope, 'dates': days})
        weights.append([[int(a in scope and ok) for ok in row] for a, row in enumerate(exists)])
    conditions = []
    blocks = []
    quotas = []
    for s, team in enumerate(teams):
        base = 4*s
        scope = list(range(base, base + 4))
        overnight = [p for p in team if eligible[p][base+1]]
        conditions.append({'id': register(100000), 'physicians': overnight, 'dates': days,
                           'trigger': base+1, 'offset': 0, 'positive': True,
                           'branches': [[{'kind': 'forbid', 'assignments': scope, 'offset': 1}], []]})
        choices = [base, base+1]
        conditions.append({'id': register(100000), 'physicians': [rng.choice(overnight)], 'dates': mondays,
                           'trigger': vacation, 'offset': 0, 'positive': False,
                           'branches': [[{'kind': 'require', 'assignments': choices, 'offset': 0}],
                                        [{'kind': 'forbid', 'assignments': choices, 'offset': 0}]]})
        blocks.append({'physicians': team, 'assignments': [base], 'dates': days, 'lower': 5, 'upper': 7,
                       'lower_id': register(10000), 'upper_id': register(10000)})
        for p in team:
            for month in months:
                quotas.append({'physician': p, 'assignments': scope, 'dates': month,
                               'lower': 12*fte[p] // 100, 'upper': (15*fte[p] + 99) // 100,
                               'lower_id': register(10000), 'upper_id': register(10000)})
    data = {'physicians': [f'Physician {p+1}' for p in people], 'assignments': assignments, 'dates': dates,
            'fte_percentage': fte, 'eligible': eligible, 'assignment_exists': exists,
            'minimum_staff': minimum, 'maximum_staff': maximum, 'incompatible_pairs': pairs,
            'entered_assignments': entered, 'equalization_rules': comparisons, 'assignment_weights': weights,
            'equalization_tolerance': tolerances, 'conditional_rules': conditions, 'block_rules': blocks,
            'numeric_rules': quotas, 'rule_is_hard': hard, 'rule_penalties': penalties}
    data['feasibility_witness'] = _binary_values(data, approved + clinical)
    return data


def _segments(days):
    segment = []
    for d in sorted(days):
        if segment and d != segment[-1] + 1:
            yield segment
            segment = []
        segment.append(d)
    if segment:
        yield segment


def build_model(data: dict) -> Model:
    model = Model('physiciansched')
    var = {}
    bounds = {}
    prices = []
    occurrences = {}
    people = range(len(data['physicians']))
    horizon = len(data['dates'])
    exists = data['assignment_exists']
    eligible = data['eligible']

    def add(key, kind, lower, upper):
        var[key] = model.addVar(name=key, vtype=kind, lb=lower, ub=upper)
        bounds[key] = [lower, upper]
        return var[key]

    def impose(rid, rows):
        # Each row gives a name and a signed linear deficit. Rows in one call share one relaxation.
        prepared = []
        upper = 0
        for label, constant, terms in rows:
            coeff = {}
            for weight, key in terms:
                coeff[key] = coeff.get(key, 0) + weight
            bound = constant + sum(w * bounds[key][int(w > 0)] for key, w in coeff.items())
            upper = max(upper, bound)
            prepared.append((label, constant, coeff))
        rule = str(rid)
        slack = None
        if not data['rule_is_hard'][rule]:
            i = occurrences.get(rule, 0)
            occurrences[rule] = i + 1
            slack = add(_name('v', rid, i), 'C', 0, upper)
            prices.append((data['rule_penalties'][rule], slack, upper))
        for label, constant, coeff in prepared:
            terms = [w * var[key] for key, w in coeff.items() if w]
            if terms:
                model.addCons(quicksum(terms) + constant <= (0 if slack is None else slack), name=label)
            elif slack is not None:
                model.addCons(slack >= constant, name=label)
            elif constant > 0:
                # A positive constant deficit makes a hard requirement infeasible.
                model.addCons(next(iter(var.values())) <= -1, name=label)

    fixed = {_name('x', p, d, a) for p, d, a in data['entered_assignments']}
    for p, d, a in _triples(data):
        key = _name('x', p, d, a)
        add(key, 'B', int(key in fixed), 1)
    for a, calendar in enumerate(exists):
        staff = [p for p in people if eligible[p][a]]
        for d, ok in enumerate(calendar):
            if ok:
                keys = [_name('x', p, d, a) for p in staff]
                impose(2*a, [(_name('coverage', a, d), data['minimum_staff'][a][d], [(-1, key) for key in keys])])
                impose(2*a+1, [(_name('capacity', a, d), -data['maximum_staff'][a][d], [(1, key) for key in keys])])
    for r, rule in enumerate(data['incompatible_pairs']):
        a, b = rule['assignments']
        for p in people:
            if eligible[p][a] and eligible[p][b]:
                for d in sorted(rule['dates']):
                    if exists[a][d] and exists[b][d]:
                        terms = [(1, _name('x', p, d, j)) for j in [a, b]]
                        impose(rule['id'], [(_name('compatibility', r, p, d), -1, terms)])
    for r, p, weighted in _workloads(data):
        load = add(_name('load', r, p), 'C', 0, sum(w for w, key in weighted))
        terms = [w * var[key] for w, key in weighted]
        model.addCons(load == (quicksum(terms) if terms else 0), name=_name('accounting', r, p))
    for r, rule in enumerate(data['equalization_rules']):
        group = sorted(rule['physicians'])
        for p in group:
            for q in group:
                if p != q:
                    terms = [(1, _name('load', r, p)), (-1, _name('load', r, q))]
                    impose(rule['id'], [(_name('equalization', r, p, q), -data['equalization_tolerance'][r], terms)])
    for r, rule in enumerate(data['conditional_rules']):
        for p in sorted(rule['physicians']):
            for d in sorted(rule['dates']):
                trigger_day = d + rule['offset']
                if not 0 <= trigger_day < horizon:
                    continue
                trigger = _name('x', p, trigger_day, rule['trigger'])
                j = 0
                for branch, clauses in enumerate(rule['branches']):
                    positive = rule['positive'] == (branch == 0)
                    intercept = int(not positive)
                    sign = 1 if positive else -1
                    for clause in clauses:
                        label = _name('conditional', r, p, d, j)
                        j += 1
                        target = d + clause['offset']
                        if not 0 <= target < horizon:
                            continue
                        keys = [_name('x', p, target, a) for a in clause['assignments'] if eligible[p][a] and exists[a][target]]
                        required = clause['kind'] == 'require'
                        scale = 1 if required else len(keys)
                        constant = intercept if required else scale * (intercept - 1)
                        terms = [(-1 if required else 1, key) for key in keys]
                        if trigger in var:
                            terms.append((scale * sign, trigger))
                        impose(rule['id'], [(label, constant, terms)])
    for r, p, d, members in _members(data):
        work = add(_name('work', r, p, d), 'B', 0, 1)
        for j, key in members:
            model.addCons(work >= var[key], name=_name('membership', 'member', r, p, d, j))
        terms = [var[key] for j, key in members]
        model.addCons(work <= (quicksum(terms) if terms else 0), name=_name('membership', 'any', r, p, d))
    for r, rule in enumerate(data['block_rules']):
        lower, upper = rule['lower'], rule['upper']
        for p in sorted(rule['physicians']):
            for segment in _segments(rule['dates']):
                y = [_name('work', r, p, d) for d in segment]
                for i, d in enumerate(segment):
                    rows = []
                    for k in range(1, min(lower - 1, len(y) - i) + 1):
                        missing = lower - k
                        terms = [(missing, key) for key in y[i:i+k]]
                        if i:
                            terms.append((-missing, y[i-1]))
                        if i+k < len(y):
                            terms.append((-missing, y[i+k]))
                        rows.append((_name('continuity', r, p, d, k), missing * (1-k), terms))
                    if rows:
                        impose(rule['lower_id'], rows)
                    if i >= upper:
                        terms = [(1, key) for key in y[i-upper:i+1]]
                        impose(rule['upper_id'], [(_name('duration', r, p, d), -upper, terms)])
    for r, rule in enumerate(data['numeric_rules']):
        p = rule['physician']
        keys = [_name('x', p, d, a) for a in rule['assignments'] if eligible[p][a]
                for d in rule['dates'] if exists[a][d]]
        for j, side in enumerate(['lower', 'upper']):
            if rule.get(side) is not None:
                sign = 1 if j == 0 else -1
                terms = [(-sign, key) for key in keys]
                impose(rule[side + '_id'], [(_name('quota', r, j), sign * rule[side], terms)])
    cost = add('cost', 'C', 0, sum(price * upper for price, slack, upper in prices))
    terms = [price * slack for price, slack, upper in prices]
    model.addCons(cost == (quicksum(terms) if terms else 0), name='valuation')
    model.setObjective(cost, 'minimize')
    return model


def solution_from_model(data, values) -> dict:
    roster = [[p, d, a] for p, d, a in _triples(data) if values[_name('x', p, d, a)] > 0.5]
    violations = {key[2:]: float(value) for key, value in values.items() if key.startswith('v_')}
    return {'physician_assignment': roster, 'rule_violation': violations}


def model_from_solution(data, solution) -> dict:
    values = _binary_values(data, solution['physician_assignment'])
    for r, p, terms in _workloads(data):
        values[_name('load', r, p)] = sum(w * values[key] for w, key in terms)
    total = 0.0
    for occurrence, value in solution['rule_violation'].items():
        rid, i = occurrence.split('_')
        values[_name('v', rid, i)] = value
        total += data['rule_penalties'][rid] * value
    values['cost'] = total
    return values
