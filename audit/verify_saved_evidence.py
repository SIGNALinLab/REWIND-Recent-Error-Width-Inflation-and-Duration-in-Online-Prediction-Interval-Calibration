"""Recheck the reported results using archived tables and exact finite-window arithmetic."""
import argparse
import csv
import hashlib
import json
import math
import sys
from bisect import bisect_left
from fractions import Fraction
from itertools import accumulate
from pathlib import Path

import numpy as np
import pandas as pd


ROOT = Path(__file__).resolve().parents[1]
FRESH = ROOT.parent / 'out'
RESULTS = FRESH / 'replay/results'
EVIDENCE = FRESH / 'replay/article/evidence'


def table(name):
    return pd.read_csv(RESULTS / name, float_precision='round_trip')


def close(actual, expected):
    np.testing.assert_allclose(actual, expected, rtol=1e-13, atol=1e-14)


def check_fixed_profiles():
    constants = json.loads((RESULTS / 'theory-constants.json').read_text())
    tail = 1 - Fraction(constants['p'])
    units_per_decay = 1 / Fraction(str(constants['step']))
    assert units_per_decay.denominator == 1
    grid = table('weight-duration-grid.csv.gz')
    size = int(constants['pair_k'])
    for decay_milli, block in grid.groupby('decay_milli'):
        maximum = int(block.window.max())
        decay = Fraction(int(decay_milli), int(units_per_decay))
        # One integer weight vector suffices for every prefix of this decay.
        weights = [decay.numerator**age * decay.denominator**(maximum - 1 - age)
                   for age in range(maximum)]
        prefix = list(accumulate(weights, initial=0))
        for row in block.itertuples():
            n = row.window
            threshold = math.ceil(tail * prefix[n])
            count = bisect_left(prefix, threshold, 1, n + 1)
            last_intact = max((j for j in range(n - size + 1)
                               if prefix[j + size] - prefix[j] >= threshold), default=-1)
            assert (count, last_intact) == (row.breakdown, row.last_intact_age), row

    with (RESULTS / 'effective-levels.csv').open(newline='') as stream:
        levels = list(csv.DictReader(stream))
    for row in levels:
        n, m, r = (int(row[c]) for c in ('n', 'm', 'r'))
        rho, p = Fraction(row['decay']), Fraction(row['p'])
        weights = [rho**age for age in range(n)]
        effective = p * sum(weights) / sum(weights[r:])
        assert effective == Fraction(row['pace_effective_exact'])
        assert row['pace_branch'] == ('upper' if effective >= 1 else 'older')
        alpha = Fraction(row['alpha_initial']) - r * Fraction(row['miss_decrement'])
        rank = 1 + math.ceil((m - 1) * (1 - alpha))
        assert alpha == Fraction(row['alpha_after_misses'])
        assert rank == int(row['aci_rank'])
        assert (m - 1) * (1 - alpha) / (m - r - 1) == Fraction(row['aci_effective_exact'])
    return {'figure_1_grid_cells': len(grid), 'table_1b_profile_combinations': len(levels)}


