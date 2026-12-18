"""Independent checks of the stated assumptions, changepoint boundaries, and saved endpoint classifications."""
import argparse
import csv
import gzip
import json
from collections import defaultdict
from fractions import Fraction
from io import BytesIO
from itertools import combinations
from pathlib import Path
from _trial_records import selected_math_archive as ZipFile

import numpy as np
from study import FAMILIES, find_inputs, table
from clocks import stamp
from weight_theory import archived_select

ROOT = Path(__file__).resolve().parents[1]


def check_shift_assumption():
    """Use the actual strict crossing on synthetic score vectors only."""
    outcomes = {}
    for name, weights in [('nonincreasing', (8, 1, 1)), ('older_weight_larger', (1, 1, 8))]:
        n = len(weights)
        level = Fraction(3, 4)

        def selected(changed):
            values = [10 if j in changed else 0 for j in range(n)]
            index, _ = archived_select(values, weights, level)
            return index in changed

        count = next(k for k in range(1, n + 1)
                     if any(selected(subset) for subset in combinations(range(n), k)))
        delay = next(k for k in range(1, n + 1) if selected(range(k)))
        outcomes[name] = {'replacement_count': count, 'admissions_until_first_selection': delay}
    assert outcomes['nonincreasing'] == {'replacement_count': 1, 'admissions_until_first_selection': 1}
    assert outcomes['older_weight_larger'] == {'replacement_count': 1, 'admissions_until_first_selection': 3}
    for level in (Fraction(1, 4), Fraction(1, 2), Fraction(3, 4), Fraction(7, 8)):
        # The last position represents the test atom; only its rank matters.
        finite, _ = archived_select([3, 1, 7, 9], [2, 1, 1, 1], level)
        extended, _ = archived_select([3, 1, 7, np.inf], [2, 1, 1, 1], level)
        assert finite == extended
    return outcomes


def check_changepoints(results):
    """Solve the inequality directly in rho**b; check both endpoints with exact rational powers."""
    settings = json.loads((ROOT / 'reference/barber-setting-2.json').read_text(encoding='utf-8'))
    rho, p, atom = (Fraction(settings[key]) for key in ('decay', 'level', 'infinity_weight'))
    assert settings['newest_observed_lag'] == 1
    limit_mass = rho / (1 - rho)
    cutoffs = []
    with (results / 'barber-changepoints.csv').open(encoding='utf-8', newline='') as handle:
        saved = list(csv.DictReader(handle))
    history_lengths = [*settings['prechange_history_lengths'], None]
    for length, row in zip(history_lengths, saved, strict=True):
        tail = rho**length if length is not None else 0
        # Post mass <= p * total is equivalent to rho**b >= this boundary.
        boundary = (1 - p - p * atom / limit_mass) / (1 - p * tail)
        assert 0 < boundary < 1
        s, b = Fraction(1), 0
        while s * rho >= boundary:
            s *= rho
            b += 1
        assert s > boundary > s * rho  # no tie for either quantile convention
        assert int(row['last_postchange_labels']) == b
        assert int(row['predictions_including_b_zero']) == b + 1
        assert int(row['first_postchange_labels_outside']) == b + 1
        assert row['prechange_history'] == ('unbounded' if length is None else str(length))
        for count, expected in [(b, True), (b+1, False)]:
            post = limit_mass * (1-rho**count)
            finite = limit_mass * (1-tail*rho**count)
            threshold = p * (atom + finite)
            assert (post <= threshold < finite) == expected
            assert (post < threshold <= finite) == expected
        cutoffs.append({'prechange_history': row['prechange_history'], 'last_observed_labels': b,
                        'forecast_issues_starting_at_zero': b+1})
    return cutoffs


