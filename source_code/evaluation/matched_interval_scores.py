"""Recover publication score summaries by the archived case/customer hierarchy."""
import argparse
import csv
import json
import math
import operator
import re
from io import BytesIO
from pathlib import Path
from _trial_records import selected_math_archive as ZipFile
import numpy as np
import pandas as pd
from study import find_inputs, table, save


def verify_aalborg_decision(meter_results, archive_path, output):
    """Evaluate the published decision on saved endpoints and retain both sets of values."""
    with ZipFile(archive_path) as archive:
        archived = json.loads(archive.read('decision.json'))
        meters = json.loads(archive.read('enrollment.json'))['selected']
    source = (Path(__file__).resolve().parents[1] / 'proof-tests/original/analysis.py').read_text(encoding='utf-8')

    def limit(prefix):
        matches = re.findall(re.escape(prefix) + r'([.\d]+)', source)
        if len(matches) != 1:
            raise ValueError(f'Cannot locate unique decision limit in archived code: {prefix}')
        return float(matches[0])

    aci, pace = 'aci_foundation_ew', 'pace_foundation_ew'
    engines = sorted(archived['coverage_by_engine'])
    cells = meter_results.loc[meter_results.index.get_level_values('method').isin([aci, pace])]
    required = pd.MultiIndex.from_product([meters, engines, [aci, pace]], names=cells.index.names)
    if not cells.index.is_unique or not cells.index.sort_values().equals(required.sort_values()):
        raise ValueError('The saved endpoints do not cover exactly the enrolled meter, model and method combinations.')
    customer = cells.score.groupby(['meter', 'method']).mean().unstack()
    differences = customer[pace] - customer[aci]
    wins = int((differences > 0).sum())
    losses = int((differences < 0).sum())
    n = wins + losses
    probability = min(1., 2 * sum(math.comb(n, k) for k in range(min(wins, losses) + 1)) / 2**n) if n else None
    if probability is None:
        raise ValueError('All customer signs are tied.')
    by_engine = cells.groupby(['method', 'engine']).mean()
    rows = []
    def record(name, engine, symbol, threshold, frozen, observed):
        compares = {'>=': operator.ge, '<=': operator.le, '>': operator.gt}
        if not math.isclose(observed, frozen, rel_tol=1e-14, abs_tol=1e-15):
            raise ValueError(f'{name} ({engine}): archived {frozen}, recomputed {observed}')
        rows.append(dict(criterion=name, engine=engine, comparison=symbol, threshold=threshold,
                         archived=frozen, recomputed=observed, difference=observed-frozen,
                         passed=bool(compares[symbol](observed, threshold))))

    record('non_tied_customers', 'all', '>=', int(limit('non_tied_customers=wins+loss>=')),
           archived['aci_wins'] + archived['pace_wins'], n)
    record('two_sided_sign', 'all', '<=', limit('two_sided_sign=prob is not None and prob<='),
           archived['two_sided_p'], probability)
    if 'majority_favors_aci=wins>loss' not in source or losses != archived['pace_wins']:
        raise ValueError('The customer sign comparison differs from the archived rule or count.')
    record('majority_favors_aci', 'all', '>', losses, archived['aci_wins'], wins)
    record('relative_gain', 'all', '>=', limit('relative_gain=gain is not None and gain>='),
           archived['relative_gain'], float(differences.mean() / customer[pace].mean()))
    for engine in engines:
        direction = float(by_engine.loc[(pace, engine), 'score'] - by_engine.loc[(aci, engine), 'score'])
        record('both_model_directions', engine, '>', limit('both_model_directions=bool((directions>'),
               archived['difference_by_engine'][engine], direction)
        record('both_coverages', engine, '>=', limit('both_coverages=bool((cov>='),
               archived['coverage_by_engine'][engine], float(by_engine.loc[(aci, engine), 'covered']))
    gates = {name: all(r['passed'] for r in rows if r['criterion'] == name)
             for name in {row['criterion'] for row in rows}}
    if gates != archived['gates'] or all(gates.values()) != archived['replicated'] or archived['status'] != 'evaluated':
        raise ValueError('Decision differs from archived gates or replication status.')
    with output.open('w', encoding='utf-8', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)

def score(frame,normalizer):
    lo,hi,y=frame.lower_kw,frame.upper_kw,frame.observed_kw
    assert np.isfinite(frame[[normalizer,'lower_kw','upper_kw','observed_kw']]).all().all()
    assert (hi>=lo).all() and (frame[normalizer]>0).all()
    frame=frame.assign(score=(hi-lo+10*((lo-y).clip(lower=0)+(y-hi).clip(lower=0)))/frame[normalizer],
                       covered=(lo<=y)&(y<=hi))
    return frame

def compute(data,out):
    paths=find_inputs(data)
    german=[];danish=[]
    with ZipFile(paths['german_history']) as wrapper, wrapper.child(wrapper.namelist()[0]) as root:
        for member in root.namelist():
            if not (member.startswith('cases/') and member.endswith('.zip')):continue
            with root.child(member) as case:
                f=table(case,'per_issue.csv.gz')
                if (f.iloc[0]['split'],f.iloc[0]['window'])!=('test','pre_service'):continue
                gm=f[f.method.isin(['aci_foundation_ew_scale','pace_median_ew_scale','raw','frison'])]
                gm=score(gm,'historical_scale_kw')
                german.append(gm.groupby(['station','case_id','engine','lead_min','method'])[['score','covered']].mean())
    with ZipFile(paths['aalborg_endpoints']) as root:
        for member in root.namelist():
            if member.startswith('endpoints/') and member.endswith('.csv.gz'):
                f=table(root,member)
                dm=f[f.method.isin(['aci_foundation_ew','pace_foundation_ew','raw','fixed'])]
                dm=score(dm,'normalizer_kw')
                danish.append(dm.groupby(['meter','engine','method'])[['score','covered']].mean())
    de=pd.concat(german).groupby(['station','engine','lead_min','method']).mean().groupby(['station','method']).mean()
    danish_cells=pd.concat(danish)
    dk=danish_cells.groupby(['meter','method']).mean()
    rows=[]
    for name,frame,a,p in [('Germany',de,'aci_foundation_ew_scale','pace_median_ew_scale'),('Aalborg',dk,'aci_foundation_ew','pace_foundation_ew')]:
        wide=frame.score.unstack()
        for method,vals in frame.groupby('method'):
            rows.append(dict(utility=name,method=method,units=len(wide),mean_score=vals.score.mean(),
                             mean_coverage=vals.covered.mean(),aci_wins=(wide[a]<wide[p]).sum()))
    out.mkdir(parents=True,exist_ok=True)
    save(pd.DataFrame(rows),out,'score-summary.csv')
    engines=danish_cells.groupby(['engine','method'])[['score','covered']].mean().reset_index()
    save(engines,out,'aalborg-by-engine.csv')
    verify_aalborg_decision(danish_cells, paths['aalborg_endpoints'], out/'aalborg-decision-audit.csv')
if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--inputs',required=True,type=Path);p.add_argument('--out',required=True,type=Path)
    args=p.parse_args();compute(args.inputs,args.out)
