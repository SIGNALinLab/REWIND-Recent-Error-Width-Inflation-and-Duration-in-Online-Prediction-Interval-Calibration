"""Independent checks of saved German ages, the focal trace and complete-case grouping."""
import argparse,io,json,math
from pathlib import Path
from _trial_records import selected_math_archive as ZipFile
from fractions import Fraction
import numpy as np
import pandas as pd
from study import ROOT,REF,find_inputs,table,save,TH,R,MIN,G,DAY,stamp

def audit(inputs,out):
    paths=find_inputs(inputs);ev=json.loads((REF/'focal-event.json').read_text())
    sel=pd.read_csv(out/'german-native-selected.csv.gz',float_precision='round_trip')
    width=pd.read_csv(out/'width-reconstructions.csv.gz',float_precision='round_trip')
    q=sel[(sel.case_id==ev['case'])&(sel.engine==ev['engine'])&(sel.lead_min==ev['lead_min'])&(sel['split']=='test')]
    peak=stamp(ev['peak_issue_utc']);peakq=q[q.issue_ns==peak]
    vals=[]
    for sample in ev['results']:
        seed=sample['seed']
        w=width[(width['split']=='test')&(width.case_id==ev['case'])&(width.engine==ev['engine'])&(width.lead_min==ev['lead_min'])&
                (width.issue_ns==peak)&(width.seed==seed)&(width.method=='pace')].iloc[0]
        vals.append(dict(seed=seed,tracker='',quantity='width_kw',saved=sample['reproduced_width_kw'],recomputed=w.recomputed_kw))
        for member in sample['member_sources']:
            a=peakq[(peakq.seed==seed)&(peakq.tracker==member['tracker'])].iloc[0]
            assert a.source_issue_ns==stamp(member['source_issue_utc'])
            vals.append(dict(seed=seed,tracker=member['tracker'],quantity='source_score',saved=member['standardized_error'],recomputed=a.z))
    z=pd.DataFrame(vals);z['difference']=z.recomputed-z.saved
    z['passed']=np.isclose(z.recomputed,z.saved,rtol=2e-12,atol=1e-8)
    save(z,out,'focal-independent-crosscheck.csv');assert z.passed.all()
    with ZipFile(paths['german_history']) as outer,outer.child(outer.namelist()[0]) as inner:
        with inner.child('cases/test_'+ev['case']+'.zip') as case:
            raw=table(case,'focal_surrounding_source.csv')
    t=pd.to_datetime(raw.utc,utc=True).astype('int64').to_numpy()
    full=raw[['p_net_meter_heat_power','p_net_meter_flow','p_net_supply_temperature','p_net_return_temperature']].notna().all(axis=1).to_numpy()
    power=raw.p_net_meter_heat_power.notna().to_numpy();loc={int(k):i for i,k in enumerate(t)}
    known=[]
    d=ev['lead_min']*MIN
    for i in range(11,len(t)):
        if all(np.diff(t[i-11:i+1])==G) and full[i-11:i+1].all() and t[i]+d in loc and power[loc[t[i]+d]]:
            known.append(int(t[i]))
    known=np.array(known,dtype=np.int64)
    whole=q[(q.source_segment=='online')&(q.source_issue_ns>=t[0]+11*G)&(q.issue_ns<=t[-1])]
    expected=np.searchsorted(known,whole.issue_ns-d,side='left')-np.searchsorted(known,whole.source_issue_ns,side='right')
    assert whole.age.notna().all() and np.array_equal(whole.age.to_numpy(),expected)
    rows=pd.read_csv(out/'matched-issues.csv.gz',float_precision='round_trip',dtype={f'source_{j}_ns':'Int64' for j in range(1,R+1)})
    both=rows.query("status=='ok'").copy()
    assert not both.duplicated(['utility','family','case_id','engine','lead_min','issue_ns']).any()
    stats=[]
    for (u,f),g in both.groupby(['utility','family']):
        sources=g[[f'source_{j}_ns' for j in range(1,R+1)]].to_numpy(dtype=np.int64)
        assert np.all(np.diff(sources,axis=1)>0) and np.all(sources//DAY==g.issue_ns.to_numpy()[:,None]//DAY)
        assert np.all(sources+g.lead_min.to_numpy()[:,None]*MIN<g.issue_ns.to_numpy()[:,None])
        scores=g[[f'relative_error_{j}' for j in range(1,R+1)]].to_numpy()
        rr=g.filter(regex='^width_ratio_[0-9]+$').mean(axis=1)
        np.testing.assert_allclose(rr,g.width_ratio,rtol=1e-14,atol=0)
        for j,th in enumerate(TH,1):
            counts=(scores>th).sum(axis=1)
            assert np.array_equal(counts,g[f'large_count_{j}'])
            stats.append(dict(utility=u,family=f,threshold=th,min_distance_from_threshold=float(np.abs(scores-th).min())))
    save(pd.DataFrame(stats),out,'threshold-separation.csv')
    # Every Danish finite issue of the scoring day is written by the source routine.
    # Check every included recent-source ID against an independent search of the endpoint rows.
    for (fam,meter,eng),g in rows[rows.utility=='Aalborg'].groupby(['family','case_id','engine']):
        for day,s in g.groupby(g.issue_ns//DAY):
            ts=s.issue_ns.to_numpy()
            for row in s[s.status=='ok'].itertuples():
                recent=ts[ts+65*MIN<row.issue_ns][-R:]
                assert np.array_equal(recent,[getattr(row,f'source_{j}_ns') for j in range(1,R+1)])
    out.joinpath('independent-audit.json').write_text(json.dumps(dict(focal_comparisons=len(z),raw_verified_focal_slot_ages=len(whole),
           included_width_ratio_issues=len(both),status='PASS'),indent=2)+'\n',encoding='utf8',newline='\n')
if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('--inputs',required=True,type=Path);ap.add_argument('--results',required=True,type=Path)
    a=ap.parse_args();audit(a.inputs,a.results)
