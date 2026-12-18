"""Exploratory location/scale controls for the frozen E33 case clocks."""
from collections import deque
import numpy as np

SEEDS=(3201,3202,3203)
HIST=512
MINUTE=60_000_000_000
DAY=1440*MINUTE

def ew_stream(t, lead, y, median, start, initial, use_model):
    """Issue forecasts first. Update only from errors for strictly matured forecasts."""
    mu,var=initial
    center=np.empty(len(t));scale=np.empty(len(t))
    cursor=start
    for i in range(start,len(t)):
        while cursor<i and t[cursor]+lead<t[i]:
            if np.isfinite(y[cursor]):
                innovation=y[cursor]-center[cursor]
                var=.92*var+.08*innovation**2
                mu=.95*mu+.05*y[cursor]
            cursor+=1
        center[i]=median[i] if use_model else mu
        scale[i]=max(1e-8,float(np.sqrt(var)))
    # Advance historical state to the end of all historical label releases.
    while cursor<len(t):
        if np.isfinite(y[cursor]):
            var=.92*var+.08*(y[cursor]-center[cursor])**2
            mu=.95*mu+.05*y[cursor]
        cursor+=1
    return center[start:],scale[start:],(mu,var)

def ew_setup(t,y,q,lead,use_model):
    warm=96
    mu=float(y[:warm].mean())
    v=float(np.mean((y[:warm]-(q[:warm,1] if use_model else mu))**2))
    start=np.searchsorted(t[:HIST],t[warm-1]+lead,side='right')
    c,s,state=ew_stream(t[:HIST],lead,y[:HIST],q[:HIST,1],start,(mu,v),use_model)
    return np.abs(y[start:HIST]-c)/s,state

def aci(t,lead,c,s,y,hres):
    """Standard ACI alpha update with a trailing empirical score distribution."""
    z=np.abs(y-c)/s
    scores=deque(hres[-100:],maxlen=100)
    alpha=.2
    rad=np.empty(len(t))
    seen=0
    for i,now in enumerate(t):
        while seen<i and t[seen]+lead<now:
            if np.isfinite(y[seen]):
                miss=float(z[seen]>rad[seen])
                alpha+=.005*(.2-miss)
                scores.append(z[seen])
            seen+=1
        if alpha<=0:
            rad[i]=np.inf
        elif alpha>=1:
            rad[i]=-np.inf
        else:
            rad[i]=np.quantile(scores,1-alpha,method='higher')
    return np.column_stack((c-s*rad,c+s*rad))

def replay_arrays(t, y, q, chosen, minutes, pace, original):
    lead=minutes*MINUTE
    half=np.abs(q[:,2]-q[:,0])*.5
    floor=max(1e-8,float(.001*np.median(half[:HIST])))
    native=np.maximum(half,floor)
    historic=np.abs(y[:HIST]-q[:HIST,1])/native[:HIST]
    centers={}
    for use_model in (True,False):
        centers[use_model]=ew_setup(t,y,q,lead,use_model)
    outputs=[]
    for day in np.unique(t[chosen]//DAY):
        ix=np.flatnonzero((np.arange(len(t))>=HIST)&(t>=(day-1)*DAY)&(t<(day+1)*DAY))
        select=chosen[ix]&(t[ix]//DAY==day)
        assert t[HIST-1]+lead<t[ix[0]], 'Historical targets overlap replay; chronological audit required'
        ts,ys=t[ix],y[ix]
        # Verify the unmodified scores for every seed at every scored issue.
        for seed in SEEDS:
            a=pace(ts,lead,q[ix,1],native[ix],ys,historic,seed)[select]
            ref=original.loc[(seed,t[ix[select]]),:].to_numpy()
            np.testing.assert_allclose(a,ref,rtol=5e-10,atol=1e-8)
        for use_model,tag in [(True,'pace_median_ew_scale'),(False,'pace_eq2_location_scale')]:
            hres,state=centers[use_model]
            c,s,_=ew_stream(ts,lead,ys,q[ix,1],0,state,use_model)
            for seed in SEEDS:
                a=pace(ts,lead,c,s,ys,hres,seed)
                outputs.append((tag,seed,ix[select],a[select]))
            if not use_model:
                outputs.append(('aci_eq2_location_scale',0,ix[select],aci(ts,lead,c,s,ys,hres)[select]))
    return outputs,half,floor
