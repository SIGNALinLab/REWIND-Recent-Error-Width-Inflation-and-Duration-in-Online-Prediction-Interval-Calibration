"""Chronological calibration and the single directional replication decision."""
import math
from pathlib import Path
import numpy as np
import pandas as pd
from aalborg_meters import BEGIN,END,DAY,MIN
from aalborg_calibrators import aci,ew_setup,ew_stream,SEEDS
from aalborg_pace import pace_intervals
from result_storage import check_pause,output,dump,load,sha

H=512
LEAD=65*MIN
A='aci_foundation_ew'
P='pace_foundation_ew'
METRICS=['normalized_score','score_kw','coverage','width_kw','over_kw','under_kw','upper_loss_9to1','center_mae_kw','center_normalized_mae']
ENGINES=['chronos2','timesfm3']

def per_issue(t,y,x,q,elapsed,meter,engine):
    assert len(t)>H and np.isfinite(y[:H]).all() and np.all(np.diff(t)>0)
    assert t[H-1]+LEAD<t[H] and t[H]>=BEGIN-DAY
    q=np.asarray(q,dtype=np.float64)
    lo=np.minimum(q[:,0],q[:,2]); hi=np.maximum(q[:,0],q[:,2])
    med=q[:,1];half=(hi-lo)/2
    floor=max(1e-8,.001*np.median(half[:H]))
    ns=np.maximum(half,floor)
    norm=max(1.,float(np.abs(y[:H]).mean()))
    h_native=np.abs(y[:H]-med[:H])/ns[:H]
    expansion=max(0.,np.quantile(np.maximum(lo[:H]-y[:H],y[:H]-hi[:H]),.8))
    last=x[:,-1,0].astype(float)
    offset=np.quantile(y[:H]-last[:H],[.1,.9])
    history={b:ew_setup(t,y,q,LEAD,b) for b in (True,False)}
    out=[]
    for day in range(BEGIN,END,DAY):
        check_pause()
        ix=np.flatnonzero((np.arange(len(t))>=H)&(t>=day-DAY)&(t<day+DAY))
        now=t[ix];targets=y[ix]; choose=(now>=day)&np.isfinite(targets)
        if not choose.any():continue
        def emit(method,seed,bounds,center,scale=None):
            out.append(pd.DataFrame(dict(meter=meter,engine=engine,issue_ns=now[choose],method=method,seed=seed,
                elapsed_min=elapsed[ix][choose],target_ns=now[choose]+np.rint(elapsed[ix][choose]*MIN).astype(np.int64),
                observed_kw=targets[choose],normalizer_kw=norm,native_half_width_kw=half[ix][choose],
                native_floor_kw=floor,adaptive_scale_kw=np.nan if scale is None else scale[choose],
                center_kw=center[choose],lower_kw=bounds[choose,0],upper_kw=bounds[choose,1])))
        emit('raw',0,np.column_stack([lo[ix],hi[ix]]),med[ix])
        emit('fixed',0,np.column_stack([lo[ix]-expansion,hi[ix]+expansion]),med[ix])
        emit('persistence',0,last[ix,None]+offset[None,:],last[ix])
        for family in ('foundation_native','foundation_ew','past_load_ew'):
            if family=='foundation_native':c,s,h=med[ix],ns[ix],h_native
            else:
                b=family=='foundation_ew';h,state=history[b]
                c,s,_=ew_stream(now,LEAD,targets,med[ix],0,state,b)
            emit('aci_'+family,0,aci(now,LEAD,c,s,targets,h),c,s)
            for seed in SEEDS:
                bounds=pace_intervals(now,LEAD,c,s,targets,h,seed)
                emit('pace_'+family,seed,bounds,c,s)
    frame=pd.concat(out,ignore_index=True)
    assert frame.groupby('issue_ns').size().eq(15).all() and not frame.duplicated(['issue_ns','method','seed']).any()
    return frame

def metrics(f):
    f=f.copy();y=f.observed_kw;lo=f.lower_kw;hi=f.upper_kw
    f['invalid']=~(np.isfinite(lo)&np.isfinite(hi)&(hi>=lo))
    f['width_kw']=hi-lo
    f['score_kw']=hi-lo+10*((lo-y).clip(lower=0)+(y-hi).clip(lower=0))
    f['normalized_score']=f.score_kw/f.normalizer_kw
    f['coverage']=((y>=lo)&(y<=hi)).astype(float)
    f['over_kw']=(hi-y).clip(lower=0);f['under_kw']=(y-hi).clip(lower=0)
    f['upper_loss_9to1']=f.over_kw+9*f.under_kw
    f['center_mae_kw']=(f.center_kw-y).abs()
    f['center_normalized_mae']=f.center_mae_kw/f.normalizer_kw
    return f

