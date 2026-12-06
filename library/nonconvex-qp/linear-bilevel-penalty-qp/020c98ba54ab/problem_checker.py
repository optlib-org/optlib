import heapq
import math
import random
import numpy as np


OBJECTIVE_SENSE = 'minimize'
ABS_TOL = 1e-6
REL_TOL = 1e-6


def _matrices(data):
    nx, ny = data['n_x'], data['n_y']
    m1, m2 = data['m_1'], data['m_2']
    a1 = np.zeros((m1, nx), dtype=np.longdouble)
    for i in range(m1):
        for j, coefficient in data['a_1'][i]:
            a1[i, j - 1] = coefficient
    a2 = np.asarray(data['a_2'], dtype=np.longdouble).reshape(m2, nx)
    bmat = np.zeros((m2, ny), dtype=np.longdouble)
    for r in range(m2):
        for k in data['b_2_matrix'][r]:
            bmat[r, k - 1] = 1
    return a1, a2, bmat


def _vector(solution, name, length):
    try:
        values = np.asarray(solution[name])
        if values.shape == (length,) and values.dtype.kind in 'iuf':
            values = values.astype(np.longdouble, copy=False)
            if np.all(np.isfinite(values)):
                return values
    except (KeyError, IndexError, TypeError, ValueError, OverflowError):
        pass
    return None


def _exceeds(left, right):
    tolerance = ABS_TOL + REL_TOL * np.maximum(np.abs(left), np.abs(right))
    return left - right > tolerance


def _follower_values(data, residual_capacity, y, u):
    primal = np.asarray(data['d_2'], dtype=np.longdouble) @ y
    dual = -(u @ residual_capacity)
    return primal, dual


def check_solution(data, solution):
    errors = []
    vectors = {}
    for name, size in [('x', 'n_x'), ('y', 'n_y'), ('u', 'm_2')]:
        length = data[size]
        values = _vector(solution, name, length)
        vectors[name] = values
        if values is None:
            errors.append(f'{name} must be a vector of {length} finite real numbers.')
        else:
            for i in np.flatnonzero(_exceeds(0, values)):
                errors.append(f'{name}[{i + 1}] is negative.')

    x, y, u = vectors['x'], vectors['y'], vectors['u']
    a1, a2, bmat = _matrices(data)
    b2 = np.asarray(data['b_2'], dtype=np.longdouble)
    if x is not None:
        for i in np.flatnonzero(_exceeds(a1 @ x, data['b_1'])):
            errors.append(f'Leader row {i + 1} exceeds its upper bound.')
        leader_use = a2 @ x
        if y is not None:
            for r in np.flatnonzero(_exceeds(leader_use + bmat @ y, b2)):
                errors.append(f'Follower row {r + 1} exceeds its capacity.')
    if u is not None:
        required = -np.asarray(data['d_2'], dtype=np.longdouble)
        for k in np.flatnonzero(_exceeds(required, bmat.T @ u)):
            errors.append(f'Follower variable {k + 1} has negative dual surplus.')
    if x is not None and y is not None and u is not None:
        primal, dual = _follower_values(data, b2 - leader_use, y, u)
        if _exceeds(max(primal, dual), min(primal, dual)):
            errors.append('The follower primal cost and certified dual value differ.')
    return errors


def solution_objective(data, solution):
    x = _vector(solution, 'x', data['n_x'])
    y = _vector(solution, 'y', data['n_y'])
    u = _vector(solution, 'u', data['m_2'])
    if x is None or y is None or u is None:
        raise ValueError('The objective requires finite x, y and u vectors of the declared lengths.')
    a2 = np.asarray(data['a_2'], dtype=np.longdouble).reshape(data['m_2'], data['n_x'])
    capacity = np.asarray(data['b_2'], dtype=np.longdouble) - a2 @ x
    primal, dual = _follower_values(data, capacity, y, u)
    leader_cost = np.asarray(data['c_1'], dtype=np.longdouble) @ x
    leader_cost += np.asarray(data['d_1'], dtype=np.longdouble) @ y
    return float(leader_cost + data['mu'] * (primal - dual))


def _arc(graph, tail, head, capacity, cost):
    forward = [head, len(graph[head]), capacity, cost]
    reverse = [tail, len(graph[tail]), 0.0, -cost]
    graph[tail].append(forward)
    graph[head].append(reverse)
    return reverse


