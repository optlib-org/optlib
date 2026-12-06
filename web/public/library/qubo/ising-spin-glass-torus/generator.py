"""Signed Max-Cut on a square torus. The supplied benchmark description specifies Gaussian-weighted tori at side lengths 10, 15 and 20. The requested synthetic generator uses mean zero and variance one. It assumes independent, unrounded draws and extends the same grid construction to every supported side length."""

import random
from pyscipopt import Model, quicksum
from pyscipopt.recipes.nonlinear import set_nonlinear_objective


parameter_schema = [
    {'name': 'side_length', 'type': 'integer', 'default': 20, 'minimum': 3, 'maximum': 160, 'role': 'size', 'description': 'Number of sites along each periodic grid direction.'}
]

DATA_FIELDS = {
    'side_length': 'Number n of sites along each side of the square torus, measured in sites.',
    'spin_sites': 'At zero-based position r*n+c, the one-based site identifier 1+r*n+c for row r and column c.',
    'bonds': 'Undirected pairs of site identifiers [i,j], with the rightward and downward periodic bonds from site i at positions 2*(i-1) and 2*(i-1)+1, respectively.',
    'bond_weights': 'Entry e is the signed weight of bonds[e] in common relative units, earned when its endpoint labels differ.'
}

SOLUTION_FIELDS = {
    'spin_labels': 'Binary cut-side labels in spin_sites order. Entry i-1 is the label of site i and its physical spin is twice that label minus one.'
}


def generate_data(seed: int, profile: dict) -> dict:
    n = int(profile['side_length'])
    rng = random.Random(seed)
    sites = list(range(1, n * n + 1))
    bonds = []
    for i in sites:
        row, col = divmod(i - 1, n)
        right = sites[row * n + (col + 1) % n]
        down = sites[((row + 1) % n) * n + col]
        bonds.append([i, right])
        bonds.append([i, down])
    return {
        'side_length': n,
        'spin_sites': sites,
        'bonds': bonds,
        'bond_weights': [rng.gauss(0.0, 1.0) for _ in bonds],
        'feasibility_witness': {f'x_{i}': 0 for i in sites}
    }


def build_model(data: dict) -> Model:
    model = Model('toroidal_ising')
    x = [model.addVar(name=f'x_{i}', vtype='B', lb=0, ub=1) for i in data['spin_sites']]
    objective = quicksum(
        weight * (x[i - 1] + x[j - 1] - 2 * x[i - 1] * x[j - 1])
        for (i, j), weight in zip(data['bonds'], data['bond_weights'])
    )
    set_nonlinear_objective(model, objective, 'maximize')
    return model


def solution_from_model(data: dict, values: dict) -> dict:
    return {'spin_labels': [round(values[f'x_{i}']) for i in data['spin_sites']]}


def model_from_solution(data: dict, solution: dict) -> dict:
    labels = solution['spin_labels']
    return {f'x_{i}': labels[i - 1] for i in data['spin_sites']}
