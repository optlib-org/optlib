import bisect
import math
import random
import pyscipopt


parameter_schema = [
    {'name': 'num_parcels', 'type': 'integer', 'default': 64, 'minimum': 6, 'maximum': 512, 'role': 'size', 'description': 'Number of land parcels, including existing reserves.'},
    {'name': 'budget_fraction', 'type': 'number', 'default': 0.1, 'minimum': 0, 'maximum': 0.5, 'role': 'difficulty', 'description': 'Share of total acquisition cost available at year zero.'},
    {'name': 'survival_probability', 'type': 'number', 'default': 0.75, 'minimum': 0.65, 'maximum': 0.8, 'role': 'data', 'description': 'Annual probability of local population retention.'}
]

DATA_FIELDS = {
    'num_parcels': 'Number of land parcels, including existing reserves.',
    'num_territories': 'Number of habitat territories on the map.',
    'planning_horizon': 'Number H of annual transitions between the initial and final censuses.',
    'num_scenarios': 'Number of equally weighted training cascades.',
    'block_bounds': 'By parcel, [west, south, east, north] block boundaries in kilometers.',
    'pine_stands': 'List of parcel identifiers whose block centers are synthetic pine stands.',
    'land_cover': 'By parcel, south-to-north cell row and west-to-east cell column, the synthetic cover class pine, mixed forest or other.',
    'territory_locations': 'By territory, [east, north] coordinates in kilometers.',
    'parcel_territories': 'By parcel, the list of territory identifiers inside its block.',
    'parcel_costs': 'By parcel, acquisition cost in common budget units, zero on already-owned land.',
    'initially_owned': 'By parcel, Boolean conservation ownership before purchases.',
    'cluster_centers': 'Territory identifiers selected as centers of the initially occupied clusters.',
    'initially_occupied': 'By territory, Boolean occupancy at the shared year-zero census.',
    'territory_distances': 'By origin and destination territory, Euclidean distance in kilometers.',
    'base_suitability': 'By territory, integer habitat score on the unperturbed synthetic map.',
    'habitat_suitability': 'By territory, perturbed integer habitat score from 0 to 9.',
    'dispersal_probabilities': 'By origin and destination territory, annual conditional dispersal probability with zero diagonal placeholders.',
    'survival_probability': 'Annual probability that an occupied territory retains its local population.',
    'budget_fraction': 'Dimensionless share of total parcel acquisition cost available upfront.',
    'budget': 'Upfront acquisition budget in the same units as parcel costs.',
    'scenario_transitions': 'By scenario and departure year, a list of [origin, destination] territory identifiers for edges into the next year. Equal endpoints denote survival.'
}

SOLUTION_FIELDS = {
    'purchase_parcel': 'Binary list in ascending available-parcel identifier order. One acquires that parcel upfront for every year and scenario.',
    'occupied_territory': 'By scenario, census year from 0 through H, and territory, binary presence through reachability on conserved land.'
}


def _boundaries(rng, count):
    edges = [0.0]
    for i in range(count):
        edges.append(edges[-1] + rng.uniform(0.8, 2.0))
    return edges


def _cell_coordinate(rng, low, high, cell):
    # A midpoint of one of 2**32 equal subintervals stays inside the cell.
    fraction = (rng.getrandbits(32) + 0.5) / 4294967296
    return low + (high - low) * (cell + fraction) / 4


