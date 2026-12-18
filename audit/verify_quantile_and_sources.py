"""Independent checks of the cited quantile law and the supplement's saved-table sources."""
import argparse
import csv
import json
import sys
from fractions import Fraction
from itertools import combinations, product
from math import prod
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'code'))
from qa.check_irregular_clock import check as check_irregular_clock
from weight_theory import archived_select


def quantile_cases():
    checked = tied = equal_mass = probabilities = 0
    for n in range(1, 6):
        profiles = {(1,) * n, tuple(range(1, n + 1)), tuple(range(n, 0, -1)),
                    tuple((3, 1, 2)[j % 3] for j in range(n))}
        for weights, p in product(sorted(profiles), (Fraction(1, 2), Fraction(3, 4))):
            threshold = (1 - p) * sum(weights)
            subsets = [a for k in range(1, n + 1) for a in combinations(range(n), k)
                       if sum(weights[j] for j in a) >= threshold]
            for scores in product(range(3), repeat=n):
                by_lattice = max(min(scores[j] for j in a) for a in subsets)
                selected = archived_select(scores, weights, p)[1]
                if selected != by_lattice:
                    raise ValueError((weights, p, scores, selected, by_lattice))
                checked += 1
                tied += len(set(scores)) < n
                equal_mass += sum(w for w, z in zip(weights, scores) if z > 0) == threshold
            for chances in [(Fraction(1, 4),) * n, (Fraction(1, 2),) * n,
                            tuple(Fraction(1 + (j % 3), 4) for j in range(n))]:
                polynomial = sum(prod(u if j in subset else 1 - u for j, u in enumerate(chances))
                                 for subset in subsets)
                code_probability = sum(prod(u if z else 1 - u for z, u in zip(scores, chances))
                                       for scores in product((0, 1), repeat=n)
                                       if archived_select(scores, weights, p)[1] == 1)
                if polynomial != code_probability:
                    raise ValueError((weights, p, chances, polynomial, code_probability))
                probabilities += 1
    assert tied and equal_mass
    return dict(quantile_vectors=checked, vectors_with_ties=tied,
                vectors_with_exact_mass_at_zero=equal_mass, probability_identities=probabilities)


def csv_rows(path):
    with path.open(encoding='utf8', newline='') as f:
        return list(csv.DictReader(f))


def unique(rows, **keys):
    hit, = [row for row in rows if all(row[k] == v for k,v in keys.items())]
    return hit


def saved_tables(root, origins_path):
    tables = root/'results'
    scales = csv_rows(tables/'source-scale-ratios.csv')
    pairs = csv_rows(tables/'adjacent-width-groups.csv')
    cutoffs = csv_rows(tables/'barber-changepoints.csv')
    weight_tests = json.loads((tables/'general-weight-tests.json').read_text())['counts']
    level_tests = json.loads((tables/'effective-level-tests.json').read_text())['cases']
    expected = {}
    def add(key, source, raw, decimals):
        if key in expected:
            raise ValueError(f'Duplicate key {key}')
        expected[key] = ('results/' + source, str(raw), decimals)
    for method in ('pace', 'pace_median_ew_scale', 'pace_eq2_location_scale'):
        row = unique(scales, method=method, split='all', window='all')
        for field in ('q25', 'median', 'q75', 'q95', 'maximum'):
            add(f'scale.{method}.all.all.{field}', 'source-scale-ratios.csv', row[field], 3)
    for row in pairs:
        prefix = '.'.join(['adjacent', row['utility'], row['family'], row['threshold']])
        add(prefix+'.threshold', 'adjacent-width-groups.csv', row['threshold'], None)
        for pattern, field in product(('lone', 'adjacent_pair'), ('q25','median','q75')):
            field = pattern + '_' + field
            if row[field] != '':
                add(prefix+'.'+field, 'adjacent-width-groups.csv', row[field], 2)
    effective_table_fields = ('full_and_renormalized_archived_crossings_agree',
                              'identity_without_complete_separation', 'separated_equality',
                              'aci_rank_on_older_scores', 'aci_level_one_selects_older_maximum',
                              'aci_upper_group', 'actual_miss_step_and_table_rank', 'geometric_table_cells')
    level_tests = {key:level_tests[key] for key in effective_table_fields}
    for group, counters, file in [('general.counts',weight_tests,'general-weight-tests.json'),
                                  ('effective.cases',level_tests,'effective-level-tests.json')]:
        for label, value in counters.items():
            add(group+'.'+label, file, value, None)
    for row in cutoffs:
        prefix = 'changepoint.' + row['prechange_history'] + '.'
        if row['prechange_history'].isdigit():
            add(prefix+'prechange_history', 'barber-changepoints.csv', row['prechange_history'], None)
        for field in ('last_postchange_labels','first_postchange_labels_outside',
                      'post_mass_share_last_exact','post_mass_share_next_exact'):
            add(prefix+field, 'barber-changepoints.csv', row[field], 9 if field.endswith('_exact') else None)
    seen = set()
    for row in csv_rows(origins_path):
        if int(row['id']) < 1001:
            continue
        key = row['identifier']
        source, raw, places = expected[key]
        # Round the rational to an integer at the printed decimal place, independently of the TeX generator.
        value = Fraction(raw)
        if places is None:
            assert value.denominator == 1
            display = format(value.numerator, ',')
        else:
            scaled = round(value * (10 ** places))
            whole, fraction = divmod(abs(scaled), 10 ** places)
            display = ('-' if scaled < 0 else '') + f'{whole}.{fraction:0{places}d}'
        if key in seen or (row['raw'],row['source'],row['typeset']) != (raw,source,display):
            raise ValueError(f'Inconsistent unrounded source, display or file for {key}')
        seen.add(key)
    if seen != set(expected):
        raise ValueError(f'Missing supplementary source cells: {set(expected) - seen}')
    return dict(cells=len(seen), saved_files=len({file for file, _, _ in expected.values()}))


def run(root=ROOT):
    return {'archived_strict_quantile':quantile_cases(), 'irregular_clock':check_irregular_clock(),
            'supplemental_table_origins':saved_tables(root, root/'supplement/value-origins.csv')}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path)
    args = parser.parse_args()
    data = json.dumps(run(), indent=2) + '\n'
    if args.output:
        args.output.write_text(data, encoding='utf-8')
    print(data, end='')
