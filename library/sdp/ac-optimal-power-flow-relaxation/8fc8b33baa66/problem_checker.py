import math
import random

import numpy as np


OBJECTIVE_SENSE = 'minimize'

# DIMACS-style relative errors, as the library measures an SDP solution, taken requirement by requirement because the
# requirements mix units (MW and MVAr, squared per-unit voltage, MVA, dollars per hour): the violations of each linear
# requirement, ||v||_2 / (1 + ||b||_1) with b that requirement's right-hand sides (the demands for the balances, the
# output limits, the squared voltage limits), and each semidefinite condition's max(0, -smallest eigenvalue) /
# (1 + ||b||_1) with b its constants (the squared voltage upper limits for X, the rating R for a line-end block, the
# unit entry for a cost block) must each be at most TOLERANCE.
TOLERANCE = 1e-5


def _vector(value, size, name, issues):
    """The solution's vector as a float array of the given length, or None with an issue."""
    try:
        array = np.array(value, dtype=float)
    except (TypeError, ValueError):
        issues.append(f'{name} must be a list of {size} numbers.')
        return None
    if array.shape != (size,):
        issues.append(f'{name} must be a list of {size} numbers; found shape {array.shape}.')
        return None
    if not np.all(np.isfinite(array)):
        issues.append(f'{name} has entries that are not finite numbers.')
        return None
    return array


def _voltage_product(value, n, issues):
    """The Hermitian X from n x n [real, imaginary] pairs, or from its real embedding [[A, -B], [B, A]] of order 2n;
    None with an issue when malformed or not Hermitian beyond the tolerance."""
    try:
        array = np.array(value, dtype=float)
    except (TypeError, ValueError):
        issues.append(f'voltage_product must be {n} x {n} [real, imaginary] pairs or the real {2 * n} x {2 * n} '
                      'embedding.')
        return None
    if not np.all(np.isfinite(array)):
        issues.append('voltage_product has entries that are not finite numbers.')
        return None
    if array.shape == (n, n, 2):
        matrix = array[..., 0] + 1j * array[..., 1]
        magnitude = 1.0 + float(np.max(np.abs(matrix)))
        asymmetry = float(np.max(np.abs(matrix - matrix.conj().T)))
        if asymmetry > TOLERANCE * magnitude:
            issues.append(f'voltage_product must be Hermitian; its largest |X[i,k] - conj(X[k,i])| is '
                          f'{asymmetry:.3g}.')
        return (matrix + matrix.conj().T) / 2.0
    if array.shape == (2 * n, 2 * n):
        magnitude = 1.0 + float(np.max(np.abs(array)))
        asymmetry = float(np.max(np.abs(array - array.T)))
        structure = max(float(np.max(np.abs(array[:n, :n] - array[n:, n:]))),
                        float(np.max(np.abs(array[:n, n:] + array[n:, :n]))))
        if asymmetry > TOLERANCE * magnitude or structure > TOLERANCE * magnitude:
            issues.append(f'voltage_product, given as a real embedding, must be [[A, -B], [B, A]] with A symmetric and '
                          f'B skew-symmetric; asymmetry {asymmetry:.3g}, block mismatch {structure:.3g}.')
        array = (array + array.T) / 2.0
        matrix = (array[:n, :n] + array[n:, n:]) / 2.0 + 1j * (array[n:, :n] - array[:n, n:]) / 2.0
        return (matrix + matrix.conj().T) / 2.0
    issues.append(f'voltage_product must have shape ({n}, {n}, 2) or ({2 * n}, {2 * n}); found {array.shape}.')
    return None


def _network(data):
    """The per-unit bus admittance matrix Y and, per branch, the terminal current rows of its from and to ends."""
    n = int(data['num_buses'])
    base = float(data['base_mva'])
    admittance = np.zeros((n, n), dtype=complex)
    for k in range(n):
        admittance[k, k] += complex(float(data['shunt_conductance'][k]), float(data['shunt_susceptance'][k])) / base
    terminals = []
    for ell, (f, t) in enumerate(data['line_endpoints']):
        f, t = int(f), int(t)
        series = 1.0 / complex(float(data['line_resistance'][ell]), float(data['line_reactance'][ell]))
        ratio = float(data['tap_ratio'][ell]) or 1.0
        shift = math.radians(float(data['phase_shift'][ell]))
        tap = ratio * complex(math.cos(shift), math.sin(shift))
        to_to = series + 0.5j * float(data['line_charging'][ell])
        from_from = to_to / (abs(tap) ** 2)
        from_to = -series / tap.conjugate()
        to_from = -series / tap
        admittance[f, f] += from_from
        admittance[f, t] += from_to
        admittance[t, f] += to_from
        admittance[t, t] += to_to
        terminals.append((((f, from_from), (t, from_to)), ((f, to_from), (t, to_to))))
    return admittance, terminals


