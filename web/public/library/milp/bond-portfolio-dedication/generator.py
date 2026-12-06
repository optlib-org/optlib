import math
import random
from pyscipopt import Model, quicksum


DATA_FIELDS = {
    'num_bonds': 'Number of bond issues available at purchase.',
    'num_years': 'Number H of annual payment dates after purchase at year 0.',
    'bonds': 'Distinct issue identifiers in zero-based bond index order.',
    'bond_prices': 'Purchase price in currency units per unit of face value, in bond order.',
    'coupon_rates': 'Annual coupon per unit of face value as a decimal, in bond order.',
    'maturity_years': 'Whole years from purchase to principal repayment, in bond order.',
    'liabilities': 'Currency due at annual payment dates, ordered from year 1 through H.',
    'reinvestment_rates': 'Decimal one-year deposit rates, ordered by starting year 0 through H-1.',
    'borrowing_spread': 'Annual decimal rate premium over the deposit rate for one-year borrowing.',
    'lot_size': 'Common face value in currency units per whole lot.',
    'fixed_cost': 'Currency charged once per activated bond issue.',
    'variable_cost': 'Currency charged per unit of face value purchased.',
    'curve_premium': 'Long-term premium of the synthetic government spot curve over 4%, in annual decimal rate units.'
}

SOLUTION_FIELDS = {
    'face_value_bought': 'Initial purchase in currency units of face value, in bond order.',
    'lots_bought': 'Whole lots purchased initially, in bond order.',
    'trade_indicator': 'Binary trade activation in bond order, including any activated zero purchases.',
    'surplus': 'Cash remaining after each balance in currency units, ordered from year 0 through H.',
    'borrowing': 'One-year borrowing in currency units, ordered by origination year 0 through H-1.',
    'upfront_investment': 'Signed amount of cash supplied at purchase, in currency units.'
}


