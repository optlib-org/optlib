import math
import random

import numpy as np


OBJECTIVE_SENSE = 'minimize'
ABS_TOL = 1e-6
REL_TOL = 1e-6
EPSILON = 1.0


def _tolerance(left, right):
    return ABS_TOL + REL_TOL * max(abs(left), abs(right))


def _close(left, right):
    return abs(left - right) <= _tolerance(left, right)


def _number(value):
    if not isinstance(value, (int, float, np.integer, np.floating, np.bool_)):
        return None
    try:
        value = float(value)
    except (ValueError, OverflowError):
        return None
    return value if math.isfinite(value) else None


def _sequence(value):
    return isinstance(value, (list, tuple)) or (isinstance(value, np.ndarray) and value.ndim > 0)


def _conflicts(data):
    arrivals = data['arrival_times']
    departures = data['departure_times']
    buffer_time = data['buffer_time']
    n = len(data['flights'])
    for i in range(n):
        end = departures[i] + buffer_time
        for j in range(n):
            if arrivals[i] < arrivals[j] < end:
                yield i, j


def check_objects(data):
    flights = data.get('flights')
    if not _sequence(flights):
        return ['The flight list is missing or malformed.']
    issues = []
    for i, flight in enumerate(flights):
        times = []
        missing = []
        for field, label in (('arrival_times', 'arrival'), ('departure_times', 'departure')):
            values = data.get(field)
            time = _number(values[i]) if _sequence(values) and i < len(values) else None
            times.append(time)
            if time is None:
                missing.append(label)
        if missing:
            issues.append(f'Flight {flight!r} at index {i} lacks a finite ' + ' and '.join(missing) + ' time for its visit.')
        elif times[1] < times[0]:
            issues.append(f'Flight {flight!r} at index {i} departs before it arrives.')
    return issues


def check_solution(data, solution):
    flights = data['flights']
    gates = data['gates']
    matrix = solution.get('flight_gate_assignment') if isinstance(solution, dict) else None
    if not _sequence(matrix):
        return ['flight_gate_assignment must be a matrix with one row per flight.']
    issues = []
    if len(matrix) != len(flights):
        issues.append(f'Expected {len(flights)} flight rows, received {len(matrix)}.')
    rows = {}
    for i, flight in enumerate(flights):
        if i >= len(matrix):
            break
        row = matrix[i]
        if not _sequence(row) or len(row) != len(gates):
            issues.append(f'Flight {flight!r} requires one entry for each of its {len(gates)} gate choices.')
            continue
        values = [_number(value) for value in row]
        rows[i] = values
        for a, value in enumerate(values):
            if value is None or not (_close(value, 0.0) or _close(value, 1.0)):
                issues.append(f'Flight {flight!r}, gate {gates[a]!r} requires a finite binary entry.')
        if None not in values and not _close(sum(values), 1.0):
            issues.append(f'Flight {flight!r} must use exactly one gate.')
    for i, j in _conflicts(data):
        if i not in rows or j not in rows:
            continue
        for a, (left, right) in enumerate(zip(rows[i], rows[j])):
            if left is None or right is None:
                continue
            total = left + right
            if total > 1.0 + _tolerance(total, 1.0):
                issues.append(f'Conflicting flights {flights[i]!r} and {flights[j]!r} exceed the one-flight limit at gate {gates[a]!r}.')
    return issues


def solution_objective(data, solution):
    n = len(data['flights'])
    m = len(data['gates'])
    x = np.asarray(solution['flight_gate_assignment'], dtype=float).reshape(n, m)
    if n == 0 or m == 0:
        return float(n * EPSILON)
    arriving = np.asarray(data['arriving_passengers'], dtype=float)
    departing = np.asarray(data['departing_passengers'], dtype=float)
    baggage = np.asarray(data['gate_to_baggage_times'], dtype=float)
    check_in = np.asarray(data['check_in_to_gate_times'], dtype=float)
    walks = np.asarray(data['gate_to_gate_times'], dtype=float)
    transfers = np.asarray(data['transfer_passengers'], dtype=float)
    linear = np.outer(arriving, baggage) + np.outer(departing, check_in)
    outgoing = transfers.sum(axis=1)
    upper = linear + np.outer(outgoing, walks.max(axis=1))
    lower = linear + np.outer(outgoing, walks.min(axis=1))
    lambda_one = float(upper.max()) + EPSILON
    lambda_not = float((upper.max(axis=1) - lower.min(axis=1)).max()) + EPSILON
    passenger_time = np.sum(linear * x) + np.sum(transfers * (x @ walks @ x.T))
    assignment_penalty = np.sum((x.sum(axis=1) - 1.0) ** 2)
    conflict_penalty = sum(np.dot(x[i], x[j]) for i, j in _conflicts(data))
    return float(passenger_time + lambda_one * assignment_penalty + lambda_not * conflict_penalty)


def random_solutions(data, seed, count):
    if count <= 0:
        return []
    rng = random.Random(seed)
    n = len(data['flights'])
    m = len(data['gates'])
    arrivals = data['arrival_times']
    departures = data['departure_times']
    buffer_time = data['buffer_time']
    groups = {}
    for i in sorted(range(n), key=lambda i: arrivals[i]):
        groups.setdefault(arrivals[i], []).append(i)
    results = []
    seen = set()

    def record(assignment):
        key = tuple(assignment)
        if key not in seen:
            seen.add(key)
            matrix = [[int(a == gate) for a in range(m)] for gate in key]
            results.append({'flight_gate_assignment': matrix})

    def construct(share_ties):
        free_at = [-math.inf] * m
        assignment = [-1] * n
        for start, group in groups.items():
            available = [a for a in range(m) if free_at[a] <= start]
            if not available:
                return None
            common = rng.choice(available)
            for i in group:
                gate = common if share_ties else rng.choice(available)
                assignment[i] = gate
                free_at[gate] = max(free_at[gate], departures[i] + buffer_time)
        return assignment

    # Equal-start flights may share a gate. Grouping them reduces feasibility
    # to coloring intervals ending at the latest buffered departure per group.
    first = construct(True)
    if first is None:
        return []
    record(first)
    misses = 0
    while len(results) < count and misses < 16:
        candidate = construct(False)
        before = len(results)
        if candidate is not None:
            record(candidate)
        misses = misses + 1 if len(results) == before else 0
    if len(results) == count:
        return results

    # Enumerate remaining choices when repeated draws yield duplicates.
    order = [i for group in groups.values() for i in group]
    earlier = [[] for _ in range(n)]
    for i, j in _conflicts(data):
        earlier[j].append(i)
    assignment = [-1] * n

    def enumerate_choices(depth):
        if depth == n:
            record(assignment)
            return
        i = order[depth]
        occupied = {assignment[j] for j in earlier[i]}
        available = [a for a in range(m) if a not in occupied]
        rng.shuffle(available)
        for gate in available:
            assignment[i] = gate
            enumerate_choices(depth + 1)
            if len(results) == count:
                return
        assignment[i] = -1

    enumerate_choices(0)
    return results
