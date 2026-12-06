import math
import random
from itertools import chain, product
from pyscipopt import Model, quicksum
from pyscipopt.recipes.nonlinear import set_nonlinear_objective


parameter_schema = [
    {'name': 'site_budget', 'type': 'integer', 'default': 64, 'minimum': 8, 'maximum': 512, 'role': 'size', 'description': 'Maximum number of sites in the complete cubic grid.'}
]

DATA_FIELDS = {
    'elements': 'Ordered chemical symbols indexed by species t. The void is a separate label.',
    'formula_counts': 'Number of ions of species t per formula unit, in elements order.',
    'formula_units': 'Number Z of formula units per cubic cell.',
    'stoichiometry': 'Number of ions of species t per cell, equal to Z times formula_counts[t].',
    'cell_edge_angstrom': 'Fixed cubic cell edge in angstroms.',
    'grid_resolution': 'Number g of candidate sites along each cell axis.',
    'fractional_positions': 'Dimensionless coordinates [p][axis] in x,y,z order, with site p=(i*g+j)*g+h at [i/g,j/g,h/g].',
    'ionic_charges': 'Formal ionic charge in elementary-charge units, indexed by species t.',
    'buckingham_parameters': 'One record per unordered pair of element indices t,u in lexicographic order with t<=u. A is in eV, rho in angstroms and C in eV times angstroms to the sixth power.',
    'pair_energy_coefficients': 'Ordered half-weighted interaction energies [p][q][t][u] in eV for species t at site p and u at site q, including periodic images and the same-ion Ewald self correction.'
}

SOLUTION_FIELDS = {
    'site_allocation': 'Binary matrix [p][label] selecting one label per site, in elements order followed by the void.'
}

REFERENCE_CELLS = [
    ['SrTiO3', 1, 3.9], ['SrTiO3', 8, 7.8], ['SrTiO3', 27, 11.7],
    ['Y2O3', 16, 10.7], ['Y2Ti2O7', 8, 10.2],
    ['MgAl2O4', 8, 8.2], ['Ca3Al2Si3O12', 8, 11.9]
]
# Assumed formal ionic charges in elementary-charge units.
CHARGES = {'Sr': 2, 'Ti': 4, 'Y': 3, 'Mg': 2, 'Al': 3, 'Ca': 2, 'Si': 4, 'O': -2}
# Synthetic Buckingham parameters for pairs containing oxygen.
OXYGEN_PAIRS = {
    'O': [22764, 0.149, 27.88], 'Sr': [1952, 0.337, 0],
    'Ti': [754, 0.387, 0], 'Y': [1345, 0.349, 0], 'Mg': [1429, 0.295, 0],
    'Al': [1460, 0.299, 0], 'Ca': [2152, 0.309, 0], 'Si': [1284, 0.321, 10.66]
}


def _parse_formula(formula):
    elements = []
    counts = []
    pos = 0
    while pos < len(formula):
        start = pos
        pos += 1
        while pos < len(formula) and formula[pos].islower():
            pos += 1
        elements.append(formula[start:pos])
        start = pos
        while pos < len(formula) and formula[pos].isdigit():
            pos += 1
        counts.append(int(formula[start:pos] or '1'))
    return elements, counts


def _eligible_cells(g):
    catalogue = list(REFERENCE_CELLS)
    has_single = {formula for formula, units, edge in catalogue if units == 1}
    for formula, units, edge in REFERENCE_CELLS:
        if formula not in has_single:
            # Synthetic single-unit cells preserve volume per formula unit.
            catalogue.append([formula, 1, edge / units ** (1.0 / 3.0)])
            has_single.add(formula)
    eligible = []
    for formula, units, edge in catalogue:
        elements, counts = _parse_formula(formula)
        ions = units * sum(counts)
        if ions <= g ** 3 and (g == 8 or ions <= 40):
            eligible.append([elements, counts, units, edge])
    return eligible


def _pair_parameters(elements):
    records = []
    for t, first in enumerate(elements):
        for u in range(t, len(elements)):
            second = elements[u]
            if first == 'O':
                amplitude, rho, dispersion = OXYGEN_PAIRS[second]
            elif second == 'O':
                amplitude, rho, dispersion = OXYGEN_PAIRS[first]
            else:
                amplitude, rho, dispersion = 0, 1, 0
            records.append({'t': t, 'u': u, 'A': amplitude, 'rho': rho, 'C': dispersion})
    return records


def _reciprocal_modes(edge, eta):
    wave = 2.0 * math.pi / edge
    cutoff = 16.0 * eta
    limit = math.floor(cutoff / wave)
    modes = []
    for h, j, k in product(range(-limit, limit + 1), repeat=3):
        norm2 = wave ** 2 * (h*h + j*j + k*k)
        if 0.0 < norm2 <= cutoff ** 2:
            weight = 4.0 * math.pi / edge ** 3 * math.exp(-norm2 / (4.0 * eta ** 2)) / norm2
            modes.append([h, j, k, weight])
    return modes