def generate_data(seed: int, profile: dict) -> dict:
    rng = random.Random(seed)
    n = int(profile['num_bonds'])
    h = min(n, 10) + min(20, 4 * max(n - 10, 0) // 5)
    witness = {f'{family}_{i}': 0 for family in ('x', 'y', 'z') for i in range(n)}
    bonds = []
    maturities = []
    coupon_ticks = []
    ticks_by_year = [[] for _ in range(h)]
    if n >= 10:
        bonds = ['DS-8-06', 'DS-8-03', 'DS-7-07', 'DS-7-04', 'DS-6-11', 'DS-6-09', 'DS-6-02', 'DS-5-05', 'DS-5-03', 'DS-4-02']
        for bond in bonds:
            _, percent, year = bond.split('-')
            maturity = 2000 + int(year) - 2001
            tick = 8 * int(percent)
            maturities.append(maturity)
            coupon_ticks.append(tick)
            ticks_by_year[maturity - 1].append(tick)

    for j in range(n - len(bonds)):
        depth = min(len(ticks) for ticks in ticks_by_year)
        year = rng.choice([t for t in range(h) if len(ticks_by_year[t]) == depth])
        sector_start = year - year % 2
        sector_ticks = [tick for ticks in ticks_by_year[sector_start:sector_start + 2] for tick in ticks]
        lower_count = sum(tick <= 44 for tick in sector_ticks)
        upper_count = len(sector_ticks) - lower_count
        bands = []
        if lower_count <= upper_count:
            bands.append(range(8, 45))
        if upper_count <= lower_count:
            bands.append(range(45, 81))
        band = rng.choice(bands)
        tick = rng.choice([quote for quote in band if quote not in ticks_by_year[year]])
        ticks_by_year[year].append(tick)
        bonds.append(f'SYN-{j + 1}')
        maturities.append(year + 1)
        coupon_ticks.append(tick)

    coupons = [tick / 800 for tick in coupon_ticks]
    premium = rng.uniform(0.014, 0.016)
    discounts = []
    for k in range(1, h + 1):
        spot = 0.04 + premium - 0.002 * math.exp(-k / 4)
        discounts.append((1 + spot) ** (-k))
    prices = []
    for c, m in zip(coupons, maturities):
        present_value = c * sum(discounts[:m]) + discounts[m - 1]
        prices.append(round(10000 * present_value) / 10000)

    payments = [80000, 100000, 110000, 120000, 140000, 120000, 90000, 50000, 75000, 150000]
    liabilities = payments[:h]
    for t in range(len(payments), h):
        reference = payments[t % len(payments)]
        liabilities.append(rng.randint(reference * 92 // 100, reference * 108 // 100))
    rates = [0.04] * h
    witness[f's_{h}'] = 0
    for t in range(h - 1, -1, -1):
        witness[f'b_{t}'] = 0
        witness[f's_{t}'] = (liabilities[t] + witness[f's_{t + 1}']) / (1 + rates[t])
    witness['v'] = witness['s_0']
    return {
        'num_bonds': n, 'num_years': h, 'bonds': bonds, 'bond_prices': prices,
        'coupon_rates': coupons, 'maturity_years': maturities,
        'liabilities': liabilities, 'reinvestment_rates': rates, 'borrowing_spread': 0.02,
        'lot_size': 1000, 'fixed_cost': 20, 'variable_cost': 0.01,
        'curve_premium': premium, 'feasibility_witness': witness
    }


def build_model(data: dict) -> Model:
    model = Model('DedicationMIPAll')
    issues = range(data['num_bonds'])
    h = data['num_years']
    prices = data['bond_prices']
    coupons = data['coupon_rates']
    maturities = data['maturity_years']
    liabilities = data['liabilities']
    rates = data['reinvestment_rates']
    spread = data['borrowing_spread']
    q = data['lot_size']
    total_due = sum(liabilities)
    lot_cap = [math.ceil(total_due / (p * q)) for p in prices]
    face_cap = [q * k for k in lot_cap]
    cash_cap = total_due + sum(face_cap[i] * (1 + maturities[i] * coupons[i]) for i in issues)

    x = [model.addVar(name=f'x_{i}', vtype='C', lb=0, ub=face_cap[i]) for i in issues]
    y = [model.addVar(name=f'y_{i}', vtype='I', lb=0, ub=lot_cap[i]) for i in issues]
    z = [model.addVar(name=f'z_{i}', vtype='B', lb=0, ub=1) for i in issues]
    s = [model.addVar(name=f's_{t}', vtype='C', lb=0, ub=cash_cap) for t in range(h + 1)]
    b = [model.addVar(name=f'b_{t}', vtype='C', lb=0, ub=cash_cap) for t in range(h)]
    v = model.addVar(name='v', vtype='C', lb=None, ub=None)

    for i in issues:
        model.addCons(x[i] == q * y[i], name=f'lot_{i}')
        model.addCons(x[i] <= face_cap[i] * z[i], name=f'activation_{i}')
    model.addCons(v + b[0] == quicksum(prices[i] * x[i] for i in issues) + s[0], name='purchase')
    for t in range(1, h + 1):
        gross = 1 + rates[t - 1]
        inflows = [gross * s[t - 1]]
        if t < h:
            inflows.append(b[t])
        inflows.extend((coupons[i] + int(t == maturities[i])) * x[i] for i in issues if t <= maturities[i])
        model.addCons(quicksum(inflows) == liabilities[t - 1] + s[t] + (gross + spread) * b[t - 1], name=f'balance_{t}')
    fees = quicksum(data['fixed_cost'] * z[i] + data['variable_cost'] * x[i] for i in issues)
    model.setObjective(v + fees, 'minimize')
    return model


def solution_from_model(data, values) -> dict:
    issues = range(data['num_bonds'])
    h = data['num_years']
    return {
        'face_value_bought': [float(values[f'x_{i}']) for i in issues],
        'lots_bought': [int(round(values[f'y_{i}'])) for i in issues],
        'trade_indicator': [int(round(values[f'z_{i}'])) for i in issues],
        'surplus': [float(values[f's_{t}']) for t in range(h + 1)],
        'borrowing': [float(values[f'b_{t}']) for t in range(h)],
        'upfront_investment': float(values['v'])
    }


def model_from_solution(data, solution) -> dict:
    values = {'v': solution['upfront_investment']}
    for i in range(data['num_bonds']):
        values[f'x_{i}'] = solution['face_value_bought'][i]
        values[f'y_{i}'] = solution['lots_bought'][i]
        values[f'z_{i}'] = solution['trade_indicator'][i]
    for t in range(data['num_years'] + 1):
        values[f's_{t}'] = solution['surplus'][t]
        if t < data['num_years']:
            values[f'b_{t}'] = solution['borrowing'][t]
    return values
