import itertools


parameter_schema = [
    {'name': 'num_units', 'type': 'integer', 'default': 3, 'minimum': 3, 'maximum': 3, 'role': 'size', 'description': 'Number of generating units.'},
    {'name': 'num_periods', 'type': 'integer', 'default': 4, 'minimum': 4, 'maximum': 4, 'role': 'size', 'description': 'Number of consecutive dispatch periods.'}
]

DATA_FIELDS = {
    'num_units': 'Dimensionless count of generating units in unit order.',
    'num_periods': 'Dimensionless count of dispatch periods in chronological order.',
    'linear_costs': 'Linear cost per output unit, indexed by unit.',
    'quartic_costs': 'Quartic cost per fourth power of an output unit, indexed by unit.',
    'output_lower_bounds': 'Minimum output in output units, indexed by period then unit.',
    'output_upper_bounds': 'Maximum output in output units, indexed by period then unit.',
    'ramp_lower_bounds': 'Minimum signed change from the previous period in output units, indexed by unit.',
    'ramp_upper_bounds': 'Maximum signed change from the previous period in output units, indexed by unit.',
    'period_demands': 'Minimum combined output of all units in output units, indexed by period.',
    'unit_one_total_minimum': 'Minimum cumulative output of the first unit in summed period-output units.'
}

SOLUTION_FIELDS = {
    'moments': 'Scalar y_i1_..._id is the moment of the product of the listed output coordinates, in output units to power d. Indices are one-based in period-then-unit order, sorted with repetitions, for degrees 1 through 4. The constant moment equals 1.'
}


def generate_data(seed: int, profile: dict) -> dict:
    units = int(profile['num_units'])
    periods = int(profile['num_periods'])
    return {
        'num_units': units,
        'num_periods': periods,
        'linear_costs': [2.3, 1.7, 2.2],
        'quartic_costs': [0.0001, 0.0001, 0.00015],
        'output_lower_bounds': [[0, 43, 3]] + [[0] * units for _ in range(1, periods)],
        'output_upper_bounds': [[21, 57, 16]] + [[90, 120, 60] for _ in range(1, periods)],
        'ramp_lower_bounds': [-7, -7, -7],
        'ramp_upper_bounds': [6, 7, 6],
        'period_demands': [60, 50, 70, 85],
        'unit_one_total_minimum': 76
    }


def _basis(n, order):
    return [indices for degree in range(order + 1)
            for indices in itertools.combinations_with_replacement(range(1, n + 1), degree)]


def _moment(indices):
    return 'y_' + '_'.join(str(i) for i in sorted(indices))


def build_model(data: dict) -> dict:
    units = data['num_units']
    periods = data['num_periods']
    n = units * periods
    scalars = [{'name': _moment(indices), 'lower': None, 'upper': None}
               for indices in _basis(n, 4) if indices]
    matrices = []
    constraints = []
    costs = []
    local_basis = _basis(n, 1)

    def add_block(name, basis, constant, linear):
        # Each entry is the moment functional applied to the basis product times the affine slack.
        matrices.append({'name': name, 'size': len(basis)})
        for row, left in enumerate(basis):
            for col in range(row, len(basis)):
                product = left + basis[col]
                terms = [[[name, row, col], 1.0]]
                rhs = 0.0
                if not product:
                    rhs = float(constant)
                elif constant:
                    terms.append([_moment(product), -float(constant)])
                for i, coefficient in linear:
                    terms.append([_moment(product + (i,)), -float(coefficient)])
                constraints.append({'name': f'{name}_{row}_{col}', 'terms': terms,
                                    'lower': rhs, 'upper': rhs})

    add_block('M', _basis(n, 2), 1.0, [])
    for t in range(periods):
        first = t * units + 1
        for g in range(units):
            i = first + g
            suffix = f'_{t + 1}_{g + 1}'
            costs.append([_moment((i,)), float(data['linear_costs'][g])])
            costs.append([_moment((i,) * 4), float(data['quartic_costs'][g])])
            add_block('Lower' + suffix, local_basis, -data['output_lower_bounds'][t][g], [(i, 1)])
            add_block('Upper' + suffix, local_basis, data['output_upper_bounds'][t][g], [(i, -1)])
            if t > 0:
                prev = i - units
                add_block('RampLo' + suffix, local_basis, -data['ramp_lower_bounds'][g], [(i, 1), (prev, -1)])
                add_block('RampHi' + suffix, local_basis, data['ramp_upper_bounds'][g], [(i, -1), (prev, 1)])
        add_block(f'Demand_{t + 1}', local_basis, -data['period_demands'][t],
                  [(first + g, 1) for g in range(units)])
    add_block('Total_1', local_basis, -data['unit_one_total_minimum'],
              [(t * units + 1, 1) for t in range(periods)])
    return {'sense': 'minimize', 'matrices': matrices, 'scalars': scalars,
            'objective': {'constant': 0.0, 'terms': costs}, 'constraints': constraints}