def check_endpoints(archives):
    """Compare the existing primary threshold definition with direct endpoint membership."""
    counts = {name: {'finite_positive_width_rows': 0, 'disagreements': 0}
              for name in ('Germany', 'Aalborg')}

    def add(frame, utility):
        method_index = 1 if utility == 'Germany' else 3
        methods = [names[method_index] for names in FAMILIES.values()]
        subset = frame[frame.method.isin(methods)]
        assert not subset.empty
        lower, upper, target = (subset[key].to_numpy() for key in ('lower_kw', 'upper_kw', 'observed_kw'))
        center = subset.center_kw.to_numpy() if utility == 'Aalborg' else lower / 2 + upper / 2
        width = upper - lower
        eligible = np.isfinite(target) & np.isfinite(center) & np.isfinite(width) & (width > 0)
        lo, hi, y = lower[eligible], upper[eligible], target[eligible]
        relative_error = np.abs(y - center[eligible]) / (width[eligible] / 2)
        counts[utility]['disagreements'] += int(np.count_nonzero((relative_error > 1) != ((y < lo) | (y > hi))))
        counts[utility]['finite_positive_width_rows'] += int(eligible.sum())

    with ZipFile(archives['german_history']) as wrapper:
        with wrapper.child(wrapper.namelist()[0]) as outer:
            for member in outer.namelist():
                if member.startswith('cases/') and member.endswith('.zip'):
                    with outer.child(member) as case:
                        add(table(case, 'per_issue.csv.gz'), 'Germany')
    with ZipFile(archives['aalborg_endpoints']) as archive:
        for member in archive.namelist():
            if member.startswith('endpoints/') and member.endswith('.csv.gz'):
                add(table(archive, member), 'Aalborg')
    assert all(record['finite_positive_width_rows'] > 0 and record['disagreements'] == 0
               for record in counts.values())
    return counts


def check_focal_issue(results):
    """Locate the maximum from all saved native widths in the specified held-out windows."""
    event = json.loads((ROOT / 'reference/focal-event.json').read_text(encoding='utf-8'))
    expected = (event['case'], event['engine'], int(event['lead_min']), stamp(event['peak_issue_utc']))
    checked = 0
    largest = -np.inf
    issues = set()
    with gzip.open(results / 'width-reconstructions.csv.gz', 'rt', encoding='utf-8', newline='') as stream:
        for row in csv.DictReader(stream):
            if (row['method'], row['split'], row['window']) != ('pace', 'test', 'pre_service'):
                continue
            width = float(row['saved_endpoint_width_kw'])
            if not np.isfinite(width) or width < 0:
                raise ValueError('The native held-out width is negative or nonfinite.')
            checked += 1
            if width >= largest:
                key = (row['case_id'], row['engine'], int(row['lead_min']), int(row['issue_ns']))
                if width > largest:
                    largest, issues = width, set()
                issues.add(key)
    if issues != {expected}:
        raise ValueError(f'Widest held-out native interval: archived issue {expected}, recovered issues {sorted(issues)}.')
    return {'held_out_native_widths_checked': checked, 'maximum_saved_width_kw': largest,
            'case': expected[0], 'engine': expected[1], 'lead_min': expected[2],
            'issue_utc': event['peak_issue_utc']}


def check_matched_record_units(results):
    """Check that each eligible forecast contributes exactly one ratio per center."""
    fields = {
        'Germany': ('split', 'window', 'case_id', 'engine', 'lead_min', 'issue_ns'),
        'Aalborg': ('case_id', 'engine', 'issue_ns'),
    }
    records, timestamps = defaultdict(set), defaultdict(set)
    with gzip.open(results / 'matched-issues.csv.gz', 'rt', encoding='utf-8', newline='') as stream:
        for row in csv.DictReader(stream):
            if row['status'] != 'ok':
                continue
            group = row['utility'], row['family']
            identity = tuple(row[name] for name in fields[row['utility']])
            if not all(identity) or identity in records[group]:
                raise ValueError(f'Incomplete or duplicate eligible forecast: {group}, {identity}')
            records[group].add(identity)
            timestamps[group].add(row['issue_ns'])
    if set(records) != {(utility, family) for utility in fields for family in FAMILIES}:
        raise ValueError('Missing utility or center in matched forecasts.')
    audit = {}
    for (utility, family), identifiers in sorted(records.items()):
        if len(timestamps[utility, family]) >= len(identifiers):
            raise ValueError(f'No shared timestamps in {utility}, {family}.')
        audit.setdefault(utility, {})[family] = {'unique_eligible_records': len(identifiers),
                                                 'shared_issue_timestamps': True}
    return audit


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for label in ('inputs', 'results', 'out'):
        parser.add_argument('--'+label, required=True, type=Path)
    args = parser.parse_args()
    audit = {'status': 'pass', 'shift_assumption_synthetic': check_shift_assumption(),
             'changepoint_boundaries_exact': check_changepoints(args.results),
             'widest_held_out_native_german_interval': check_focal_issue(args.results),
             'matched_forecast_record_units': check_matched_record_units(args.results),
             'primary_miss_check_from_saved_endpoints': check_endpoints(find_inputs(args.inputs))}
    args.out.write_text(json.dumps(audit, indent=2)+'\n', encoding='utf-8')
    print('Verified the shift assumption, changepoint boundaries, focal issue, matched forecast units and primary endpoint classifications.')
