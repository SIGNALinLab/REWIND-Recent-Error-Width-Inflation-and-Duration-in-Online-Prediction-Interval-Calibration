"""Check the irregular-clock bound on exhaustive finite binary paths and unequal time gaps."""
from bisect import bisect_left
from itertools import accumulate, product

import numpy as np


def check():
    n = 7
    patterns = {}
    for gaps, delay in product(product((1, 2, 4), repeat=n-1), (0, 2, 5)):
        times = (0, *accumulate(gaps))
        # An observation at exactly the release threshold is still pending.
        released = tuple(bisect_left(times, t-delay, 0, i) for i,t in enumerate(times))
        patterns[released] = patterns.get(released, 0) + 1
    misses = np.asarray(list(product((0, 1), repeat=n)), dtype=np.int64)
    cumulative = np.column_stack([np.zeros(len(misses), dtype=np.int64), np.cumsum(misses, axis=1)])
    prefixes = np.arange(1, n+1)
    passed = forced_full = forced_empty = 0
    for released in patterns:
        matured = np.array(released)
        pending = np.maximum.accumulate(prefixes-1-matured)
        for target, gain, start in product(((1, 5), (1, 2)), ((1, 200), (1, 2), (2, 1)), ('zero','target','one')):
            a, b = target
            g, h = gain
            unit = b*h
            initial = {'zero':0, 'target':a*h, 'one':unit}[start]
            state = initial + g*(a*matured - b*cumulative[:, matured])
            full, empty = state <= 0, state >= unit
            admissible = np.logical_and(~(full & (misses == 1)), ~(empty & (misses == 0)))
            valid = np.logical_and.accumulate(admissible, axis=1)
            delta = g*(b*cumulative[:,1:] - a*prefixes)
            lower = -(unit-initial) - g*a*(pending+1)
            upper = initial + g*(b-a)*(pending+1)
            if np.any(valid & ((delta < lower) | (delta > upper))):
                raise ValueError((released, target, gain, start))
            passed += int(np.count_nonzero(valid[:,-1]))
            forced_full += int(np.count_nonzero(full & valid))
            forced_empty += int(np.count_nonzero(empty & valid))
    assert passed and forced_full and forced_empty and len(patterns) > 1
    return dict(synthetic_clock_and_delay_combinations=sum(patterns.values()),
                distinct_release_schedules=len(patterns), admissible_full_paths_checked=passed,
                prefix_checks='all admissible prefixes, including exact clock equality',
                boundary_cases='both full and empty intervals reached')
