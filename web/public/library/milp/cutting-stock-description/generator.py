import random
from pyscipopt import Model, quicksum


DATA_FIELDS = {
    "item_lengths": "item_lengths[i]: length of item type i, integer units of length",
    "demand": "demand[i]: number of pieces required of item type i",
    "stock_length": "stock_length: fixed length of every identical stock roll, integer units",
    "num_rolls": "num_rolls: number of rolls opened by the first-fit-decreasing upper bound; model roll count",
}


def generate_data(seed, profile):
    """Generate a random one-dimensional cutting stock instance.

    Item lengths and demands are drawn from the profile ranges.  A first-fit
    decreasing assignment is used as a feasible witness and to bound the
    number of rolls.  The planned roll capacity leaves profile roll_slack
    unused when possible, but the actual cutting stock capacity used by
    build_model is profile stock_length.
    """
    rng = random.Random(seed)
    n_items = int(profile['num_items'])
    stock = int(profile['stock_length'])
    min_len = int(profile['min_item_length'])
    max_len = int(profile['max_item_length'])
    low_dem = int(profile['demand_low'])
    high_dem = int(profile['demand_high'])
    roll_slack = int(profile['roll_slack'])

    lo_dem = min(low_dem, high_dem)
    hi_dem = max(low_dem, high_dem)

    # Length bounds: if the requested endpoints are reversed, swap them;
    # clamp to the stock length; keep lengths positive.
    a = min(min_len, max_len)
    b = max(min_len, max_len)
    lo_len = max(1, min(a, stock))
    hi_len = max(1, min(b, stock))
    if lo_len > hi_len:
        lo_len = hi_len

    # If possible, plan the FFD rolls with stock - roll_slack capacity so the
    # witness leaves the requested slack.  Otherwise use the true stock length.
    slack_capacity = stock - roll_slack
    if slack_capacity >= lo_len:
        ff_capacity = slack_capacity
        hi_len = min(hi_len, ff_capacity)
        lo_len = min(lo_len, ff_capacity)
        if lo_len > hi_len:
            lo_len = hi_len
    else:
        ff_capacity = stock

    item_lengths = [rng.randint(lo_len, hi_len) for _ in range(n_items)]
    demand = [rng.randint(lo_dem, hi_dem) for _ in range(n_items)]

    piece_lengths = []
    for length, d in zip(item_lengths, demand):
        piece_lengths.extend([length] * d)
    total_pieces = len(piece_lengths)

    order = sorted(range(total_pieces), key=lambda p: piece_lengths[p], reverse=True)
    loads = []
    assignments = [0] * total_pieces
    for p in order:
        length = piece_lengths[p]
        placed = False
        for r in range(len(loads)):
            if loads[r] + length <= ff_capacity:
                assignments[p] = r
                loads[r] += length
                placed = True
                break
        if not placed:
            assignments[p] = len(loads)
            loads.append(length)

    R = len(loads)
    witness = {}
    for p in range(total_pieces):
        assigned = assignments[p]
        for r in range(R):
            witness[f'x_{p}_{r}'] = 1 if r == assigned else 0
    for r in range(R):
        witness[f'y_{r}'] = 1

    return {
        'item_lengths': item_lengths,
        'demand': demand,
        'stock_length': stock,
        'num_rolls': R,
        'feasibility_witness': witness,
    }


def build_model(data):
    """Build the compact assignment MIP for the cutting stock instance.

    Variables x[p][r] assign each demanded piece p to roll r; y[r] opens roll r.
    Capacity is the actual roll stock_length, not stock_length + roll_slack.
    """
    model = Model('cutting_stock')
    item_lengths = data['item_lengths']
    demand = data['demand']
    stock = int(data['stock_length'])
    R = int(data['num_rolls'])

    piece_lengths = []
    for length, d in zip(item_lengths, demand):
        piece_lengths.extend([length] * d)
    P = len(piece_lengths)

    x = []
    for p in range(P):
        row = [model.addVar(name=f'x_{p}_{r}', vtype='B') for r in range(R)]
        x.append(row)
    y = [model.addVar(name=f'y_{r}', vtype='B') for r in range(R)]

    for p in range(P):
        terms = [x[p][r] for r in range(R)]
        if terms:
            model.addCons(quicksum(terms) == 1, name=f'assign_{p}')

    for r in range(R):
        terms = [piece_lengths[p] * x[p][r] for p in range(P)]
        if terms:
            model.addCons(quicksum(terms) <= stock * y[r], name=f'capacity_{r}')

    for r in range(R - 1):
        model.addCons(y[r] >= y[r + 1], name=f'symmetry_{r}')

    model.setObjective(quicksum(y), 'minimize')
    return model
