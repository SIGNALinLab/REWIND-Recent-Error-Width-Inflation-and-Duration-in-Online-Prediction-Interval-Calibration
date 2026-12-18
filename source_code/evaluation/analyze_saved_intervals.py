"""Post hoc arithmetic and release-order certificates on saved tables; no calibration code is imported."""
import argparse, csv, gzip, hashlib, io, json, math, re
from pathlib import Path
from _trial_records import selected_math_archive as ZipFile
from functools import lru_cache
from bisect import bisect_left
import numpy as np
import pandas as pd
from clocks import DAY,G,MIN,stamp,Evidence

ROOT=Path(__file__).resolve().parents[1]
REF=ROOT/'reference'
readjson=lambda path:json.loads(path.read_text(encoding='utf-8'))
PLAN=readjson(ROOT/'analysis-plan.json')
SEEDS=tuple(sorted(int(x) for x in pd.read_csv(REF/'fixed-seed-initialization.csv').seed.unique()))
PPLAN=PLAN['matched_recent'];R=PPLAN['window'];TH=PPLAN['thresholds']
EXT=PLAN['native_extreme']['strict_threshold']
TOP=int(re.search(r'top = np.argsort[^\n]*\[:(\d+)\]',(REF/'pace.py').read_text()).group(1))
FAMILIES={'model median':('pace_median_ew_scale','aci_foundation_ew_scale','pace_foundation_ew','aci_foundation_ew'),
          'past load':('pace_eq2_location_scale','aci_eq2_location_scale','pace_past_load_ew','aci_past_load_ew')}
DIMS=['split','window','case_id','engine','lead_min']
KEY=['method','seed','issue_ns']
def table(z,n):
    return pd.read_csv(io.BytesIO(z.read(n)),compression='gzip' if n.endswith('.gz') else None,float_precision='round_trip')
def save(df,out,name):
    dest=out/name
    if name.endswith('.gz'):
        with dest.open('wb') as f,gzip.GzipFile(filename="",fileobj=f,mode='wb',mtime=0,compresslevel=5) as gz:
            with io.TextIOWrapper(gz,encoding='utf-8',newline='') as txt:df.to_csv(txt,index=False,lineterminator='\n')
    else:df.to_csv(dest,index=False,lineterminator='\n')
def decoration(df,dims):
    for k,v in dims.items():df[k]=v
    return df
from _trial_records import checked_math_inputs as find_inputs

def recent_dk(t,issue,day0):
    stop=bisect_left(t,issue-65*MIN);s=t[max(0,stop-R):stop]
    if len(s)<R or s[0]<day0:return None,'three_same_run_labels_unavailable'
    return s,'ok'

