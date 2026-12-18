import numpy as np
import pandas as pd
import replay_german_comparators as core
from german_matched_calibrators import aci, ew_setup, ew_stream, HIST, MINUTE, DAY, SEEDS
from aalborg_pace import pace_intervals as tracked














TAGS=('pace','pace_median_ew_scale','pace_eq2_location_scale')


TRACE_COLS=('method seed issue_ns tracker source_issue_ns source_segment source_release_ns source_lower_kw source_upper_kw source_center_kw source_scale_kw source_error_kw source_floor_bound source_flat_power source_affine_power issue_scale_kw correction member_weight member_factor width_contribution_kw').split()
require=core.require














def results(t,y,q,chosen,minutes,flat,affine,pace,engine,norm):
    lead=minutes*MINUTE
    half=np.abs(q[:,2]-q[:,0])*.5
    floor=max(1e-8,.001*float(np.median(half[:HIST])))
    native=np.maximum(half,floor);below=half<=floor
    labels=np.arange(len(t)); med=q[:,1]
    hs={m:ew_setup(t,y,q,lead,m) for m in (True,False)}
    start=np.searchsorted(t[:HIST],t[95]+lead,side='right')
    parts=[];traces=[];epochs=[]

    for day in np.unique(t[chosen]//DAY):
        ix=np.flatnonzero((labels>=HIST)&(t>=(day-1)*DAY)&(t<(day+1)*DAY))
        use=chosen[ix]&(t[ix]//DAY==day)
        keep=ix[use];ts=t[ix];ys=y[ix]
        require(t[HIST-1]+lead<ts[0],'Overlapping historical and online targets')
        def save(name,seed,bounds,available=True):
            lo,hi=bounds[use].T
            parts.append(pd.DataFrame(dict(engine=engine,lead_min=minutes,method=name,seed=seed,issue_ns=t[keep],
                lower_kw=lo,upper_kw=hi,observed_kw=y[keep],historical_scale_kw=norm,
                available=available,flat_power=flat[keep],affine_power=affine[keep],floor_bound=below[keep])))
        def population(name,c,s,hidx,hr,yy,do_trace=False):
            if len(hr)==0:
                for seed in SEEDS:save(name,seed,np.full((len(ix),2),np.nan),False)
                return
            source=np.r_[hidx,ix[np.isfinite(yy)]]
            sz=np.r_[hr,np.abs(yy[np.isfinite(yy)]-c[np.isfinite(yy)])/s[np.isfinite(yy)]]
            for seed in SEEDS:
                def emit(i,sel,tracker,mix,factor,corr,rad):
                    if not use[i]:return
                    idx=source[sel];width=2*s[i]*corr*mix*factor*sz[sel]
                    np.testing.assert_allclose(width.sum(),2*s[i]*rad,rtol=2e-12,atol=1e-8)
                    require(np.all(t[idx]+lead<ts[i]),'Immature error in trace')
                    for a,j in enumerate(idx):
                        if j<HIST:
                            center=hist_cent[j];scale=hist_sc[j]
                        else:
                            pos=np.searchsorted(ix,j);center=c[pos];scale=s[pos]
                        traces.append((name,seed,ts[i],int(tracker[a]),t[j],'historical' if j<HIST else 'online',t[j]+lead,min(q[j,0],q[j,2]),max(q[j,0],q[j,2]),center,scale,abs(y[j]-center),below[j],flat[j],affine[j],s[i],corr,mix[a],factor[a],width[a]))
                if do_trace:
                    b=tracked(ts,lead,c,s,yy,hr,seed,emit=emit)
                    # Instrumented and original implementations must agree on this day.
                    ref=pace(ts,lead,c,s,yy,hr,seed)
                    np.testing.assert_allclose(b,ref,rtol=2e-12,atol=1e-8)
                else:
                    b=pace(ts,lead,c,s,yy,hr,seed)
                save(name,seed,b)
        hist_cent=med[:HIST];hist_sc=native[:HIST]
        hist=np.arange(HIST); hres=np.abs(y[:HIST]-hist_cent)/hist_sc
        population('pace',med[ix],native[ix],hist,hres,ys,True)
        save('aci_foundation_native_scale',0,aci(ts,lead,med[ix],native[ix],ys,hres))
        for is_model,tag in [(True,TAGS[1]),(False,TAGS[2])]:
            hr,state=hs[is_model]
            mu0=float(y[:96].mean())
            v0=float(np.mean((y[:96]-(med[:96] if is_model else mu0))**2))
            hc,hv,_=ew_stream(t[:HIST],lead,y[:HIST],med[:HIST],start,(mu0,v0),is_model)
            hist_cent=np.full(HIST,np.nan);hist_sc=hist_cent.copy();hist_cent[start:]=hc;hist_sc[start:]=hv
            np.testing.assert_allclose(np.abs(y[start:HIST]-hc)/hv,hr)
            c,s,_=ew_stream(ts,lead,ys,med[ix],0,state,is_model)
            population(tag,c,s,hist[start:],hr,ys,True)
            save('aci_foundation_ew_scale' if is_model else 'aci_eq2_location_scale',0,aci(ts,lead,c,s,ys,hr))
        # Intervene in both historical initialization and all matured online updates.
        # Score unchanged origins, including the source type excluded from updates.
        for key,skip in [('floor',below),('flat',flat),('affine',affine)]:
            hi=hist[~skip[:HIST]]
            yy=np.where(skip[ix],np.nan,ys)
            population('pace_no_'+key+'_feedback',med[ix],native[ix],hi,hres[hi],yy)
        # Additive offset vs max-floor at the same units and two fixed offset sizes.
        for name,beta in [('pace_add_nominal',floor),('pace_add_10pct',max(1e-8,.1*float(np.median(half[:HIST]))))]:
            scale=half+beta
            population(name,med[ix],scale[ix],hist,np.abs(y[:HIST]-med[:HIST])/scale[:HIST],ys)
        epochs.append(dict(day=int(day),engine=engine,lead_min=minutes,floor_kw=floor,
            historical_n=HIST,history_bound=int(below[:HIST].sum()),online_n=len(ix),
            online_bound=int(below[ix].sum()),scored_bound=int(below[keep].sum())))
    tr=pd.DataFrame(traces,columns=TRACE_COLS).assign(engine=engine,lead_min=minutes)
    frame=pd.concat(parts,ignore_index=True)
    require(not frame.duplicated(['engine','lead_min','method','seed','issue_ns']).any(),'Duplicate method issue')
    return frame,tr,pd.DataFrame(epochs)

def focal_context(raw,t,y,meta):
    target=pd.Timestamp('2016-12-12 03:50Z').value; step=10*MINUTE
    powers,_,_,_=core.contexts(raw,t,y)
    i=np.flatnonzero(t==target).item()
    anchor=target-11*step
    window=raw.loc[(raw.index>=anchor-24*60*MINUTE)&(raw.index<=target+24*60*MINUTE)].copy()
    window.insert(0,'utc',pd.to_datetime(window.index,utc=True).astype(str))
    col=core.FIELDS[0];factor=powers[i,-1]/raw.loc[target,col]
    window['power_kw']=window[col]*factor
    # Count how far the same ramp extends on the published ten-minute grid.
    visit_start,visit_end=anchor,target;slope=(powers[i,-1]-powers[i,0])/11
    tol=4*np.spacing(np.float32(np.max(abs(powers[i]))))
    for direction in (-1,1):
        now=visit_start if direction==-1 else visit_end
        while now+direction*step in window.index:
            other=now+direction*step
            if not(abs(window.loc[other,'power_kw']-window.loc[now,'power_kw']-direction*slope)<=tol):break
            now=other
        if direction<0:visit_start=now
        else:visit_end=now
    report=dict(member=meta['member'],source_sha256=meta['source_sha256'],source_columns=meta['header'],start_ns=int(visit_start),end_ns=int(visit_end),
                increment_kw=float(slope),window_limited=bool(visit_start==window.index.min() or visit_end==window.index.max()),
                provenance='CSV values and timing only; event-specific acquisition/imputation provenance requires an indicator or upstream records.')
    return window.reset_index(drop=True),report