def _end_power(data, terminals, matrix, ell, end):
    """Complex power base_mva * sum_i conj(a_i) X[u, i] entering branch ell at the given end u."""
    u = int(data['line_endpoints'][ell][end])
    return float(data['base_mva']) * sum(a.conjugate() * matrix[u, i] for i, a in terminals[ell][end])


def _costed(data):
    return [g for g in range(int(data['num_generators'])) if float(data['cost_quadratic'][g]) > 0.0]


def _relative(violations, constants):
    return float(np.linalg.norm(violations)) / (1.0 + float(np.sum(np.abs(constants))))


def check_solution(data, solution):
    n, h = int(data['num_buses']), int(data['num_generators'])
    keys = ('voltage_product', 'real_output', 'reactive_output', 'fuel_cost_epigraph')
    if not isinstance(solution, dict) or any(key not in solution for key in keys):
        return ['The solution must be a dict with the keys ' + ', '.join(keys) + '.']
    costed = _costed(data)
    issues = []
    matrix = _voltage_product(solution['voltage_product'], n, issues)
    p = _vector(solution['real_output'], h, 'real_output', issues)
    q = _vector(solution['reactive_output'], h, 'reactive_output', issues)
    t = _vector(solution['fuel_cost_epigraph'], len(costed), 'fuel_cost_epigraph', issues)
    if matrix is None or p is None or q is None or t is None:
        return issues
    base = float(data['base_mva'])
    vmin = np.array(data['voltage_min'], dtype=float) ** 2
    vmax = np.array(data['voltage_max'], dtype=float) ** 2

    smallest = float(np.linalg.eigvalsh(matrix)[0])
    error = max(0.0, -smallest) / (1.0 + float(np.sum(vmax)))
    if error > TOLERANCE:
        issues.append(f'X must be positive semidefinite (every eigenvalue of [[A, -B], [B, A]] at least 0); its smallest '
                      f'eigenvalue is {smallest:.6g} (relative error {error:.3g}).')

    admittance, terminals = _network(data)
    injection = base * np.sum(np.conj(admittance) * matrix, axis=1)  # base_mva tr(Y_k X) + j base_mva tr(Ytilde_k X)
    real_out = np.zeros(n)
    reactive_out = np.zeros(n)
    for g in range(h):
        k = int(data['generator_bus'][g])
        real_out[k] += p[g]
        reactive_out[k] += q[g]
    pd = np.array(data['real_demand'], dtype=float)
    qd = np.array(data['reactive_demand'], dtype=float)
    real_residual = injection.real + pd - real_out
    reactive_residual = injection.imag + qd - reactive_out
    error = _relative(np.concatenate([real_residual, reactive_residual]), np.concatenate([pd, qd]))
    if error > TOLERANCE:
        worst = int(np.argmax(np.maximum(np.abs(real_residual), np.abs(reactive_residual))))
        issues.append(f'The real and reactive power balances must hold at every bus; relative error {error:.3g}, worst '
                      f'bus {worst} with residuals {real_residual[worst]:.6g} MW and {reactive_residual[worst]:.6g} '
                      'MVAr.')

    limits = [np.array(data[key], dtype=float) for key in ('real_min', 'real_max', 'reactive_min', 'reactive_max')]
    output = np.concatenate([np.maximum(0.0, limits[0] - p), np.maximum(0.0, p - limits[1]),
                             np.maximum(0.0, limits[2] - q), np.maximum(0.0, q - limits[3])])
    error = _relative(output, np.concatenate(limits))
    if error > TOLERANCE:
        worst = int(np.argmax(output)) % h
        issues.append(f'Generator outputs must lie within their real and reactive limits; relative error {error:.3g}, '
                      f'worst generator {worst} (p = {p[worst]:.6g}, q = {q[worst]:.6g}).')

    diagonal = matrix.diagonal().real
    voltage = np.concatenate([np.maximum(0.0, vmin - diagonal), np.maximum(0.0, diagonal - vmax)])
    error = _relative(voltage, np.concatenate([vmin, vmax]))
    if error > TOLERANCE:
        worst = int(np.argmax(voltage)) % n
        issues.append(f'Every X[k,k] must lie within the squared voltage limits; relative error {error:.3g}, worst bus '
                      f'{worst} with X[k,k] = {diagonal[worst]:.6g}.')

    for ell in data['limited_lines']:
        ell = int(ell)
        rating = float(data['line_rating'][ell])
        for end, label in ((0, 'from'), (1, 'to')):
            power = _end_power(data, terminals, matrix, ell, end)
            block = np.array([[rating + power.real, power.imag], [power.imag, rating - power.real]])
            low = float(np.linalg.eigvalsh(block)[0])
            if max(0.0, -low) / (1.0 + abs(rating)) > TOLERANCE:
                issues.append(f'The apparent power at the {label} end of branch {ell} must be at most its rating '
                              f'{rating:.6g} MVA; it is {abs(power):.6g} (smallest eigenvalue {low:.6g}).')

    for position, g in enumerate(costed):
        alpha = float(data['cost_quadratic'][g])
        beta = float(data['cost_linear'][g])
        d = t[position] - beta * p[g]
        c = math.sqrt(2.0 * alpha) * p[g]
        low = float(np.linalg.eigvalsh(np.array([[1.0, c], [c, 2.0 * d]]))[0])
        if max(0.0, -low) / 2.0 > TOLERANCE:
            issues.append(f'The cost bound of generator {g} must be at least alpha p^2 + beta p = '
                          f'{alpha * p[g] ** 2 + beta * p[g]:.6g}; it is {t[position]:.6g} (smallest eigenvalue of '
                          f'[[1, c], [c, 2d]] {low:.6g}).')
    return issues