def _landscape(rng, parcels, territories):
    columns = math.ceil(math.sqrt(parcels))
    east = _boundaries(rng, columns)
    north = _boundaries(rng, (parcels + columns - 1) // columns)
    bounds = []
    for p in range(parcels):
        row, col = divmod(p, columns)
        bounds.append([east[col], north[row], east[col + 1], north[row + 1]])
    stands = rng.sample(range(parcels), math.ceil(parcels / 5))
    centers = [[(bounds[p][0] + bounds[p][2]) / 2, (bounds[p][1] + bounds[p][3]) / 2] for p in stands]
    weights = {'pine': 4, 'mixed forest': 2, 'other': 1}
    scores = {'pine': 9, 'mixed forest': 5, 'other': 1}
    cover, cell_weights, block_weights = [], [], []
    for w, s, e, n in bounds:
        grid = []
        for i in range(4):
            row = []
            for j in range(4):
                x = w + (e - w) * (j + 0.5) / 4
                y = s + (n - s) * (i + 0.5) / 4
                distance = min(math.hypot(x - cx, y - cy) for cx, cy in centers)
                row.append('pine' if distance <= 1 else 'mixed forest' if distance <= 2 else 'other')
            grid.append(row)
        cover.append(grid)
        local_weights = [weights[cell] for row in grid for cell in row]
        cell_weights.append(local_weights)
        block_weights.append((e - w) * (n - s) * sum(local_weights) / 16)
    assigned = list(range(parcels)) + rng.choices(range(parcels), weights=block_weights, k=territories - parcels)
    members = [[] for p in bounds]
    locations, base, suitability = [], [], []
    for r, p in enumerate(assigned):
        i, j = divmod(rng.choices(range(16), weights=cell_weights[p])[0], 4)
        w, s, e, n = bounds[p]
        x = _cell_coordinate(rng, w, e, j)
        y = _cell_coordinate(rng, s, n, i)
        locations.append([x, y])
        block = (bisect.bisect_right(north, y) - 1) * columns + bisect.bisect_right(east, x) - 1
        members[block].append(r)
        neighborhood = [scores[cover[block][a][b]] for a in range(max(0, i - 1), min(4, i + 2)) for b in range(max(0, j - 1), min(4, j + 2))]
        score = round(sum(neighborhood) / len(neighborhood))
        base.append(score)
        steps = [step for step in [-1, 1] if 0 <= score + step <= 9]
        suitability.append(score + rng.choice(steps))
    return {'block_bounds': bounds, 'pine_stands': stands, 'land_cover': cover, 'territory_locations': locations, 'parcel_territories': members, 'base_suitability': base, 'habitat_suitability': suitability}


def _parcel_costs(bounds, owned):
    percent = [0, 5, 25, 50, 75, 95, 100]
    cost = [1107080, 2886440, 4847330, 6643780, 8600250, 10358100, 10986600]
    areas = [(e - w) * (n - s) for w, s, e, n in bounds]
    available = sorted([p for p in range(len(bounds)) if not owned[p]], key=lambda p: (areas[p], p))
    result = [0] * len(bounds)
    for rank, p in enumerate(available):
        q = 100 * rank / (len(available) - 1)
        hi = max(1, bisect.bisect_left(percent, q))
        lo = hi - 1
        fraction = (q - percent[lo]) / (percent[hi] - percent[lo])
        result[p] = round(cost[lo] + fraction * (cost[hi] - cost[lo]))
    return result


def _sample_cascades(rng, probabilities, survival, scenarios, horizon):
    neighbors = [[r for r, probability in enumerate(row) if probability > 0] for row in probabilities]
    cascades = []
    for s in range(scenarios):
        years = []
        for t in range(horizon):
            edges = []
            for u, destinations in enumerate(neighbors):
                if rng.random() < survival:
                    edges.append([u, u])
                edges.extend([u, r] for r in destinations if rng.random() < probabilities[u][r])
            years.append(edges)
        cascades.append(years)
    return cascades


def generate_data(seed: int, profile: dict) -> dict:
    rng = random.Random(seed)
    parcels = int(profile['num_parcels'])
    fraction = float(profile['budget_fraction'])
    survival = float(profile['survival_probability'])
    territories = round(411 * parcels / 146)
    scenarios, horizon = 10, 20
    data = _landscape(rng, parcels, territories)
    locations = data['territory_locations']
    distances = [[math.hypot(x - cx, y - cy) for cx, cy in locations] for x, y in locations]
    suitability = data['habitat_suitability']
    ranking = list(range(territories))
    rng.shuffle(ranking)
    ranking.sort(key=lambda r: suitability[r], reverse=True)
    candidates = ranking[:math.ceil(territories / 4)]
    centers = rng.sample(candidates, math.ceil(parcels / 50))
    others = [r for r in candidates if r not in centers]
    others.sort(key=lambda r: min(distances[r][c] for c in centers))
    occupied = [False] * territories
    for r in (centers + others)[:max(1, round(0.06 * territories))]:
        occupied[r] = True
    owned = [any(occupied[r] for r in members) for members in data['parcel_territories']]
    costs = _parcel_costs(data['block_bounds'], owned)
    probabilities = []
    for u, row in enumerate(distances):
        probabilities.append([0.32 * math.exp(-d / 0.8) * suitability[r] / 9 if u != r and d <= 4 else 0.0 for r, d in enumerate(row)])
    data.update({
        'num_parcels': parcels, 'num_territories': territories, 'num_scenarios': scenarios, 'planning_horizon': horizon,
        'territory_distances': distances, 'cluster_centers': centers, 'initially_occupied': occupied, 'initially_owned': owned,
        'parcel_costs': costs, 'budget_fraction': fraction, 'budget': fraction * sum(costs),
        'survival_probability': survival, 'dispersal_probabilities': probabilities,
        'scenario_transitions': _sample_cascades(rng, probabilities, survival, scenarios, horizon),
        'feasibility_witness': {f'y_{p}': 0 for p in range(parcels) if not owned[p]}
    })
    return data


def _territory_parcels(data):
    parcel = [0] * data['num_territories']
    for p, members in enumerate(data['parcel_territories']):
        for r in members:
            parcel[r] = p
    return parcel


def _census_variables(model, s, t, count):
    return [model.addVar(name=f'x_{s}_{t}_{r}', vtype='C', lb=0, ub=1) for r in range(count)]


def build_model(data: dict) -> pyscipopt.Model:
    model = pyscipopt.Model('rcw')
    count = data['num_territories']
    owned = data['initially_owned']
    parcel = _territory_parcels(data)
    access = [1 if reserve else model.addVar(name=f'y_{p}', vtype='B', lb=0, ub=1) for p, reserve in enumerate(owned)]
    expenditure = [data['parcel_costs'][p] * access[p] for p in range(len(owned)) if not owned[p]]
    if expenditure:
        model.addCons(pyscipopt.quicksum(expenditure) <= data['budget'], name='budget')
    terminal = []
    for s, years in enumerate(data['scenario_transitions']):
        previous = _census_variables(model, s, 0, count)
        for r, occupied in enumerate(data['initially_occupied']):
            model.addCons(previous[r] == int(occupied), name=f'census_{s}_{r}')
        for t, edges in enumerate(years, start=1):
            current = _census_variables(model, s, t, count)
            incoming = [[] for r in range(count)]
            for u, r in edges:
                incoming[r].append(u)
            for r, origins in enumerate(incoming):
                p = parcel[r]
                if not owned[p]:
                    model.addCons(current[r] <= access[p], name=f'ownership_{s}_{t}_{r}')
                terms = [previous[u] for u in origins]
                upper = pyscipopt.quicksum(terms) if terms else 0
                model.addCons(current[r] <= upper, name=f'arrival_{s}_{t}_{r}')
                for u in origins:
                    model.addCons(current[r] >= previous[u] + access[p] - 1, name=f'colonization_{s}_{t}_{u}_{r}')
            previous = current
        terminal.extend(previous)
    model.setObjective(pyscipopt.quicksum(terminal) * (1.0 / data['num_scenarios']), 'maximize')
    return model


def solution_from_model(data, values) -> dict:
    access = [1 if reserve else int(values[f'y_{p}'] > 0.5) for p, reserve in enumerate(data['initially_owned'])]
    purchases = [access[p] for p, reserve in enumerate(data['initially_owned']) if not reserve]
    conserved = [access[p] for p in _territory_parcels(data)]
    occupancy = []
    for years in data['scenario_transitions']:
        history = [[int(v) for v in data['initially_occupied']]]
        for edges in years:
            previous = history[-1]
            current = [0] * len(conserved)
            for u, r in edges:
                if previous[u] and conserved[r]:
                    current[r] = 1
            history.append(current)
        occupancy.append(history)
    return {'purchase_parcel': purchases, 'occupied_territory': occupancy}


def model_from_solution(data, solution) -> dict:
    available = [p for p, reserve in enumerate(data['initially_owned']) if not reserve]
    values = {f'y_{p}': solution['purchase_parcel'][i] for i, p in enumerate(available)}
    for s, history in enumerate(solution['occupied_territory']):
        for t, census in enumerate(history):
            for r, occupied in enumerate(census):
                values[f'x_{s}_{t}_{r}'] = occupied
    return values
