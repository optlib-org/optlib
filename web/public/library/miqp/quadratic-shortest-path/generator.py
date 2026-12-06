import math
import random
from itertools import combinations
from pyscipopt import Model, quicksum
from pyscipopt.recipes.nonlinear import set_nonlinear_objective


parameter_schema = [
    {'name': 'node_budget', 'type': 'integer', 'default': 121, 'minimum': 9, 'maximum': 1024, 'role': 'size', 'description': 'Maximum number of nodes in the square grid.'}
]

DATA_FIELDS = {
    'grid_graph': 'Entry v lists the outgoing arc IDs of node v in increasing arc ID order.',
    'grid_side': 'Number of nodes along each side of the square grid.',
    'nodes': 'Entry v is [row, column] in zero-based grid coordinates, ordered by row and then column.',
    'arcs': 'Entry e is [tail_node, head_node], the zero-based node IDs of directed arc e.',
    'source_node': 'Zero-based ID of the upper-left node where the path starts.',
    'target_node': 'Zero-based ID of the lower-right node where the path ends.',
    'linear_costs': 'Entry e is the cost in objective units for selecting arc e.',
    'quadratic_costs': 'Each [e, f, cost] gives the full charge in objective units for selecting both arcs, with e < f. Records are in lexicographic pair order and absent pairs cost zero.'
}

SOLUTION_FIELDS = {
    'selected_arcs': 'Entry e is 1 if the path uses directed arc e and 0 otherwise, in arcs order.'
}


def generate_data(seed: int, profile: dict) -> dict:
    n = math.isqrt(int(profile['node_budget']))
    rng = random.Random(seed)
    nodes = [[r, c] for r in range(n) for c in range(n)]
    arcs = []
    for v, (r, c) in enumerate(nodes):
        if c + 1 < n:
            arcs.append([v, v + 1])
        if r + 1 < n:
            arcs.append([v, v + n])

    outgoing = [[] for _ in nodes]
    witness = {}
    for e, (tail, head) in enumerate(arcs):
        outgoing[tail].append(e)
        top_edge = nodes[tail][0] == nodes[head][0] == 0
        right_edge = nodes[tail][1] == nodes[head][1] == n - 1
        witness[f'x_{e}'] = int(top_edge or right_edge)

    m = len(arcs)
    pair_count = m * (m - 1) // 2
    kept = (21692 * pair_count + 12045) // 24090
    # A uniform subset of omitted pair ranks has a uniform complement.
    omitted = set()
    for last in range(kept, pair_count):
        rank = rng.randrange(last + 1)
        omitted.add(last if rank in omitted else rank)

    linear_costs = [rng.randint(1, 10) for _ in arcs]
    quadratic_costs = [
        [e, f, rng.randint(1, 10)]
        for rank, (e, f) in enumerate(combinations(range(m), 2))
        if rank not in omitted
    ]
    return {
        'grid_side': n,
        'grid_graph': outgoing,
        'nodes': nodes,
        'arcs': arcs,
        'source_node': 0,
        'target_node': len(nodes) - 1,
        'linear_costs': linear_costs,
        'quadratic_costs': quadratic_costs,
        'feasibility_witness': witness
    }


def build_model(data: dict) -> Model:
    model = Model('GridQSPP')
    x = [model.addVar(name=f'x_{e}', vtype='B', lb=0, ub=1)
         for e in range(len(data['arcs']))]
    incoming = [[] for _ in data['nodes']]
    for e, (tail, head) in enumerate(data['arcs']):
        incoming[head].append(e)
    for v, outgoing in enumerate(data['grid_graph']):
        terms = [x[e] for e in outgoing] + [-x[e] for e in incoming[v]]
        supply = int(v == data['source_node']) - int(v == data['target_node'])
        if terms:
            model.addCons(quicksum(terms) == supply, name=f'balance_{v}')

    linear = quicksum(cost * x[e] for e, cost in enumerate(data['linear_costs']))
    quadratic = quicksum(cost * x[e] * x[f] for e, f, cost in data['quadratic_costs'])
    set_nonlinear_objective(model, linear + quadratic, 'minimize')
    return model


def solution_from_model(data: dict, values: dict) -> dict:
    return {'selected_arcs': [int(round(values[f'x_{e}'])) for e in range(len(data['arcs']))]}


def model_from_solution(data: dict, solution: dict) -> dict:
    return {f'x_{e}': solution['selected_arcs'][e] for e in range(len(data['arcs']))}
