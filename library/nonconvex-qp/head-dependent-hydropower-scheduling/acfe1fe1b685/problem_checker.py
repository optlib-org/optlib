import math
import random


OBJECTIVE_SENSE = 'maximize'
_FIELDS = ('water_release', 'hydraulic_head', 'reservoir_storage')


def _close(a, b):
    if not math.isfinite(a) or not math.isfinite(b):
        return False
    return abs(a - b) <= 1e-6 + 1e-6 * max(abs(a), abs(b))


def _outside(value, lower, upper):
    return ((value < lower and not _close(value, lower)) or
            (value > upper and not _close(value, upper)))


def _read_series(solution, field, periods, errors):
    values = [None] * periods
    raw = solution.get(field)
    if not isinstance(raw, (list, tuple)):
        errors.append(f'{field} must be a sequence with {periods} entries.')
        return values
    if len(raw) != periods:
        errors.append(f'{field} has {len(raw)} entries. Expected {periods}.')
    for t in range(min(periods, len(raw))):
        value = raw[t]
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            try:
                number = float(value)
            except OverflowError:
                number = math.inf
            if math.isfinite(number):
                values[t] = number
                continue
        errors.append(f'{field} in period {t + 1} must be a finite real number.')
    return values


def check_solution(data, solution):
    if not isinstance(solution, dict):
        return ['The solution must be a mapping containing the three schedule fields.']
    periods = data['num_periods']
    errors = []
    releases, heads, storages = [_read_series(solution, field, periods, errors) for field in _FIELDS]
    opening = data['initial_storage']
    for t in range(periods):
        release, head, storage = releases[t], heads[t], storages[t]
        if opening is not None and release is not None and storage is not None:
            expected_storage = opening + (data['inflows'][t] - release)
            if not _close(storage, expected_storage):
                errors.append(f'Period {t + 1} violates the water balance. Expected end storage {expected_storage}, received {storage}.')
        if storage is not None and head is not None:
            expected_head = data['head_intercept'] + data['head_slope'] * storage
            if not _close(head, expected_head):
                errors.append(f'Period {t + 1} violates the head-storage relation. Expected head {expected_head}, received {head}.')
        if release is not None and _outside(release, data['min_releases'][t], data['max_releases'][t]):
            errors.append(f'Period {t + 1} violates the release bounds.')
        if head is not None and _outside(head, data['min_heads'][t], data['max_heads'][t]):
            errors.append(f'Period {t + 1} violates the hydraulic head bounds.')
        opening = storage
    return errors


def solution_objective(data, solution):
    return math.fsum(data['market_values'][t] * solution['water_release'][t] * solution['hydraulic_head'][t]
                     for t in range(data['num_periods']))


def _viable_storage(data):
    periods = data['num_periods']
    intercept, slope = data['head_intercept'], data['head_slope']
    intervals = [None] * periods
    lower, upper = -math.inf, math.inf
    for t in range(periods - 1, -1, -1):
        head_min, head_max = data['min_heads'][t], data['max_heads'][t]
        if slope == 0:
            if _outside(intercept, head_min, head_max):
                return None
        else:
            a, b = (head_min - intercept) / slope, (head_max - intercept) / slope
            lower = max(lower, min(a, b))
            upper = min(upper, max(a, b))
        if lower > upper:
            if not _close(lower, upper):
                return None
            lower = upper = 0.5 * lower + 0.5 * upper
        intervals[t] = (lower, upper)
        # Opening storage must allow at least one release into this interval.
        lower += data['min_releases'][t] - data['inflows'][t]
        upper += data['max_releases'][t] - data['inflows'][t]
    if _outside(data['initial_storage'], lower, upper):
        return None
    return intervals


def random_solutions(data, seed, count):
    if count <= 0:
        return []
    intervals = _viable_storage(data)
    if intervals is None:
        return []
    rng = random.Random(seed)
    results = []
    seen = set()
    for _ in range(count):
        opening = data['initial_storage']
        releases, heads, storages = [], [], []
        for t, (storage_min, storage_max) in enumerate(intervals):
            inflow = data['inflows'][t]
            release_min, release_max = data['min_releases'][t], data['max_releases'][t]
            lower = max(release_min, (opening - storage_max) + inflow)
            upper = min(release_max, (opening - storage_min) + inflow)
            # At a shared endpoint, floating-point inversion can reverse the limits slightly.
            release = rng.uniform(lower, upper) if lower < upper else lower
            release = min(release_max, max(release_min, release))
            storage = opening + (inflow - release)
            releases.append(release)
            storages.append(storage)
            heads.append(data['head_intercept'] + data['head_slope'] * storage)
            opening = storage
        candidate = {'water_release': releases, 'hydraulic_head': heads, 'reservoir_storage': storages}
        key = tuple(releases)
        if key not in seen and not check_solution(data, candidate):
            seen.add(key)
            results.append(candidate)
    return results
