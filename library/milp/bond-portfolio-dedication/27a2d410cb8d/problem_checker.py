import math
import random

OBJECTIVE_SENSE = 'minimize'


def _finite(value):
    try:
        return math.isfinite(value)
    except (TypeError, ValueError, OverflowError):
        return False


def _close(a, b):
    return abs(a - b) <= 1e-6 + 1e-6 * max(abs(a), abs(b))


def _above(value, bound):
    return value > bound and not _close(value, bound)


def _item(values, i):
    try:
        return values[i]
    except (IndexError, KeyError, TypeError):
        return None


def check_objects(data):
    errors = []
    names = data.get('bonds', [])
    coupons = data.get('coupon_rates', [])
    maturities = data.get('maturity_years', [])
    for i in range(max(data['num_bonds'], len(names))):
        name = _item(names, i)
        label = f'Bond {i}' if name is None else f'Bond {i} ({name})'
        missing = []
        if name is None or i >= data['num_bonds']:
            missing.append('a bond identifier at a declared bond index')
        coupon = _item(coupons, i)
        maturity = _item(maturities, i)
        if not _finite(coupon):
            missing.append('a finite annual coupon per unit of face value')
        if not _finite(maturity) or maturity < 1 or maturity != int(maturity):
            missing.append('a positive whole year for principal repayment')
        if missing:
            errors.append(f'{label} cannot define its coupon and principal payments. It requires ' + ' and '.join(missing) + '.')
    return errors


def _lot_bounds(data):
    total = math.fsum(data['liabilities'][t] for t in range(data['num_years']))
    return [math.ceil(total / data['bond_prices'][i] / data['lot_size']) for i in range(data['num_bonds'])]


def _receipts(data, face, year):
    payments = []
    for i in range(data['num_bonds']):
        maturity = data['maturity_years'][i]
        if 0 < year <= maturity:
            per_unit = data['coupon_rates'][i] + int(year == maturity)
            if per_unit != 0:
                if face[i] is None:
                    return None
                payments.append(per_unit * face[i])
    return math.fsum(payments)


def _vector(solution, field, size, errors):
    values = solution.get(field)
    try:
        length = len(values)
        if isinstance(values, (str, bytes, dict)):
            raise TypeError
    except TypeError:
        errors.append(f'{field} must be an array of length {size}.')
        return [None] * size
    if length != size:
        errors.append(f'{field} has length {length}, expected {size}.')
    result = [None] * size
    for i in range(min(size, length)):
        value = _item(values, i)
        if _finite(value):
            result[i] = float(value)
        else:
            errors.append(f'{field}[{i}] must be a finite number.')
    return result


def check_solution(data, solution):
    errors = check_objects(data)
    if errors:
        return errors
    n = data['num_bonds']
    h = data['num_years']
    face = _vector(solution, 'face_value_bought', n, errors)
    lots = _vector(solution, 'lots_bought', n, errors)
    trades = _vector(solution, 'trade_indicator', n, errors)
    surplus = _vector(solution, 'surplus', h + 1, errors)
    debt = _vector(solution, 'borrowing', h, errors)
    upfront = solution.get('upfront_investment')
    if not _finite(upfront):
        errors.append('upfront_investment must be a finite number.')
        upfront = None
    for field, values in (('face_value_bought', face), ('lots_bought', lots), ('surplus', surplus), ('borrowing', debt)):
        for i, value in enumerate(values):
            if value is not None and _above(0, value):
                errors.append(f'{field}[{i}] must be nonnegative.')
    size = data['lot_size']
    for i, bound in enumerate(_lot_bounds(data)):
        x, y, z = face[i], lots[i], trades[i]
        label = f'Bond {i} ({data["bonds"][i]})'
        if y is not None:
            if not _close(y, round(y)):
                errors.append(f'{label} has a nonintegral lot count.')
            if _above(y, bound):
                errors.append(f'{label} exceeds its limit of {bound} lots.')
            if x is not None and not _close(x, size * y):
                errors.append(f'{label} has face value inconsistent with its lot count.')
        if z is not None:
            if not (_close(z, 0) or _close(z, 1)):
                errors.append(f'{label} has a nonbinary trade indicator.')
            if x is not None and _above(x, size * bound * z):
                errors.append(f'{label} exceeds the face value allowed by its trade indicator.')
    initial_debt = debt[0] if h else 0.0
    if upfront is not None and initial_debt is not None and surplus[0] is not None and None not in face:
        purchase = math.fsum(data['bond_prices'][i] * face[i] for i in range(n))
        if not _close(upfront + initial_debt, purchase + surplus[0]):
            errors.append('Year 0 funding does not balance purchases and initial surplus.')
    for t in range(1, h + 1):
        receipts = _receipts(data, face, t)
        new_debt = debt[t] if t < h else 0.0
        if None in (receipts, surplus[t - 1], surplus[t], new_debt, debt[t - 1]):
            continue
        growth = 1 + data['reinvestment_rates'][t - 1]
        available = math.fsum((receipts, growth * surplus[t - 1], new_debt))
        required = math.fsum((data['liabilities'][t - 1], surplus[t], (growth + data['borrowing_spread']) * debt[t - 1]))
        if not _close(available, required):
            errors.append(f'Year {t} cash balance has available funds {available:g} and required funds {required:g}.')
    return errors


def solution_objective(data, solution):
    cost = math.fsum(data['fixed_cost'] * solution['trade_indicator'][i] + data['variable_cost'] * solution['face_value_bought'][i] for i in range(data['num_bonds']))
    return float(solution['upfront_investment'] + cost)


def random_solutions(data, seed, count):
    rng = random.Random(seed)
    n = data['num_bonds']
    h = data['num_years']
    size = data['lot_size']
    bounds = _lot_bounds(data)
    scale = max(1.0, math.fsum(data['liabilities']) / max(1, h))
    eligible = [i for i in range(n) if bounds[i] >= 1]
    results = []
    for k in range(count):
        lots = [0] * n
        if eligible and k % 5 != 1:
            selected = rng.sample(eligible, rng.randint(1, len(eligible)))
            for i in selected:
                limit = min(bounds[i], max(1, math.ceil(2 * bounds[i] / len(selected))))
                lots[i] = rng.randint(1, limit)
        face = [size * y for y in lots]
        trades = [int(y > 0 or rng.random() < 0.04) for y in lots]
        surplus = [0.0] * (h + 1)
        debt = [0.0] * h
        surplus[h] = rng.random() * scale
        for t in range(h, 0, -1):
            new_debt = debt[t] if t < h else 0.0
            needed = math.fsum((data['liabilities'][t - 1], surplus[t], -new_debt, -_receipts(data, face, t)))
            growth = 1 + data['reinvestment_rates'][t - 1]
            if needed >= 0:
                surplus[t - 1] = needed / growth
            else:
                debt[t - 1] = -needed / (growth + data['borrowing_spread'])
        purchase = math.fsum(data['bond_prices'][i] * face[i] for i in range(n))
        upfront = math.fsum((purchase, surplus[0], -debt[0] if h else 0.0))
        candidate = {'face_value_bought': face, 'lots_bought': lots, 'trade_indicator': trades, 'surplus': surplus, 'borrowing': debt, 'upfront_investment': upfront}
        if not check_solution(data, candidate):
            results.append(candidate)
    return results