def check_native_and_widths(origins):
    summary = json.loads((RESULTS / 'study-summary.json').read_text())
    slots = table('german-native-selected.csv.gz')
    intervals = table('german-native-intervals.csv.gz')
    threshold = float(origins['vExtremeT'])
    above = slots.z > threshold
    np.testing.assert_array_equal(above, slots.extreme)
    keys = ['split', 'window', 'case_id', 'engine', 'lead_min', 'seed', 'issue_ns']
    counts = slots.assign(large=above).groupby(keys).large.agg(['size', 'sum']).sort_index()
    archived = intervals.set_index(keys).sort_index()
    assert counts.index.equals(archived.index)
    np.testing.assert_array_equal(counts['size'], archived.selected)
    np.testing.assert_array_equal(counts['sum'], archived.extreme_slots)
    assert (len(slots), len(intervals), int(above.sum()), int((counts['sum'] > 0).sum())) == (
        summary['slots'], summary['native'], summary['extreme_slots'], summary['native_with_extreme'])
    ages = slots.loc[above, 'age']
    assert ages.notna().all()
    assert (ages.median(), ages.max(), slots.age.notna().sum()) == (
        summary['age_extreme_eligible_median'], summary['age_extreme_eligible_max'],
        summary['all_age_exact'])

    widths = table('width-reconstructions.csv.gz')
    original = widths.saved_endpoint_width_kw.to_numpy()
    member_sum = widths.recomputed_kw.to_numpy()
    relative = float(origins['vWidthRelTol'])
    absolute = float(origins['vWidthAbsTol'])
    differences = np.abs(original - member_sum)
    assert np.all(differences <= absolute + relative * np.abs(original))
    assert (len(widths), int(np.count_nonzero(original.view('uint64') == member_sum.view('uint64'))),
            differences.max()) == (summary['traced'], summary['width_exact'], summary['width_max_abs'])
    peak = widths.loc[widths.method.eq('pace')].sort_values('saved_endpoint_width_kw').iloc[-1]
    assert peak['split'] == 'test' and peak.window == 'pre_service'
    assert int(peak.issue_ns) == summary['peak_issue_ns']
    assert peak.saved_endpoint_width_kw == float(origins['vPeakWidth'])
    focal = slots[(slots.case_id == peak.case_id) & (slots.engine == peak.engine)
                  & (slots.lead_min == peak.lead_min) & (slots['split'] == peak['split'])
                  & (slots.window == peak.window) & (slots.issue_ns == peak.issue_ns)]
    assert len(focal) == int(origins['vPeakNAll'])
    for part in ('a', 'b'):
        source = summary['peak_source_' + part]
        observed = focal.loc[focal.source_issue_ns == source].groupby('seed').size()
        assert observed.reindex(summary['model_seeds'], fill_value=0).tolist() == summary['peak_' + part + '_by_seed']
    return {'native_intervals': len(intervals), 'native_selected_slots': len(slots),
            'above_threshold_selected_slots': int(above.sum()),
            'reconstructed_widths_within_tolerance': len(widths),
            'bitwise_equal_widths': summary['width_exact'],
            'largest_absolute_difference_kw': float(differences.max())}


def check_matched():
    plan = json.loads((ROOT / 'analysis-plan.json').read_text())['matched_recent']
    history = int(plan['window'])
    source_columns = [f'relative_error_{i}' for i in range(1, history + 1)]
    issues = table('matched-issues.csv.gz')
    good = issues.loc[issues.status.eq('ok')]
    counts = table('matched-width-groups.csv').query("level == 'utility'")
    paired = table('adjacent-width-groups.csv')
    quiet = table('zero-miss-widths.csv')
    assert not good.duplicated(['utility', 'family', 'split', 'window', 'case_id', 'engine',
                                'lead_min', 'issue_ns']).any()
    close(good.filter(regex='^width_ratio_[0-9]+$').mean(axis=1), good.width_ratio)
    for (utility, center), sample in good.groupby(['utility', 'family']):
        def selected_rows(frame):
            return frame[(frame.utility == utility) & (frame.family == center)]
        ratios = sample.width_ratio.to_numpy()
        recent = sample[source_columns].to_numpy()
        assert np.isfinite(recent).all()
        for line in selected_rows(counts).itertuples():
            num = (recent > line.threshold).sum(axis=1)
            mask = num >= 2 if line.band == '2+' else num == int(line.band)
            assert int(mask.sum()) == line.n and len(sample) == line.n_eligible
            close(np.quantile(ratios[mask], [.25, .5, .75]), [line.q25, line.median, line.q75])
        quiet_row, = list(selected_rows(quiet).itertuples())
        zero = ratios[(recent <= plan['primary_threshold']).all(axis=1)]
        assert (len(zero), int((zero < 1).sum()), int((zero == 1).sum()), int((zero > 1).sum())) == (
            quiet_row.n, quiet_row.narrower, quiet_row.ties, quiet_row.wider)
        assert quiet_row.narrower > quiet_row.n / 2
        for line in selected_rows(paired).itertuples():
            oldest, middle, newest = (recent > line.threshold).T
            lone = ratios[~oldest & ~middle & newest]
            pair = ratios[~oldest & middle & newest]
            assert (len(lone), len(pair)) == (line.lone_n, line.adjacent_pair_n)
            close(np.quantile(lone, [.25, .5, .75]), [line.lone_q25, line.lone_median, line.lone_q75])
            close(np.quantile(pair, [.25, .5, .75]),
                  [line.adjacent_pair_q25, line.adjacent_pair_median, line.adjacent_pair_q75])
            delta = np.median(pair) - np.median(lone)
            close(delta, line.pair_minus_lone)
            assert delta > 0
    return {'matched_eligible_forecast_records': len(good), 'figure_3_groups': len(counts),
            'table_2_lone_pair_contrasts': len(paired), 'zero_miss_groups': len(quiet)}


