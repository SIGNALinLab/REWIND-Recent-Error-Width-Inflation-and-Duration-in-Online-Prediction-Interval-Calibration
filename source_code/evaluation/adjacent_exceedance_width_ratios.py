"""Apply the frozen pattern definitions to archived, eligible issue records."""
import argparse
import csv
import gzip
import hashlib
import json
import statistics
from pathlib import Path
import numpy as np
import pandas as pd
from study import save

ROOT = Path(__file__).resolve().parents[1]
PLAN = ROOT / 'adjacency-plan.json'
PIN = '900559b84ed6bf5feb77582e21f2f14d10ce20d45749fc995d0af124b2a1a7b2'

def analyze(folder):
    assert hashlib.sha256(PLAN.read_bytes()).hexdigest() == PIN
    plan = json.loads(PLAN.read_text())
    src = folder / 'matched-issues.csv.gz'
    df = pd.read_csv(src, float_precision='round_trip', dtype={f'source_{j}_ns':'Int64' for j in (1,2,3)})
    good = df.loc[df.status.eq('ok')].copy()
    keys = ['utility','family','split','window','case_id','engine','lead_min','issue_ns']
    assert not good.duplicated(keys).any()
    times = good[[f'source_{j}_ns' for j in (1,2,3)]].to_numpy(dtype=np.int64)
    errors = good[[f'relative_error_{j}' for j in (1,2,3)]].to_numpy()
    assert np.isfinite(errors).all() and np.isfinite(good.width_ratio).all() and (errors>=0).all()
    assert np.all(np.diff(times,axis=1)>0) and (times[:,-1] < good.issue_ns).all()
    count_col = next('large_count_'+str(i+1) for i,x in enumerate(json.loads((ROOT/'analysis-plan.json').read_text())['matched_recent']['thresholds']) if x==1)
    assert ((errors>1).sum(axis=1)==good[count_col]).all()
    seeds = [c for c in good if c.startswith('width_ratio_')]
    np.testing.assert_allclose(good[seeds].mean(axis=1),good.width_ratio,rtol=1e-14,atol=0)
    patterns = good[keys+['width_ratio']].copy()
    for theta in plan['thresholds']:
        bits = (errors>theta).astype(int)
        patterns[f'pattern_{theta}'] = [''.join(map(str,row)) for row in bits]
    groups = []; zero = []
    for (utility,family), part in patterns.groupby(['utility','family'],sort=True):
        recent = good.loc[part.index]
        quiet = recent[recent[count_col].eq(0)].width_ratio
        zero.append(dict(utility=utility,family=family,n=len(quiet),narrower=int((quiet<1).sum()),ties=int((quiet==1).sum()),wider=int((quiet>1).sum()),fraction_narrower=(quiet<1).mean(),median=quiet.median()))
        for theta in plan['thresholds']:
            out = dict(utility=utility,family=family,threshold=theta,n_eligible=len(part))
            bands = {}
            for label, mask in plan['comparison'].items():
                code = ''.join(map(str,mask))
                v = part.loc[part[f'pattern_{theta}'].eq(code),'width_ratio']
                bands[label] = v
                out[label+'_n'] = len(v)
                for k,x in [('q25',.25),('median',.5),('q75',.75)]:
                    out[label+'_'+k] = v.quantile(x) if len(v) else np.nan
            out['other_n'] = len(part)-sum(map(len,bands.values()))
            out['pair_minus_lone'] = out['adjacent_pair_median']-out['lone_median']
            groups.append(out)
    # Independent implementation reads the serialized rows using the standard library.
    buckets = {}; quiet_checks = {}
    with gzip.open(src,'rt',encoding='utf8',newline='') as handle:
        for row in csv.DictReader(handle):
            if row['status']!='ok':continue
            key=(row['utility'],row['family'])
            x,y,z=(float(row[f'relative_error_{j}']) for j in (1,2,3))
            ratio=float(row['width_ratio'])
            if max(x,y,z)<=1:quiet_checks.setdefault(key,[]).append(ratio)
            for t in plan['thresholds']:
                if x<=t and z>t:
                    label='adjacent_pair' if y>t else 'lone'
                    buckets.setdefault((*key,t,label),[]).append(ratio)
    for row in groups:
        for label in plan['comparison']:
            values=buckets.get((row['utility'],row['family'],row['threshold'],label),[])
            assert len(values)==row[label+'_n']
            if values:
                assert statistics.median(values)==row[label+'_median']
                for prob,name in [(.25,'q25'),(.75,'q75')]:
                    sv=sorted(values); rank=(len(sv)-1)*prob; lo=int(rank)
                    val=sv[lo]+(rank-lo)*(sv[min(lo+1,len(sv)-1)]-sv[lo])
                    assert abs(val-row[label+'_'+name])<=1e-12*max(1,abs(val))
    for row in zero:
        v=quiet_checks[row['utility'],row['family']]
        assert (len(v),sum(x<1 for x in v),sum(x==1 for x in v))==(row['n'],row['narrower'],row['ties'])
    save(pd.DataFrame(groups),folder,'adjacent-width-groups.csv')
    save(pd.DataFrame(zero),folder,'zero-miss-widths.csv')
    save(patterns,folder,'adjacent-issue-patterns.csv.gz')
    print(pd.DataFrame(groups)[['utility','family','threshold','lone_n','adjacent_pair_n','lone_median','adjacent_pair_median','pair_minus_lone']].to_string(index=False))
    print(pd.DataFrame(zero).to_string(index=False))
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--results',required=True,type=Path)
    analyze(p.parse_args().results)