def _interval_response(capacity, columns, costs, rng):
    # Flow crossing resource r represents its used and idle capacity together.
    m = len(capacity)
    source, sink = m + 1, m + 2
    graph = [[] for _ in range(m + 3)]
    groups = {}
    y = [0.0] * len(columns)
    for k, rows in enumerate(columns):
        if not rows:
            if costs[k] < 0:
                return None
            if costs[k] == 0:
                y[k] = rng.random()
        elif rows[-1] - rows[0] + 1 == len(rows):
            groups.setdefault((rows[0], rows[-1] + 1, costs[k]), []).append(k)
        else:
            return None

    arcs = [(r, r + 1, 0, []) for r in range(m)]
    arcs.extend((start, stop, cost, keys) for (start, stop, cost), keys in groups.items())
    rng.shuffle(arcs)
    activities = []
    for start, stop, cost, keys in arcs:
        reverse = _arc(graph, start, stop, math.inf, cost)
        if keys:
            activities.append((keys, reverse))

    heights = [0.0] + capacity + [0.0]
    for node in range(m + 1):
        change = heights[node + 1] - heights[node]
        if change > 0:
            _arc(graph, source, node, change, 0)
        elif change < 0:
            _arc(graph, node, sink, -change, 0)

    # Initial forward arcs follow resource order. Shortest distances from a
    # virtual zero-cost root give nonnegative reduced costs on every arc.
    price = [0.0] * len(graph)
    for node in range(m + 1):
        for head, _, room, cost in graph[node]:
            if room > 0:
                price[head] = min(price[head], price[node] + cost)

    while any(edge[2] > 0 for edge in graph[source]):
        distance = [math.inf] * len(graph)
        parent = [None] * len(graph)
        distance[source] = 0.0
        queue = [(0.0, source)]
        while queue:
            dist, node = heapq.heappop(queue)
            if dist != distance[node]:
                continue
            if node == sink:
                break
            for index, (head, _, room, cost) in enumerate(graph[node]):
                if room <= 0:
                    continue
                reduced = cost + price[node] - price[head]
                trial = dist + max(0.0, reduced)
                if trial < distance[head]:
                    distance[head] = trial
                    parent[head] = (node, index)
                    heapq.heappush(queue, (trial, head))
        if parent[sink] is None:
            break
        for node in range(len(graph)):
            price[node] += min(distance[node], distance[sink])
        path = []
        node = sink
        while node != source:
            tail, index = parent[node]
            path.append(graph[tail][index])
            node = tail
        amount = min(edge[2] for edge in path)
        for edge in path:
            head, reverse, _, _ = edge
            edge[2] -= amount
            graph[head][reverse][2] += amount

    for keys, reverse in activities:
        amount = reverse[2]
        if amount > 0:
            # Equal-cost activities with identical columns can share this flow.
            cuts = sorted(rng.random() for _ in range(len(keys) - 1))
            for k, low, high in zip(keys, [0.0] + cuts, cuts + [1.0]):
                y[k] = amount * (high - low)
    u = [price[r] - price[r + 1] for r in range(m)]
    return y, u


def random_solutions(data, seed, count):
    if count <= 0:
        return []
    rng = random.Random(seed)
    nx, ny = data['n_x'], data['n_y']
    a1, a2, bmat = _matrices(data)
    b2 = np.asarray(data['b_2'], dtype=np.longdouble)
    columns = [np.flatnonzero(bmat[:, k]).tolist() for k in range(ny)]
    # A nonnegative packing response exists at y = 0 whenever A2 x <= b2.
    rows = np.vstack((a1, a2))
    bounds = np.concatenate((data['b_1'], b2))
    results, seen = [], set()
    for attempt in range(8 * count + 12):
        if attempt == 1:
            x = np.full(nx, 0.5)
        elif attempt == 2:
            x = np.zeros(nx)
        else:
            direction = np.array([rng.random() for _ in range(nx)])
            slopes = rows @ direction
            rising, falling = slopes > 0, slopes < 0
            if np.any((slopes == 0) & (bounds < 0)):
                continue
            low = max(0.0, float(np.max(bounds[falling] / slopes[falling], initial=0.0)))
            high = float(np.min(bounds[rising] / slopes[rising], initial=np.inf))
            if low > high:
                continue
            if not math.isfinite(high):
                high = low + 1.0
            x = direction * rng.uniform(low, high)
            # Dyadic samples give exact capacity differences for the integer data.
            grid_point = np.floor(1024 * x) / 1024
            if np.all(rows @ grid_point <= bounds):
                x = grid_point
        capacity = b2 - a2 @ x
        if np.any(_exceeds(a1 @ x, data['b_1'])) or np.any(capacity < 0):
            continue
        response = _interval_response(capacity.astype(float).tolist(), columns, data['d_2'], rng)
        if response is None:
            continue
        y, u = response
        candidate = {'x': x.tolist(), 'y': y, 'u': u}
        key = (tuple(candidate['x']), tuple(y), tuple(u))
        if key not in seen and not check_solution(data, candidate):
            seen.add(key)
            results.append(candidate)
            if len(results) == count:
                break
    return results