def matched(frame,utility,dim,session=None):
    out=[]
    for family,(dp,da,kp,ka) in FAMILIES.items():
        pm,am=(dp,da) if utility=='Germany' else (kp,ka)
        a=frame.loc[frame.method==am].set_index('issue_ns').sort_index()
        p=frame.loc[frame.method==pm].copy()
        p['pw']=p.upper_kw-p.lower_kw
        widths=p.pivot(index='issue_ns',columns='seed',values='pw').loc[:,list(SEEDS)]
        assert widths.index.equals(a.index) and not a.index.has_duplicates
        av=(a.upper_kw-a.lower_kw).to_numpy()
        wt=widths.to_numpy();value=a.observed_kw.to_numpy()
        with np.errstate(invalid='ignore'):
            middle=(a.lower_kw.to_numpy()*.5+a.upper_kw.to_numpy()*.5)
            center=a.center_kw.to_numpy() if utility=='Aalborg' else middle
            if utility=='Aalborg':
                pc=p.pivot(index='issue_ns',columns='seed',values='center_kw').to_numpy()
                ps=p.pivot(index='issue_ns',columns='seed',values='adaptive_scale_kw').to_numpy()
                np.testing.assert_array_equal(pc,np.repeat(center[:,None],len(SEEDS),axis=1))
                np.testing.assert_array_equal(ps,np.repeat(a.adaptive_scale_kw.to_numpy()[:,None],len(SEEDS),axis=1))
            else:
                p['mid']=(p.lower_kw*.5+p.upper_kw*.5)
                other=p.pivot(index='issue_ns',columns='seed',values='mid').to_numpy()
                ok=np.isfinite(center)&np.isfinite(other).all(axis=1)
                np.testing.assert_allclose(other[ok],np.repeat(center[ok,None],len(SEEDS),axis=1),rtol=2e-12,atol=2e-8)
        good=np.isfinite(av)&(av>0)&np.isfinite(center)&np.isfinite(value)
        relerr=np.full(len(a),np.nan);relerr[good]=np.abs(value[good]-center[good])/(av[good]/2)
        times=list(map(int,a.index));pos={t:i for i,t in enumerate(times)}
        for i,t in enumerate(times):
            day=t//DAY;src,status=recent_dk(times,t,day*DAY) if session is None else session[day].recent(t,day*DAY,R)
            if status=='ok' and any(x not in pos for x in src):status='recent_label_without_saved_same_run_ACI'
            if status=='ok' and not all(good[pos[x]] for x in src):status='recent_ACI_half_width_unusable'
            if not np.isfinite(av[i]) or av[i]<=0:status='current_ACI_width_unusable'
            elif not(np.isfinite(wt[i]).all() and min(wt[i])>=0):status='current_PACE_width_unusable'
            row=dict(utility=utility,family=family,issue_ns=t,status=status,**dim)
            if status=='ok':
                vals=[relerr[pos[x]] for x in src]
                for j,v in enumerate(vals):
                    row[f'source_{j+1}_ns']=src[j];row[f'relative_error_{j+1}']=v
                for j,theta in enumerate(TH):row[f'large_count_{j+1}']=sum(x>theta for x in vals)
                for seed,v in zip(SEEDS,wt[i]):row[f'width_ratio_{seed}']=v/av[i]
                row['width_ratio']=np.mean(wt[i])/av[i]
            out.append(row)
    return out

def groupsummary(df,cols,value):
    g=df.groupby(cols,sort=True,observed=True)[value]
    return g.agg(n='count',minimum='min',q25=lambda x:x.quantile(.25),median='median',q75=lambda x:x.quantile(.75),
                 q95=lambda x:x.quantile(.95),maximum='max').reset_index()