def solution_objective(data, solution):
    """Sum of beta[g] p[g] over generators with alpha[g] = 0 plus the cost bounds t[g] of the others."""
    costed = set(_costed(data))
    total = math.fsum(float(value) for value in solution['fuel_cost_epigraph'])
    for g in range(int(data['num_generators'])):
        if g not in costed:
            total += float(data['cost_linear'][g]) * float(solution['real_output'][g])
    return float(total)


def _power_flow(admittance, pv, pq, voltage, specified):
    """Newton-Raphson AC power flow in polar coordinates; the bus voltages, or None without convergence."""
    pvpq = pv + pq
    for _ in range(30):
        current = admittance @ voltage
        mismatch = voltage * np.conj(current) - specified
        residual = np.concatenate([mismatch[pvpq].real, mismatch[pq].imag])
        if not np.all(np.isfinite(residual)):
            return None
        if float(np.max(np.abs(residual), initial=0.0)) < 1e-11:
            return voltage
        normal = voltage / np.abs(voltage)
        d_angle = 1j * np.diag(voltage) @ np.conj(np.diag(current) - admittance * voltage[None, :])
        d_magnitude = np.diag(voltage) @ np.conj(admittance * normal[None, :]) + np.diag(np.conj(current) * normal)
        jacobian = np.block([[d_angle[np.ix_(pvpq, pvpq)].real, d_magnitude[np.ix_(pvpq, pq)].real],
                             [d_angle[np.ix_(pq, pvpq)].imag, d_magnitude[np.ix_(pq, pq)].imag]])
        try:
            step = np.linalg.solve(jacobian, -residual)
        except np.linalg.LinAlgError:
            return None
        angle, magnitude = np.angle(voltage), np.abs(voltage)
        angle[pvpq] += step[:len(pvpq)]
        magnitude[pq] += step[len(pvpq):]
        voltage = magnitude * np.exp(1j * angle)
    return None


def _share(total, low, high):
    """Split a bus total among its generators at a common fraction of their ranges; None when out of range."""
    lower, upper = float(np.sum(low)), float(np.sum(high))
    if upper - lower <= 1e-12:
        return low.copy() if abs(total - lower) <= 1e-9 * (1.0 + abs(total)) else None
    fraction = (total - lower) / (upper - lower)
    if fraction < 0.0 or fraction > 1.0:
        return None
    return low + fraction * (high - low)


