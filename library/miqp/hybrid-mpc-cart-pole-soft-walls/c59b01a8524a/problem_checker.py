import random
import numpy as np

OBJECTIVE_SENSE = 'minimize'


def _le(left, right):
    tolerance = 1e-6 + 1e-6 * np.maximum(np.abs(left), np.abs(right))
    return np.isfinite(left) & np.isfinite(right) & (left - right <= tolerance)


def _equal(left, right):
    return _le(left, right) & _le(right, left)


def _plant(data):
    h = data['sample_time']
    mc, mp = data['cart_mass'], data['pole_mass']
    length, gravity = data['pole_length'], data['gravity']
    A = np.eye(4)
    A[0, 2] = A[1, 3] = h
    A[2, 1] = h * mp * gravity / mc
    A[3, 1] = h * (mc + mp) * gravity / (mc * length)
    B = np.array([0.0, 0.0, h / mc, h / (mc * length)])
    return A, B, h / (mp * length)


def _riccati(A, B):
    identity = np.eye(4)
    P = identity.copy()
    for _ in range(20000):
        K = (B @ P @ A) / (1.0 + B @ P @ B)
        F = A - np.outer(B, K)
        updated = identity + np.outer(K, K) + F.T @ P @ F
        updated = (updated + updated.T) * 0.5
        change = np.max(np.abs(updated - P))
        P = updated
        if change <= 1e-14 * np.max(np.abs(P)):
            K = (B @ P @ A) / (1.0 + B @ P @ B)
            F = A - np.outer(B, K)
            # Positive definiteness verifies that the computed feedback decreases this energy.
            decrease = P - F.T @ P @ F
            np.linalg.cholesky((decrease + decrease.T) * 0.5)
            return P, K, F
    raise ArithmeticError('The discrete Riccati iteration did not converge.')


def _terminal_data(data, A, B):
    P, K, F = _riccati(A, B)
    tip = np.array([1.0, -data['pole_length'], 0.0, 0.0])
    rows = np.vstack((np.eye(4), K, tip))
    limits = np.array([*data['state_bounds'], data['cart_force_limit'], data['wall_half_distance']])
    # On x.T P x <= e, the maximum squared value of row @ x is e * row @ inv(P) @ row.T.
    projections = np.linalg.solve(np.linalg.cholesky(P), rows.T)
    squared_norms = np.sum(projections * projections, axis=0)
    active = squared_norms > 0.0
    safe_energy = float(np.min(limits[active] ** 2 / squared_norms[active])) * (1.0 - 1e-12)
    return P, K, F, tip, limits, safe_energy


def _terminal_error(state, terminal):
    P, K, F, tip, limits, safe_energy = terminal
    step = 0
    while True:
        for j in range(4):
            if not _le(abs(state[j]), limits[j]):
                return f'Terminal feedback violates state bound {j} at continuation step {step}.'
        if not _le(abs(K @ state), limits[4]):
            return f'Terminal feedback exceeds the cart force limit at continuation step {step}.'
        position = tip @ state
        if not _le(abs(position) - limits[5], 0.0):
            wall = 'left' if position < 0 else 'right'
            return f'Terminal feedback penetrates the {wall} wall at continuation step {step}.'
        if state @ P @ state <= safe_energy:
            return None
        state = F @ state
        step += 1


def _read_solution(data, solution):
    T = data['horizon']
    shapes = {'state': (T + 1, 4), 'cart_force': (T,), 'wall_force': (T, 2),
              'penetration_indicator': (T, 2), 'force_indicator': (T, 2)}
    arrays = {}
    errors = []
    for name, shape in shapes.items():
        try:
            raw = np.asarray(solution[name])
            if raw.dtype.kind not in 'biuf':
                raise ValueError
            values = raw.astype(float, copy=False)
            if T == 0 and shape == (0, 2) and values.shape == (0,):
                values = values.reshape(shape)
            if values.shape != shape:
                errors.append(f'{name} must have shape {shape}, received {values.shape}.')
            elif not np.all(np.isfinite(values)):
                errors.append(f'{name} contains a nonfinite value.')
            else:
                arrays[name] = values
        except (KeyError, TypeError, ValueError, IndexError, OverflowError):
            errors.append(f'{name} must be supplied as a real numeric array of shape {shape}.')
    return arrays, errors