def work(base,out):
    out.mkdir(exist_ok=True,parents=True);paths=find_inputs(base)
    event=readjson(REF/'focal-event.json')
    focal_t=stamp(event['peak_issue_utc'])
    focal_source=stamp(max((s for row in event['results'] for s in row['member_sources']),key=lambda s:s['standardized_error'])['source_issue_utc'])
    schedules=readjson(REF/'schedules.json')
    census={(r['split'],r['case']):r for r in readjson(REF/'evaluation-census.json')}
    clocks=[];widths=[];scalerows=[];slots=[];ratios=[];offsets=[];focal=[];methodcounts=[]
    with ZipFile(paths['comparator_flags']) as z:flags=table(z,'scored_floor_and_context_flags.csv.gz')
    with ZipFile(paths['german_history']) as external,external.child(external.namelist()[0]) as cases:
        for name in (x for x in cases.namelist() if x.startswith('cases/') and x.endswith('.zip')):
            with cases.child(name) as case:
                f=table(case,'per_issue.csv.gz')
                split,station,cid,window=f.iloc[0][['split','station','case_id','window']]
                fl=flags[(flags['split']==split)&(flags.case_id==cid)]
                core=dict(split=split,window=window,case_id=cid,station=station)
                traces={};hist={}
                for engine in sorted(f.engine.unique()):
                    for lead in sorted(f.lead_min.unique()):
                        traces[engine,lead]=table(case,f'{engine}_{lead}_trace.csv.gz')
                        hist[engine,lead]=table(case,f'{engine}_{lead}_history.csv').set_index('day')
                raw=table(case,'focal_surrounding_source.csv') if 'focal_surrounding_source.csv' in case.namelist() else None
                ev=Evidence(schedules[split][cid],f.issue_ns.unique(),[(int(k[1]),d) for k,d in traces.items()],census[split,cid],raw)
                methodcounts.append(f.groupby('method').size().rename('n').reset_index().assign(utility='Germany'))
                for (engine,lead),tr in traces.items():
                    lead=int(lead);dims={**core,'engine':engine,'lead_min':lead}
                    ff=f[(f.engine==engine)&(f.lead_min==lead)].copy()
                    ff['w']=ff.upper_kw-ff.lower_kw
                    assert (tr.source_release_ns==tr.source_issue_ns+lead*MIN).all() and (tr.source_release_ns<tr.issue_ns).all()
                    assert tr.groupby(KEY).size().eq(TOP).all() and not tr.duplicated(KEY+['tracker']).any()
                    h=hist[engine,lead];ses={int(d):ev.active(int(d),lead,h.loc[d,'online_n']) for d in h.index}
                    for d,ss in ses.items():clocks.append(dict(**dims,day=d,possible_additional_issue_times=ss.extra))
                    tr['scale_ratio']=tr.issue_scale_kw/tr.source_scale_kw
                    tr['z']=tr.source_error_kw/tr.source_scale_kw
                    tr['reconstructed']=2*tr.correction*tr.member_weight*tr.member_factor*tr.source_error_kw*tr.scale_ratio
                    g=tr.groupby(KEY,sort=True)
                    z=g.agg(recomputed_kw=('reconstructed','sum'),saved_terms_kw=('width_contribution_kw','sum'),
                            total_weight=('member_weight','sum')).reset_index()
                    ee=ff[ff.method.isin(tr.method.unique())][KEY+['w']]
                    z=z.merge(ee,on=KEY,how='outer',validate='one_to_one',indicator=True)
                    assert z._merge.eq('both').all()
                    z=z.drop(columns='_merge').rename(columns={'w':'saved_endpoint_width_kw'})
                    z['difference_kw']=z.recomputed_kw-z.saved_endpoint_width_kw
                    z['passes']=np.isclose(z.recomputed_kw,z.saved_endpoint_width_kw,rtol=2e-12,atol=1e-8)
                    np.testing.assert_allclose(z.total_weight,1,atol=1e-13)
                    np.testing.assert_allclose(z.saved_terms_kw,z.recomputed_kw,rtol=2e-12,atol=1e-8)
                    widths.append(decoration(z,dims))
                    scalerows.append(decoration(tr[['method','scale_ratio','source_segment']].copy(),dims))
                    tt=tr[tr.method=='pace'].copy()
                    ages={}
                    for x in tt[['source_issue_ns','issue_ns','source_segment']].drop_duplicates().itertuples(index=False):
                        ages[x]=ses[x.issue_ns//DAY].age(x.source_issue_ns,x.issue_ns,x.source_segment=='historical')
                    ix=[ages[x] for x in tt[['source_issue_ns','issue_ns','source_segment']].itertuples(index=False)]
                    tt['age']=pd.array([v[0] for v in ix],dtype='Int64')
                    tt['age_low']=[v[1] for v in ix];tt['age_high']=[v[2] for v in ix]
                    tt['extreme']=tt.z>EXT
                    slots.append(decoration(tt[['seed','issue_ns','tracker','source_issue_ns','source_segment','z','extreme','age','age_low','age_high','scale_ratio']].copy(),dims))
                    ratios.extend(matched(ff,'Germany',dims,ses))
                    oo=ff[ff.method.isin(['pace','pace_add_nominal','pace_add_10pct'])].pivot(index=['issue_ns','seed'],columns='method',values='w').reset_index()
                    of=fl[(fl.engine==engine)&(fl.lead_min==lead)][['issue_ns','halfwidth_kw','floor_kw']]
                    oo=oo.merge(of,on='issue_ns',how='left',validate='many_to_one');assert oo.floor_kw.notna().all()
                    rawh=oo.halfwidth_kw;floor=oo.floor_kw
                    oo['native_cap']=np.maximum(rawh,floor)/floor
                    oo['small_offset_cap']=1+rawh/floor
                    oo['large_offset_cap']=np.where(floor>1e-8,1+rawh/(100*floor),np.nan)
                    no=tt[['issue_ns','seed','scale_ratio']].groupby(['issue_ns','seed']).max().reset_index()
                    oo=oo.merge(no,on=['issue_ns','seed'],validate='one_to_one')
                    assert (oo.scale_ratio<=oo.native_cap+1e-10*np.maximum(1,oo.native_cap)).all()
                    offsets.append(decoration(oo,dims))
                    if cid==event['case'] and engine==event['engine'] and lead==event['lead_min'] and split=='test':
                        for seed,g0 in tt.groupby('seed'):
                            for t,g1 in g0.groupby('issue_ns'):
                                newest=focal_source+G
                                if not focal_source+lead*MIN<=t<=focal_t+2*60*MIN:continue
                                ss=ses[t//DAY];row=dict(issue_ns=t,seed=seed,source_a_ns=focal_source,source_b_ns=newest)
                                for tag,u in [('a',focal_source),('b',newest)]:
                                    v=tt[tt.source_issue_ns==u]
                                    assert v.z.nunique()==1
                                    row['z_'+tag]=v.z.iloc[0];row['slots_'+tag]=int((g1.source_issue_ns==u).sum())
                                    if u+lead*MIN<t:row['age_'+tag]=ss.age(u,t,False)[0]
                                row['extreme_slots']=int(g1.extreme.sum());focal.append(row)
    dk_cells=[]
    with ZipFile(paths['aalborg_endpoints']) as z:
        decision=json.loads(z.read('decision.json'))
        names=sorted(n for n in z.namelist() if n.startswith('endpoints/') and n.endswith('.csv.gz'))
        ids={k:i+1 for i,k in enumerate(sorted(set(Path(x).stem.split('.')[0] for x in names)))}
        for n in names:
            f=table(z,n);idn=ids[Path(n).stem.split('.')[0]]
            dims=dict(split='external',window='external',case_id=f'meter_{idn:02}',station=f'meter_{idn:02}',engine=f.engine.iloc[0],lead_min=65)
            ratios.extend(matched(f,'Aalborg',dims))
            for method in (FAMILIES['model median'][2],FAMILIES['model median'][3]):
                sub=f[f.method==method]
                w=sub.upper_kw-sub.lower_kw
                assert np.isfinite(w).all() and w.ge(0).all()
                loss=(w+10*((sub.lower_kw-sub.observed_kw).clip(lower=0)+(sub.observed_kw-sub.upper_kw).clip(lower=0)))/sub.normalizer_kw
                dk_cells.append(dict(meter=idn,engine=dims['engine'],method=method,score=loss.mean()))

            methodcounts.append(f.groupby('method').size().rename('n').reset_index().assign(utility='Aalborg'))
    pair=pd.DataFrame(dk_cells).groupby(['meter','method']).score.mean().unstack()
    pace,aci=FAMILIES['model median'][2:]
    diff=pair[pace]-pair[aci];wins=int((diff>0).sum());loss=int((diff<0).sum());nn=wins+loss
    computed=dict(customers=len(diff),aci_wins=wins,pace_wins=loss,ties=len(diff)-nn,
                  two_sided_p=min(1,2*sum(math.comb(nn,j) for j in range(min(wins,loss)+1))/2**nn),
                  pace_mean=pair[pace].mean(),aci_mean=pair[aci].mean(),mean_difference=diff.mean(),relative_gain=diff.mean()/pair[pace].mean())
    dp=pd.DataFrame([dict(metric=k,saved=decision[k],recomputed=v,difference=v-decision[k],
                          passed=bool(np.isclose(v,decision[k],rtol=1e-14,atol=1e-15))) for k,v in computed.items()])
    save(dp,out,'prespecified-aalborg-crosscheck.csv');assert dp.passed.all()
    results(out,slots,ratios,widths,scalerows,offsets,focal,clocks,methodcounts,event)

def results(out,slots,ratios,widths,scalerows,offsets,focal,clocks,methodcounts,event):
    sl=pd.concat(slots,ignore_index=True);rr=pd.DataFrame(ratios)
    ww=pd.concat(widths,ignore_index=True);sr=pd.concat(scalerows,ignore_index=True)
    of=pd.concat(offsets,ignore_index=True);fc=pd.DataFrame(focal)
    for n in [f'source_{i}_ns' for i in range(1,R+1)]:
        # Columns with missing rows may pass through float64 in DataFrame construction.
        # Use the original Python integers so non-grid Danish timestamps remain exact.
        rr[n]=pd.array([row.get(n) for row in ratios],dtype='Int64')
    for j in range(1,len(TH)+1):rr[f'large_count_{j}']=rr[f'large_count_{j}'].astype('Int64')
    fc[['age_a','age_b']]=fc[['age_a','age_b']].astype('Int64')
    k=DIMS+['seed','issue_ns']
    sl['extreme_known_age']=sl.extreme&sl.age.notna()
    iv=sl.groupby(k,as_index=False).agg(selected=('tracker','size'),extreme_slots=('extreme','sum'),
          extreme_slots_with_age=('extreme_known_age','sum'),slots_with_age=('age','count'))
    es=sl[sl.extreme].sort_values(k+['tracker']).copy()
    es['age_item']=es.tracker.astype(str)+'@'+es.age.astype('string').fillna('?')
    encoded=es.groupby(k).age_item.agg('|'.join).rename('extreme_tracker_at_age').reset_index()
    iv=iv.merge(encoded,on=k,how='left',validate='one_to_one')
    assert iv.selected.eq(TOP).all() and not ww.duplicated(k+['method']).any()
    for df,name in ((sl,'german-native-selected.csv.gz'),(iv,'german-native-intervals.csv.gz'),
                    (ww,'width-reconstructions.csv.gz'),(rr,'matched-issues.csv.gz'),
                    (of,'paired-offsets.csv.gz'),(fc,'focal-duration.csv'),(pd.DataFrame(clocks),'release-order-coverage.csv')):
        save(df,out,name)
    save(ww[~ww.passes],out,'width-failures.csv')
    mcounts=pd.concat(methodcounts).groupby(['utility','method'],as_index=False).n.sum()
    save(mcounts,out,'endpoint-inventory.csv')
    sd=groupsummary(sr,['method','split','window'],'scale_ratio')
    so=groupsummary(sr,['method'],'scale_ratio').assign(split='all',window='all')
    save(pd.concat([sd,so],ignore_index=True),out,'source-scale-ratios.csv')
    save(iv.groupby(['split','window','extreme_slots']).size().rename('intervals').reset_index(),out,'extreme-counts-by-cohort.csv')
    az=sl[sl.extreme].groupby(['source_segment','age_low','age_high'],dropna=False).size().rename('slots').reset_index()
    save(az,out,'extreme-age-certificates.csv')
    bands=[];good=rr[rr.status=='ok'].copy()
    for i,q in enumerate(TH,1):
        good['band']=good[f'large_count_{i}'].clip(upper=2).map({0:'0',1:'1',2:'2+'})
        for keys in (['utility','family'],['utility','family','split','window','engine','lead_min']):
            for idx,part in good.groupby(keys):
                group=dict(zip(keys,idx));total=len(part)
                for b in ('0','1','2+'):
                    v=part[part.band==b].width_ratio
                    bands.append({**group,'level':'utility' if len(keys)==2 else 'stratum','threshold':q,'band':b,'n':len(v),
                         'n_eligible':total,'q25':v.quantile(.25),'median':v.median(),'q75':v.quantile(.75)})
    save(pd.DataFrame(bands),out,'matched-width-groups.csv')
    save(rr.groupby(['utility','family','status']).size().rename('issues').reset_index(),out,'matched-exclusions.csv')
    variants=[]
    for name,cap in [('pace','native_cap'),('pace_add_nominal','small_offset_cap'),('pace_add_10pct','large_offset_cap')]:
        for key,g in [('all',of),*list(of.groupby(['split','window']))]:
            valid=np.isfinite(g[name])&np.isfinite(g.pace)&(g.pace>0)
            ratio=g.loc[valid,name]/g.loc[valid,'pace'];cp=g[cap]
            variants.append(dict(method=name,cohort=str(key),pairs=len(ratio),finite_width_pairs=int(np.sum(np.isfinite(g[name])&np.isfinite(g.pace))),zero_native=int((g.pace==0).sum()),
                 q25=ratio.quantile(.25),median=ratio.median(),q75=ratio.quantile(.75),narrower=int((ratio<1).sum()),wider=int((ratio>1).sum()),
                 cap_values=cp.count(),cap_median=cp.median(),cap_q95=cp.quantile(.95),cap_max=cp.max()))
    save(pd.DataFrame(variants),out,'offset-summary.csv')
    p=stamp(event['peak_issue_utc'])
    peak=fc[fc.issue_ns==p].sort_values('seed')
    ext=sl[sl.extreme];hist=ext.source_segment=='historical'
    de=ww[ww.method=='pace']
    outinfo=dict(traced=len(ww),passed=int(ww.passes.sum()),width_max_abs=float(ww.difference_kw.abs().max()),
       width_exact=int((ww.difference_kw==0).sum()),native=len(iv),slots=len(sl),all_age_exact=int(sl.age.notna().sum()),
       extreme_slots=len(ext),extreme_ratios_above=int((ext.z>EXT).sum()),extreme_ages_exact=int(ext.age.notna().sum()),
       extreme_age_hist_exact=int(ext.loc[hist,'age'].notna().sum()),extreme_hist=int(hist.sum()),
       native_with_extreme=int((iv.extreme_slots>0).sum()),native_counts={str(j):int((iv.extreme_slots==j).sum()) for j in range(6)},
       age_extreme_eligible_median=float(ext.age.median()),age_extreme_eligible_max=int(ext.age.max()),
       total_pace_de=int(mcounts.query('utility=="Germany" & method.str.startswith("pace")',engine='python').n.sum()),
       total_pace_dk=int(mcounts.query('utility=="Aalborg" & method.str.startswith("pace")',engine='python').n.sum()),
       peak_issue_ns=p,peak_source_a=int(peak.source_a_ns.iloc[0]),peak_source_b=int(peak.source_b_ns.iloc[0]),
       peak_ages=[int(peak.age_a.iloc[0]),int(peak.age_b.iloc[0])],peak_z=[float(peak.z_a.iloc[0]),float(peak.z_b.iloc[0])],
       peak_a_by_seed=peak.slots_a.tolist(),peak_b_by_seed=peak.slots_b.tolist(),peak_extreme_by_seed=peak.extreme_slots.tolist(),
       model_seeds=list(SEEDS))
    (out/'study-summary.json').write_text(json.dumps(outinfo,indent=2,sort_keys=True,allow_nan=False)+'\n',encoding='utf8',newline='\n')
    if not ww.passes.all():raise ArithmeticError("See width-failures.csv")
    print(json.dumps(outinfo,indent=2),flush=True)

if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('--inputs',type=Path,required=True);ap.add_argument('--out',type=Path,required=True)
    a=ap.parse_args();work(a.inputs,a.out)