def _energy_block(offset, g, edge, eta, modes, cosines, charges, records):
    i, j, h = offset
    real_cutoff = 8.0 / eta
    # Wrapped coordinates have magnitude at most half a cell on each axis.
    limit = math.ceil(max(real_cutoff, 12.0) / edge + 0.5)
    real_terms = []
    short_radii = []
    for mx, my, mz in product(range(-limit, limit + 1), repeat=3):
        norm2 = (i + g*mx) ** 2 + (j + g*my) ** 2 + (h + g*mz) ** 2
        if norm2 == 0:
            continue
        radius = edge * math.sqrt(norm2) / g
        if radius <= real_cutoff:
            real_terms.append(math.erfc(eta * radius) / radius)
        if radius <= 12.0:
            short_radii.append(radius)
    reciprocal = math.fsum(w * cosines[(hx*i + hy*j + hz*h) % g] for hx, hy, hz, w in modes)
    green = math.fsum(real_terms) + reciprocal - math.pi / (edge ** 3 * eta ** 2)
    onsite = i == j == h == 0
    if onsite:
        green -= 2.0 * eta / math.sqrt(math.pi)
    block = [[0.0 for u in charges] for t in charges]
    for pair in records:
        t, u = pair['t'], pair['u']
        if onsite and t != u:
            continue
        amplitude, rho, dispersion = pair['A'], pair['rho'], pair['C']
        short = 0.0
        if amplitude or dispersion:
            short = math.fsum(amplitude * math.exp(-r / rho) - dispersion / r ** 6 for r in short_radii)
        energy = 0.5 * (14.39964548 * charges[t] * charges[u] * green + short)
        block[t][u] = block[u][t] = energy
    return block


def _energy_tensor(sites, g, edge, charges, records):
    eta = 5.0 / edge
    modes = _reciprocal_modes(edge, eta)
    cosines = [math.cos(2.0 * math.pi * s / g) for s in range(g)]
    half = range(g // 2 + 1)
    # The spherical periodic image sums are invariant under each axis reflection.
    blocks = [[[_energy_block([i, j, h], g, edge, eta, modes, cosines, charges, records)
                for h in half] for j in half] for i in half]
    wrap = [min(s, g - s) for s in range(g)]
    return [[blocks[wrap[abs(i-x)]][wrap[abs(j-y)]][wrap[abs(h-z)]]
             for x, y, z in sites] for i, j, h in sites]


def generate_data(seed: int, profile: dict) -> dict:
    budget = int(profile['site_budget'])
    g = 1
    while (g + 1) ** 3 <= budget:
        g += 1
    rng = random.Random(seed)
    eligible = _eligible_cells(g)
    # Each eligible cell has equal probability of appearing first.
    rng.shuffle(eligible)
    elements, counts, units, edge = eligible[0]
    stoich = [units * count for count in counts]
    k = len(elements)
    labels = [t for t, count in enumerate(stoich) for _ in range(count)]
    labels.extend([k] * (g ** 3 - sum(stoich)))
    rng.shuffle(labels)
    witness = {f'x_{p}_{l}': int(label == l) for p, label in enumerate(labels) for l in range(k + 1)}
    sites = [[i, j, h] for i, j, h in product(range(g), repeat=3)]
    charges = [CHARGES[element] for element in elements]
    records = _pair_parameters(elements)
    return {
        'elements': elements, 'formula_counts': counts, 'formula_units': units,
        'stoichiometry': stoich, 'cell_edge_angstrom': edge, 'grid_resolution': g,
        'fractional_positions': [[i/g, j/g, h/g] for i, j, h in sites],
        'ionic_charges': charges, 'buckingham_parameters': records,
        'pair_energy_coefficients': _energy_tensor(sites, g, edge, charges, records),
        'feasibility_witness': witness
    }


def build_model(data: dict) -> Model:
    model = Model('PeriodicIonAllocation')
    n = len(data['fractional_positions'])
    k = len(data['elements'])
    x = [[model.addVar(name=f'x_{p}_{l}', vtype='B', lb=0, ub=1)
          for l in range(k + 1)] for p in range(n)]
    for p in range(n):
        model.addCons(quicksum(x[p]) == 1, name=f'occupancy_{p}')
    for t, count in enumerate(data['stoichiometry']):
        model.addCons(quicksum(x[p][t] for p in range(n)) == count, name=f'stoichiometry_{t}')
    alpha = data['pair_energy_coefficients']
    onsite = (alpha[p][p][t][t] * x[p][t] for p in range(n) for t in range(k))
    pairs = ((alpha[p][q][t][u] + alpha[q][p][u][t]) * x[p][t] * x[q][u]
             for p in range(n) for q in range(p + 1, n) for t in range(k) for u in range(k))
    energy = quicksum(chain(onsite, pairs))
    set_nonlinear_objective(model, energy, 'minimize')
    return model


def solution_from_model(data, values) -> dict:
    width = len(data['elements']) + 1
    return {'site_allocation': [[int(round(values[f'x_{p}_{l}'])) for l in range(width)]
                                for p in range(len(data['fractional_positions']))]}


def model_from_solution(data, solution) -> dict:
    allocation = solution['site_allocation']
    return {f'x_{p}_{l}': allocation[p][l] for p in range(len(data['fractional_positions']))
            for l in range(len(data['elements']) + 1)}