def _wall_terms(data, states):
    length = data['pole_length']
    tip = states[..., 0] - length * states[..., 1]
    speed = states[..., 2] - length * states[..., 3]
    delta = np.stack((-tip, tip), axis=-1) - data['wall_half_distance']
    rate = np.stack((-speed, speed), axis=-1)
    return delta, data['wall_stiffness'] * delta + data['wall_damping'] * rate


def _check(data, solution, plant, terminal):
    arrays, errors = _read_solution(data, solution)
    if errors:
        return errors
    states = arrays['state']
    stages = states[:-1]
    cart = arrays['cart_force']
    wall = arrays['wall_force']
    z = arrays['penetration_indicator']
    y = arrays['force_indicator']
    bounds = np.asarray(data['state_bounds'], dtype=float)
    A, B, reaction_gain = plant

    def require(condition, label):
        for index in np.argwhere(~condition):
            coordinates = ', '.join(str(int(i)) for i in index)
            errors.append(f'{label} at [{coordinates}].')

    require(_equal(states[0], np.asarray(data['current_state'])), 'Initial state mismatch')
    require(_le(np.abs(stages), bounds), 'Stage state exceeds its absolute bound')
    require(_le(np.abs(cart), data['cart_force_limit']), 'Cart force exceeds its absolute bound')
    predicted = stages @ A.T + cart[:, None] * B
    predicted[:, 3] += reaction_gain * (wall[:, 1] - wall[:, 0])
    require(_equal(states[1:], predicted), 'Euler successor mismatch for stage and component')

    delta, spring = _wall_terms(data, stages)
    length = data['pole_length']
    distance = data['wall_half_distance']
    reach = bounds[0] + length * bounds[1]
    low_delta, high_delta = -reach - distance, reach - distance
    damping_bound = data['wall_damping'] * (bounds[2] + length * bounds[3])
    low_spring = data['wall_stiffness'] * low_delta - damping_bound
    high_spring = data['wall_stiffness'] * high_delta + damping_bound

    require(_equal(z, 0.0) | _equal(z, 1.0), 'Nonbinary penetration indicator')
    require(_equal(y, 0.0) | _equal(y, 1.0), 'Nonbinary force indicator')
    require(_le(low_delta * (1.0 - z), delta), 'Penetration below its indicator lower bound')
    require(_le(delta, high_delta * z), 'Penetration above its indicator upper bound')
    require(_le(low_spring * (1.0 - y), spring), 'Spring-damper force below its indicator lower bound')
    require(_le(spring, high_spring * y), 'Spring-damper force above its indicator upper bound')
    require(_le(0.0, wall), 'Negative wall reaction')
    require(_le(wall, high_spring * z), 'Wall reaction exceeds its penetration-indicator bound')
    require(_le(wall, high_spring * y), 'Wall reaction exceeds its force-indicator bound')
    require(_le(spring + damping_bound * (z - 1.0), wall), 'Wall reaction below its constitutive lower bound')
    require(_le(wall, spring + low_spring * (y - 1.0)), 'Wall reaction above its constitutive upper bound')
    error = _terminal_error(states[-1], terminal)
    if error is not None:
        errors.append(error)
    return errors


def check_solution(data, solution):
    plant = _plant(data)
    terminal = _terminal_data(data, plant[0], plant[1])
    return _check(data, solution, plant, terminal)


def solution_objective(data, solution):
    A, B, _ = _plant(data)
    P, _, _ = _riccati(A, B)
    states = np.asarray(solution['state'], dtype=float)
    cart = np.asarray(solution['cart_force'], dtype=float)
    return float(np.sum(states[:-1] ** 2) + cart @ cart + states[-1] @ P @ states[-1])


