"""Generate one synthetic round-robin timetable per seed.

The supplied generation rule shuffles the weeks of an optimal base timetable.
The cyclic pairings and venue orientation are the specification's inferred
construction. A seed selects a synthetic week order, including at size 34.
"""

import random
from pyscipopt import Model, quicksum
from pyscipopt.recipes.nonlinear import set_nonlinear_objective


parameter_schema = [
    {'name': 'team_pairs', 'type': 'integer', 'default': 17, 'minimum': 2, 'maximum': 136, 'role': 'size', 'description': 'Half the number of teams in the league.'}
]

DATA_FIELDS = {
    'num_teams': 'Number n of league teams, identified by integers 1 through n, playing over n - 1 weeks.',
    'games': 'games[g] gives the two team IDs [a, b] with a < b. Zero-based game IDs follow lexicographic pair order.',
    'schedule': 'schedule[w - 1] lists the n/2 game IDs played in chronological week w, for w from 1 through n - 1. Order within a week has no significance.'
}

SOLUTION_FIELDS = {
    'lower_team_home': 'Binary list in game ID order. Entry g is 1 if the lower-ID team hosts game g and 0 if the higher-ID team hosts it.'
}


def generate_data(seed: int, profile: dict) -> dict:
    m = int(profile['team_pairs'])
    n = 2 * m
    q = n - 1
    games = []
    first_game = [0] * (n + 1)
    for a in range(1, n):
        first_game[a] = len(games)
        games.extend([a, b] for b in range(a + 1, n + 1))

    schedule = []
    witness = {}
    for r in range(q):
        oriented = [[r + 1, n] if r % 2 == 0 else [n, r + 1]]
        for d in range(1, m):
            plus = (r + d) % q + 1
            minus = (r - d) % q + 1
            oriented.append([plus, minus] if d % 2 else [minus, plus])

        week = []
        for home, away in oriented:
            a, b = sorted([home, away])
            g = first_game[a] + b - a - 1
            week.append(g)
            witness[f'x_{g}'] = int(home == a)
        schedule.append(week)

    random.Random(seed).shuffle(schedule)
    return {'num_teams': n, 'games': games, 'schedule': schedule, 'feasibility_witness': witness}


def build_model(data: dict) -> Model:
    games = data['games']
    model = Model('breaks')
    x = [model.addVar(name=f'x_{g}', vtype='B', lb=0, ub=1) for g in range(len(games))]
    previous = [None] * (data['num_teams'] + 1)
    positive_edges = 0
    linear = [0] * len(games)
    products = []
    for week in data['schedule']:
        for g in week:
            for team in games[g]:
                h = previous[team]
                if h is not None:
                    same_role = (games[h][0] == team) == (games[g][0] == team)
                    sign = 1 if same_role else -1
                    positive_edges += int(same_role)
                    linear[h] -= sign
                    linear[g] -= sign
                    products.append(2 * sign * x[h] * x[g])
                previous[team] = g

    linear_cost = quicksum(c * x[g] for g, c in enumerate(linear) if c)
    breaks = positive_edges + linear_cost + quicksum(products)
    set_nonlinear_objective(model, breaks, 'minimize')
    return model


def solution_from_model(data: dict, values: dict) -> dict:
    return {'lower_team_home': [int(round(values[f'x_{g}'])) for g in range(len(data['games']))]}


def model_from_solution(data: dict, solution: dict) -> dict:
    bits = solution['lower_team_home']
    return {f'x_{g}': bits[g] for g in range(len(data['games']))}