def check_decision():
    saved = table('prespecified-aalborg-crosscheck.csv').set_index('metric')
    n = int(saved.loc['customers', 'saved'] - saved.loc['ties', 'saved'])
    losses = int(min(saved.loc['aci_wins', 'saved'], saved.loc['pace_wins', 'saved']))
    sign_p = min(1., 2 * sum(math.comb(n, k) for k in range(losses + 1)) / 2**n)
    assert sign_p == saved.loc['two_sided_p', 'saved']
    gates = pd.read_csv(EVIDENCE / 'aalborg-decision-audit.csv', float_precision='round_trip')
    comparisons = {'>': np.greater, '>=': np.greater_equal, '<=': np.less_equal}
    for line in gates.itertuples():
        assert comparisons[line.comparison](line.recomputed, line.threshold) and line.passed
    assert gates.criterion.nunique() == 6
    rounding = []
    with (RESULTS / 'prespecified-aalborg-crosscheck.csv').open(newline='') as stream:
        for line in csv.DictReader(stream):
            if float(line['difference']) != 0:
                rounding.append({k: line[k] for k in ('metric', 'saved', 'recomputed', 'difference')})
    return {'prespecified_criteria_passed': int(gates.criterion.nunique()),
            'recomputed_customer_sign_p': sign_p,
            'previously_recorded_nonzero_arithmetic_differences': rounding}


def check_figure_files(output):
    sys.path.insert(0, str(ROOT / 'code'))
    import exhibits
    import weight_theory
    from matplotlib import rc_context

    output.mkdir(exist_ok=False)
    # The release builds these figures in separate processes with independent styles.
    with rc_context():
        weight_theory.figure(table('weight-duration-grid.csv.gz'), output)
    with rc_context():
        exhibits.figures(RESULTS, output)
    result = {}
    for name in ('weight-duration', 'german-source-to-width', 'matched-width-ratios'):
        for extension in ('.pdf', '.svg'):
            filename = name + extension
            previous = hashlib.sha256((FRESH / 'replay/report' / filename).read_bytes()).hexdigest()
            fresh = hashlib.sha256((output / filename).read_bytes()).hexdigest()
            if previous != fresh:
                raise ValueError(f'{filename} differs from the archived vector figure.')
            result[filename] = {'archive_sha256': previous, 'regenerated_sha256': fresh, 'byte_identical': True}
    expected = json.loads((ROOT / 'audit/figure_verification.json').read_text())
    if result != expected:
        raise ValueError('Vector digests differ from the reviewed release.')
    (output / 'figure_verification.json').write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--figures', type=Path, help='Regenerate all three figures in a new directory')
    args = parser.parse_args()
    with (FRESH / 'article/value-origins.csv').open(newline='') as stream:
        origins = {line['identifier']: line['raw'] for line in csv.DictReader(stream)}
    result = {'fixed_profiles': check_fixed_profiles(),
              'widths_and_sources': check_native_and_widths(origins),
              'matched_summaries': check_matched(), 'aalborg_decision': check_decision(),
              'inputs': 'Bundled result tables and the previously archived decision checks.',
              'study_data_calibrator_replays': 0, 'model_inference_runs': 0}
    if args.figures:
        check_figure_files(args.figures)
    args.output.write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    main()
