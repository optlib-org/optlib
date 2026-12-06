import math
import numpy as np
from pyscipopt import Model, quicksum
from pyscipopt.recipes.nonlinear import set_nonlinear_objective


DATA_FIELDS = {
    'n': 'Number of double-differenced ambiguities in this instance, a dimensionless count.',
    'real_vector': 'real_vector[i] is the real-valued least-squares estimate of ambiguity i in carrier cycles.',
    'covariance_matrix': 'covariance_matrix[i][j] is the covariance of estimates i and j in cycles squared, with both axes in real_vector order.',
    'generation_inputs': 'Simulation provenance: case is the experiment number and requested_n is the supplied dimension setting for Cases 1 through 7, in ambiguities. Case 8 has 20 ambiguities. lower[i][j] is the dimensionless entry of L for j < i. normal_matrix[r][j] is the dimensionless Gaussian QR input or Case 7 Gram input A in row and column order. diagonal[i] is the ith entry of D in cycles squared. In Case 8, k is the base-two logarithm of the specified spectral condition number.'
}

SOLUTION_FIELDS = {
    'a': 'a[i] is the signed integer cycle count for double-differenced ambiguity i, in real_vector order.'
}


def _open_uniform(rng, count):
    return (rng.integers(0, 2**52, size=count) + 0.5) * 2.0**-52


def _covariance(rng, n, case, k):
    inputs = {'case': case}
    if case <= 4:
        inputs['lower'] = [rng.standard_normal(i).tolist() for i in range(n)]
        lower = np.eye(n, dtype=np.longdouble)
        for i, row in enumerate(inputs['lower']):
            lower[i, :i] = row
        basis = lower.T
    else:
        normal = rng.standard_normal((n, n))
        inputs['normal_matrix'] = normal.tolist()
        if case == 7:
            basis = normal.T.astype(np.longdouble)
        else:
            orthogonal, _ = np.linalg.qr(normal)
            basis = orthogonal.astype(np.longdouble)

    if case == 7:
        gram = basis @ basis.T
    else:
        if case in (1, 5):
            diagonal = _open_uniform(rng, n).tolist()
        elif case == 2:
            diagonal = [1.0 / (n - i) for i in range(n)]
        elif case == 3:
            diagonal = [1.0 / (i + 1) for i in range(n)]
        elif case == 4:
            diagonal = [200.0] * 3 + [0.1] * (n - 3)
        else:
            exponent = n / 4 if case == 6 else k / 2
            low, high = 2.0**(-exponent), 2.0**exponent
            # The unspecified interior spectrum is sampled uniformly on the linear scale.
            interior = low + (high - low) * _open_uniform(rng, n - 2)
            diagonal = [low] + interior.tolist() + [high]
            if case == 8:
                inputs['k'] = k
        inputs['diagonal'] = diagonal
        gram = (basis * np.asarray(diagonal, dtype=np.longdouble)) @ basis.T

    upper = np.triu(gram.astype(float))
    covariance = (upper + np.triu(upper, 1).T).tolist()
    return covariance, inputs


def _factor(q):
    # Fraction-free reverse elimination gives exact pivot signs for the stored floats.
    n = len(q)
    ratios = [[float(x).as_integer_ratio() for x in row] for row in q]
    scale = max(den for row in ratios for _, den in row)
    work = [[num * (scale // den) for num, den in row] for row in ratios]
    c = [[0.0] * n for _ in range(n)]
    previous = 1
    for k in range(n - 1, -1, -1):
        pivot = work[k][k]
        if pivot <= 0:
            raise ValueError('The stored covariance has a nonpositive Cholesky pivot.')
        c[k][k] = math.sqrt(pivot / (previous * scale))
        for i in range(k):
            c[i][k] = (work[i][k] / pivot) * c[k][k]
        for i in range(k):
            for j in range(i, k):
                work[i][j] = (pivot * work[i][j] - work[i][k] * work[j][k]) // previous
        previous = pivot
    return c


def _backsolve(estimate, c, counts=None):
    n = len(estimate)
    a = [0] * n if counts is None else list(counts)
    y = [0.0] * n
    for i in range(n - 1, -1, -1):
        tail = [c[i][j] * y[j] for j in range(i + 1, n)]
        if counts is None:
            center = math.fsum([estimate[i]] + tail)
            base = math.trunc(center)
            if abs(center - base) > 0.5:
                base += 1 if center > 0 else -1
            a[i] = base
        y[i] = math.fsum([a[i], -estimate[i]] + [-term for term in tail]) / c[i][i]
    return a, y


def generate_data(seed: int, profile: dict) -> dict:
    requested_n = int(profile['n'])
    case = int(profile['case'])
    k = int(profile['k'])
    n = 20 if case == 8 else requested_n
    rng = np.random.default_rng(seed)
    estimate = (100.0 * rng.standard_normal(n)).tolist()
    q, inputs = _covariance(rng, n, case, k)
    inputs['requested_n'] = requested_n
    try:
        c = _factor(q)
    except ValueError:
        # Cover Gram accumulation and storage error if rounding destroyed positive definiteness.
        largest = max(q[i][i] for i in range(n))
        unit = float(np.finfo(np.longdouble).eps)
        allowance = (n + 1) * (math.ulp(largest) + 4 * n * unit * largest)
        for i in range(n):
            q[i][i] = math.nextafter(q[i][i] + allowance, math.inf)
        c = _factor(q)
    b, _ = _backsolve(estimate, c)
    return {'n': n, 'real_vector': estimate, 'covariance_matrix': q,
            'generation_inputs': inputs,
            'feasibility_witness': {f'a_{i + 1}': b[i] for i in range(n)}}


def _up(value):
    return math.nextafter(value, math.inf)


def build_model(data: dict) -> Model:
    n = data['n']
    estimate = data['real_vector']
    q = data['covariance_matrix']
    c = _factor(q)
    _, residual = _backsolve(estimate, c)
    radius = _up(math.hypot(*residual))
    lower, upper = [], []
    for i in range(n):
        width = _up(_up(math.sqrt(q[i][i])) * radius)
        lower.append(math.floor(math.nextafter(estimate[i] - width, -math.inf)))
        upper.append(math.ceil(_up(estimate[i] + width)))

    limit = [0.0] * n
    for i in range(n - 1, -1, -1):
        height = _up(max(abs(lower[i] - estimate[i]), abs(upper[i] - estimate[i])))
        tail = [_up(abs(c[i][j]) * limit[j]) for j in range(i + 1, n)]
        limit[i] = _up(_up(math.fsum([height] + tail)) / c[i][i])

    model = Model('GNSSILS')
    a = [model.addVar(name=f'a_{i + 1}', vtype='I', lb=lower[i], ub=upper[i]) for i in range(n)]
    y = [model.addVar(name=f'y_{i + 1}', vtype='C', lb=-limit[i], ub=limit[i]) for i in range(n)]
    for i in range(n):
        row = quicksum(c[i][j] * y[j] for j in range(i, n))
        model.addCons(row == a[i] - estimate[i], name=f'whiten_{i + 1}')
    set_nonlinear_objective(model, quicksum(v * v for v in y), 'minimize')
    return model


def solution_from_model(data, values) -> dict:
    return {'a': [int(round(values[f'a_{i + 1}'])) for i in range(data['n'])]}


def model_from_solution(data, solution) -> dict:
    a, y = _backsolve(data['real_vector'], _factor(data['covariance_matrix']), solution['a'])
    values = {f'a_{i + 1}': count for i, count in enumerate(a)}
    values.update({f'y_{i + 1}': value for i, value in enumerate(y)})
    return values