def meter_summaries(frame):
    f=metrics(frame);slices=[]
    for label,sub in [('all',f),('exact60',f[f.elapsed_min.eq(60)]),
                      ('first14',f[f.issue_ns<BEGIN+14*DAY]),('last14',f[f.issue_ns>=BEGIN+14*DAY])]:
        if sub.empty: continue
        g=sub.groupby(['meter','engine','method'])
        s=g[METRICS].mean()
        s['invalid_rows']=g.invalid.sum()
        s.loc[s.invalid_rows.gt(0),METRICS]=np.nan
        s['issues']=g.issue_ns.nunique();s['seed_rows']=g.size()
        slices.append(s.reset_index().assign(subset=label))
    return pd.concat(slices,ignore_index=True)

def sign_p(wins,losses):
    n=wins+losses
    return min(1.,2*sum(math.comb(n,k) for k in range(min(wins,losses)+1))/2**n) if n else None

def decide(cells,selected):
    allrows=cells[cells.subset.eq('all') & cells.method.isin([A,P])]
    if (len(allrows)!=len(selected)*4 or allrows.invalid_rows.sum()>0 or not np.isfinite(allrows[METRICS]).all().all()):
        return dict(status='primary_invalid_or_incomplete',replicated=False,n=len(selected)),pd.DataFrame()
    by=allrows.pivot(index='meter',columns=['method','engine'],values='normalized_score')
    assert set(by.index)==set(selected)
    a=by[A].mean(axis=1);p=by[P].mean(axis=1);diff=p-a
    wins=int((diff>0).sum());loss=int((diff<0).sum())
    prob=sign_p(wins,loss);reference=p.mean()
    gain=float(diff.mean()/reference) if reference>0 else None
    g=allrows.groupby(['method','engine'])[['normalized_score','coverage']].mean()
    cov=g.loc[A,'coverage'];directions=g.loc[P,'normalized_score']-g.loc[A,'normalized_score']
    gates=dict(non_tied_customers=wins+loss>=8,two_sided_sign=prob is not None and prob<=.05,
        majority_favors_aci=wins>loss,relative_gain=gain is not None and gain>=.05,
        both_model_directions=bool((directions>0).all()),both_coverages=bool((cov>=.78).all()))
    pair=pd.DataFrame({'pace':p,'aci':a,'pace_minus_aci':diff})
    if len(pair)>1: pair['remaining_mean_difference_if_omitted']=(diff.sum()-diff)/(len(diff)-1)
    return dict(status='evaluated',replicated=all(gates.values()),customers=len(selected),aci_wins=wins,pace_wins=loss,
        ties=len(diff)-wins-loss,two_sided_p=prob,pace_mean=float(reference),aci_mean=float(a.mean()),
        mean_difference=float(diff.mean()),relative_gain=gain,coverage_by_engine=cov.to_dict(),
        difference_by_engine=directions.to_dict(),gates=gates),pair.reset_index()

def aggregate(cells,keys):
    group=cells.groupby(keys)
    out=group[METRICS].mean()
    out['customers']=group.meter.nunique();out['invalid_rows']=group.invalid_rows.sum()
    out.loc[out.invalid_rows.gt(0),METRICS]=np.nan
    return out.reset_index()

def evaluate_one(job):
    dest,meter,engine=job
    path=dest/'endpoints'/engine/(meter+'.csv.gz')
    summary=dest/'scoring_cache'/engine/(meter+'.csv')
    receipt=summary.with_suffix('.json')
    if receipt.exists() and summary.is_file() and path.is_file():
        hashes=load(receipt)
        if hashes==[sha(summary),sha(path)]:
            return pd.read_csv(summary,dtype={'meter':str},float_precision='round_trip')
    data=dest/'inputs'/(meter+'.npz')
    with np.load(data,allow_pickle=False) as b:
        t=b['t'];y=b['y'];x=b['x'];dt=b['dt_min']
    pieces=[]
    for i in range(0,len(t),32):
        with np.load(dest/'gpu'/engine/meter/f'{i:06d}.npz',allow_pickle=False) as a:
            np.testing.assert_array_equal(a['t'],t[i:i+32]);pieces.append(a['q'])
    frame=per_issue(t,y,x,np.concatenate(pieces),dt,meter,engine)
    with output(path) as temp:frame.to_csv(temp,index=False,compression='gzip')
    scores=meter_summaries(frame)
    with output(summary) as temp:scores.to_csv(temp,index=False)
    dump(receipt,[sha(summary),sha(path)])
    return scores
