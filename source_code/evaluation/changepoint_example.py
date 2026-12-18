"""Calculate the idealised changepoint bound from exact weights. No observations are used."""
import argparse
import csv
import json
from fractions import Fraction
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def geometric_mass(decay, count):
    """Sum decay^j over observed lags j=1,...,count; None is an infinite history."""
    limit = decay / (1 - decay)
    return limit if count is None else limit * (1 - decay**count)


def cutoff_scenario(decay, level, atom, history):
    initial_old = geometric_mass(decay, history)
    limit = geometric_mass(decay, None)
    # For these settings the atom is always above the crossing. The limiting
    # post-change mass crosses the target. These requirements bracket the cutoff.
    if not (initial_old > level * (initial_old + atom) and limit > level * (limit + atom)):
        raise ValueError('The specified profile does not bracket a finite cutoff.')

    def masses(b):
        finite = geometric_mass(decay, None if history is None else history + b)
        return geometric_mass(decay, b), finite

    def old_under_strict_rule(b):
        post, finite = masses(b)
        return post <= level * (atom + finite) < finite

    # The post-change mass share increases strictly: at every step old mass
    # decays, while the finite mass stays fixed or grows and dilutes the atom.
    lo, hi = 0, 1
    while old_under_strict_rule(hi):
        lo, hi = hi, 2 * hi
    while hi - lo > 1:
        mid = (lo + hi) // 2
        if old_under_strict_rule(mid):
            lo = mid
        else:
            hi = mid

    # Independent exact check by shifting each age group one release at a time.
    # The published rule crosses on >=; the manuscript tracker crosses on >.
    old = limit if history is None else Fraction(0)
    if history is not None:
        for _ in range(history):
            old = decay * (old + 1)
    post = Fraction(0)
    shares = {}
    for b in range(hi + 1):
        finite = old + post
        total = atom + finite
        threshold = level * total
        assert (post, finite) == masses(b)
        assert (post <= threshold < finite) == (b <= lo)
        assert (post < threshold <= finite) == (b <= lo)
        if b in (lo, hi):
            shares[b] = post / total
        old *= decay
        post = decay * (post + 1)
    assert shares[lo] < level < shares[hi]
    return {
        'prechange_history': 'unbounded' if history is None else str(history),
        'last_postchange_labels': lo,
        'first_postchange_labels_outside': hi,
        'predictions_including_b_zero': lo + 1,
        'post_mass_share_last_exact': str(shares[lo]),
        'post_mass_share_next_exact': str(shares[hi]),
        'both_quantile_conventions_agree': True,
        'recurrence_agrees_with_closed_form': True,
    }


def build(out):
    config_path = ROOT / 'reference/barber-setting-2.json'
    config = json.loads(config_path.read_text(encoding='utf-8'))
    decay, level, atom = (Fraction(config[name]) for name in ('decay', 'level', 'infinity_weight'))
    if config['newest_observed_lag'] != 1 or not (0 < decay < 1 and 0 < level < 1 and atom > 0):
        raise ValueError('Expected one-based positive lags, geometric decay and a positive test atom.')
    scenarios = [cutoff_scenario(decay, level, atom, history)
                 for history in [*config['prechange_history_lengths'], None]]
    # The requested comparison values are read after the calculation. They never
    # define the search interval, transition or validation residuals.
    with (ROOT / 'reference/barber-expected-cutoffs.csv').open(encoding='utf-8', newline='') as source:
        expected = {r['prechange_history']: int(r['expected_last_postchange_labels'])
                    for r in csv.DictReader(source)}
    assert set(expected) == {r['prechange_history'] for r in scenarios}
    for row in scenarios:
        row['expected_last_postchange_labels'] = expected[row['prechange_history']]
        row['computed_minus_expected'] = row['last_postchange_labels'] - row['expected_last_postchange_labels']
    out.mkdir(parents=True, exist_ok=True)
    with (out / 'barber-changepoints.csv').open('w', encoding='utf-8', newline='') as handle:
        writer = csv.DictWriter(handle, fieldnames=list(scenarios[0]), lineterminator='\n')
        writer.writeheader()
        writer.writerows(scenarios)
    for row in scenarios:
        print(row['prechange_history'], 'last b', row['last_postchange_labels'],
              'expected', row['expected_last_postchange_labels'], 'difference', row['computed_minus_expected'])
    if any(row['computed_minus_expected'] for row in scenarios):
        raise ValueError('See the computed and expected cutoffs in barber-changepoints.csv.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, required=True)
    build(parser.parse_args().out)