def _rollout(data, plant, rng, command):
    A, B, reaction_gain = plant
    bounds = np.asarray(data['state_bounds'])
    limit = data['cart_force_limit']
    state = np.asarray(data['current_state'], dtype=float)
    result = {'state': [state.tolist()], 'cart_force': [], 'wall_force': [],
              'penetration_indicator': [], 'force_indicator': []}
    for t in range(data['horizon']):
        delta, spring = _wall_terms(data, state)
        z = [int(v > 0) if v != 0 else rng.randrange(2) for v in delta]
        y = [int(v > 0) if v != 0 else rng.randrange(2) for v in spring]
        wall = [float(spring[i]) if z[i] and y[i] else 0.0 for i in range(2)]
        free = A @ state
        free[3] += reaction_gain * (wall[1] - wall[0])
        # The next position and angle are fixed. Each velocity bound gives an interval of cart forces.
        if not np.all(_le(np.abs(free[:2]), bounds[:2])):
            return None
        lower = max(-limit, float(np.max((-bounds[2:] - free[2:]) / B[2:])))
        upper = min(limit, float(np.min((bounds[2:] - free[2:]) / B[2:])))
        if lower > upper + 1e-12:
            return None
        force = float(np.clip(command(t, state), lower, upper))
        state = free + B * force
        result['cart_force'].append(force)
        result['wall_force'].append(wall)
        result['penetration_indicator'].append(z)
        result['force_indicator'].append(y)
        result['state'].append(state.tolist())
    return result


def random_solutions(data, seed, count):
    if count <= 0:
        return []
    rng = random.Random(seed)
    plant = _plant(data)
    terminal = _terminal_data(data, plant[0], plant[1])
    K = terminal[1]
    T = data['horizon']
    limit = data['cart_force_limit']
    initial = np.asarray(data['current_state'])
    if not np.all(_le(np.abs(initial), np.asarray(data['state_bounds']))):
        return []
    tip = terminal[3] @ initial
    speed = initial[2] - data['pole_length'] * initial[3]
    direction = 1.0 if speed >= 0.0 else -1.0
    if abs(speed) > 1e-10:
        travel_steps = (data['wall_half_distance'] - direction * tip) / (abs(speed) * data['sample_time'])
        brake_steps = max(1, min(T, round(1.2 * travel_steps)))
    else:
        brake_steps = max(1, T // 3)

    hint = data.get('feasibility_witness', {})
    try:
        hint_forces = [float(hint[f'u_{t}']) for t in range(T)]
        if not np.all(np.isfinite(hint_forces)):
            hint_forces = None
    except (KeyError, TypeError, ValueError, OverflowError):
        hint_forces = None

    found = []
    seen = set()
    for attempt in range(320 + 32 * count):
        if attempt == 0 and hint_forces is not None:
            def command(t, state):
                return hint_forces[t]
        elif attempt <= 1:
            def command(t, state):
                return -(K @ state)
        elif attempt == 2:
            def command(t, state):
                return -0.9 * direction * limit if t < brake_steps else -(K @ state)
        elif found and rng.random() < 0.8:
            base = rng.choice(found)
            reference = np.asarray(base['state'])
            start = rng.randrange(max(1, T))
            end = rng.randint(start + 1, max(start + 1, T))
            amplitude = limit * 10.0 ** rng.uniform(-5.0, 0.0)
            offsets = [rng.uniform(-amplitude, amplitude) if start <= t < end else 0.0 for t in range(T)]

            def command(t, state):
                return base['cart_force'][t] + offsets[t] - K @ (state - reference[t])
        else:
            switch = rng.randint(0, min(T, max(3, 2 * brake_steps)))
            bias = -direction * limit * rng.uniform(-0.25, 1.0)
            noise = limit * rng.uniform(0.0, 0.45)
            feedback_bias = limit * rng.uniform(-0.65, 0.65)

            def command(t, state):
                if t < switch:
                    return bias + rng.uniform(-noise, noise)
                return -(K @ state) + feedback_bias

        candidate = _rollout(data, plant, rng, command)
        if candidate is None or _check(data, candidate, plant, terminal):
            continue
        key = (tuple(candidate['cart_force']), tuple(map(tuple, candidate['penetration_indicator'])),
               tuple(map(tuple, candidate['force_indicator'])))
        if key not in seen:
            seen.add(key)
            found.append(candidate)
            if len(found) == count or T == 0:
                break
    return found