def _dispatch_flow(data, admittance, at_bus, slack, p, voltage):
    """AC power flow for a dispatch p and generator voltage set points, enforcing reactive limits the standard way: a
    generator bus whose reactive need leaves its limits is held at the violated limit and its voltage released, and
    the flow is solved again. The bus voltages and the reactive outputs, or None."""
    n = len(voltage)
    base = float(data['base_mva'])
    qmin, qmax = (np.array(data[key], dtype=float) for key in ('reactive_min', 'reactive_max'))
    pd = np.array(data['real_demand'], dtype=float)
    qd = np.array(data['reactive_demand'], dtype=float)
    held = {}
    for _ in range(len(at_bus) + 1):
        pv = sorted(k for k in at_bus if k != slack and k not in held)
        pq = sorted([k for k in range(n) if k not in at_bus] + list(held))
        specified = np.array([(float(np.sum(p[at_bus.get(k, [])])) - pd[k] + 1j * (held.get(k, 0.0) - qd[k])) / base
                              for k in range(n)])
        voltage = _power_flow(admittance, pv, pq, voltage, specified)
        if voltage is None:
            return None
        injection = base * voltage * np.conj(admittance @ voltage)
        moved = False
        for k in pv:
            members = at_bus[k]
            need = float(injection[k].imag + qd[k])
            low, high = float(np.sum(qmin[members])), float(np.sum(qmax[members]))
            if need < low or need > high:
                held[k] = low if need < low else high
                moved = True
        if not moved:
            q = np.zeros(len(qmin))
            for k, members in at_bus.items():
                members = np.array(members)
                total = held[k] if k in held else float(injection[k].imag + qd[k])
                reactive = _share(total, qmin[members], qmax[members])
                if reactive is None:
                    return None
                q[members] = reactive
            return voltage, q, injection
    return None


def random_solutions(data, seed, count):
    """Rank-one points X = v v^H of the original AC problem: a random dispatch near a common fraction of the output
    ranges covering demand and losses, random generator voltage set points around a common level, and a
    Newton-Raphson power flow with the largest-range generator bus as slack and reactive limits enforced; the slack's
    real output is read off the converged injections. Points outside some limit are dropped (every returned point
    passes check_solution)."""
    n, h = int(data['num_buses']), int(data['num_generators'])
    rng = random.Random(seed)
    admittance, _ = _network(data)
    pmin, pmax = (np.array(data[key], dtype=float) for key in ('real_min', 'real_max'))
    pd = np.array(data['real_demand'], dtype=float)
    vlow, vhigh = np.array(data['voltage_min'], dtype=float), np.array(data['voltage_max'], dtype=float)
    at_bus = {}
    for g, k in enumerate(int(k) for k in data['generator_bus']):
        at_bus.setdefault(k, []).append(g)
    if not at_bus:
        return []
    slack = max(at_bus, key=lambda k: float(np.sum(pmax[at_bus[k]] - pmin[at_bus[k]])))
    costed = _costed(data)
    demand = float(np.sum(pd)) + float(np.sum(data['shunt_conductance']))
    span = float(np.sum(pmax - pmin))
    solutions = []
    for _ in range(max(0, int(count)) * 8):
        if len(solutions) >= count:
            break
        level = (demand * (1.0 + rng.uniform(0.0, 0.04)) - float(np.sum(pmin))) / span if span > 0.0 else 0.0
        p = pmin + np.clip([level + rng.uniform(-0.15, 0.15) for _ in range(h)], 0.0, 1.0) * (pmax - pmin)
        common = rng.uniform(0.35, 0.75)
        voltage = np.ones(n, dtype=complex)
        for k in at_bus:
            share = min(1.0, max(0.0, common + rng.uniform(-0.05, 0.05)))
            voltage[k] = vlow[k] + share * (vhigh[k] - vlow[k])
        flow = _dispatch_flow(data, admittance, at_bus, slack, p, voltage)
        if flow is None:
            continue
        voltage, q, injection = flow
        members = np.array(at_bus[slack])
        real = _share(float(injection[slack].real + pd[slack]), pmin[members], pmax[members])
        if real is None:
            continue
        p[members] = real
        matrix = np.outer(voltage, voltage.conj())
        t = []
        for g in costed:
            cost = float(data['cost_quadratic'][g]) * p[g] ** 2 + float(data['cost_linear'][g]) * p[g]
            t.append(cost + rng.choice((0.0, rng.uniform(0.0, 0.01) * (1.0 + abs(cost)))))
        candidate = {'voltage_product': np.stack([matrix.real, matrix.imag], axis=-1).tolist(),
                     'real_output': p.tolist(), 'reactive_output': q.tolist(), 'fuel_cost_epigraph': t}
        if not check_solution(data, candidate):
            solutions.append(candidate)
    return solutions
