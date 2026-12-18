"""Generate the supplement's comparison, scale and synthetic-test cells."""
import argparse
import csv
from fractions import Fraction
import json
from pathlib import Path
from supplement_provenance import tagged_value

def table(path):
    with path.open(encoding='utf8',newline='') as f:return list(csv.DictReader(f))

def build(results,output):
    output.mkdir(parents=True,exist_ok=True)
    origins = []

    def cell(source, locator, raw, precision=None):
        if precision is None:
            display = format(int(raw), ',')
            calculation = 'integer from the saved record'
        else:
            display = format(Fraction(str(raw)), f'.{precision}f')
            calculation = f'rounded once to {precision} decimal places'
        # A separate range keeps these tags stable when the synthetic tables change.
        return tagged_value(origins, 1001, locator, raw, 'results/'+source, calculation, display)

    scales=table(results/'source-scale-ratios.csv');scale_lines=[]
    for method,label in [('pace','Native, model median'),('pace_median_ew_scale','Smoothed, model median'),('pace_eq2_location_scale','Smoothed, past load')]:
        row=next(r for r in scales if (r['method'],r['split'],r['window'])==(method,'all','all'))
        cells=[label]+[cell('source-scale-ratios.csv', f'scale.{method}.all.all.{key}', row[key], 3)
                       for key in ('q25','median','q75','q95','maximum')]
        scale_lines.append(' & '.join(cells)+r' \\')
    grouped=table(results/'adjacent-width-groups.csv');pair_lines=[]
    for util in ('Germany','Aalborg'):
        for family in ('model median','past load'):
            part=sorted((r for r in grouped if (r['utility'],r['family'])==(util,family)),key=lambda r:int(r['threshold']))
            for i,r in enumerate(part):
                locator = f"adjacent.{util}.{family}.{r['threshold']}"
                source = 'adjacent-width-groups.csv'
                cells=[util if not i and family=='model median' else '', family.capitalize() if not i else '',
                       cell(source, locator+'.threshold', r['threshold'])]
                for pattern in ('lone','adjacent_pair'):
                    keys = [pattern+'_'+suffix for suffix in ('median','q25','q75')]
                    if any(r[key]=='' for key in keys):
                        cells.append('---')
                        continue
                    median, low, high = (cell(source, locator+'.'+key, r[key], 2) for key in keys)
                    cells.append(f'{median} [{low}, {high}]')
                pair_lines.append(' & '.join(cells)+r' \\')
    tests=json.loads((results/'general-weight-tests.json').read_text());assert tests['status']=='pass'
    labels={'separated_sets':'Separated groups under nonincreasing weights','unordered_weight_sets':'Separated groups under other positive age weights','replacement_minima':'Exhaustive minimum replacement counts','intact_and_evicted_blocks':'Intact and partially evicted blocks','sharp_integer_pairs':'Attainment and next-age rejection','real_equality_cases':'Equality, older tails and unequal weights','shift_issues':'Sequential positions under a separated shift','tie_fixtures':'Stable membership under a cross-group tie','positive_mixtures':'Positive aggregation fixtures','nonlinear_counterexamples':'Harmonic-mean counterexample fixtures','exact_box_endpoints':'Exact endpoint checks over all window sizes'}
    assert set(labels)==set(tests['counts'])
    test_lines = [label+' & '+cell('general-weight-tests.json', 'general.counts.'+key,
                                    tests['counts'][key])+r' \\' for key,label in labels.items()]
    levels=json.loads((results/'effective-level-tests.json').read_text())
    assert levels['status']=='pass' and not levels['calibration_on_study_data']
    effective_labels={
        'full_and_renormalized_archived_crossings_agree':'Full and older weighted crossings agreeing',
        'identity_without_complete_separation':'Of these, with an interleaved older score',
        'separated_equality':'Strict weighted crossings at the mass boundary',
        'aci_rank_on_older_scores':'ACI selections from the older sample',
        'aci_level_one_selects_older_maximum':'Of these, with the older maximum at equality',
        'aci_upper_group':'ACI selections from the separated upper group',
        'actual_miss_step_and_table_rank':'Consecutive miss updates and printed ranks',
        'geometric_table_cells':'Geometric entries checked against the archived rule',
    }
    effective_lines = [label+' & '+cell('effective-level-tests.json', 'effective.cases.'+key,
                                         levels['cases'][key])+r' \\' for key,label in effective_labels.items()]
    barber_lines=[]
    for row in table(results/'barber-changepoints.csv'):
        history=row['prechange_history']
        source='barber-changepoints.csv'
        locator='changepoint.'+history+'.'
        hist='Unbounded' if history=='unbounded' else cell(source, locator+'prechange_history', history)
        cells=[hist]
        for key, places in [('last_postchange_labels',None), ('post_mass_share_last_exact',9),
                            ('first_postchange_labels_outside',None), ('post_mass_share_next_exact',9)]:
            cells.append(cell(source, locator+key, row[key], places))
        barber_lines.append(' & '.join(cells)+r' \\')
    with (output/'derived-tables.tex').open('w',encoding='utf8',newline='\n') as f:
        for key,lines in [('ScaleRows',scale_lines),('PairRows',pair_lines),('TestRows',test_lines),('EffectiveRows',effective_lines),('BarberRows',barber_lines)]:
            f.write(r'\newcommand{\s'+key+'}{\n'+'\n'.join(lines)+'}\n')
    return origins
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--results',required=True,type=Path);p.add_argument('--out',required=True,type=Path)
    a=p.parse_args();build(a.results,a.out)
