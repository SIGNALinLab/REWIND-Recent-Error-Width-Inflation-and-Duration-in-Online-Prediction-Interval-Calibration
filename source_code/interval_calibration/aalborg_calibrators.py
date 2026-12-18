from collections import deque
import numpy as np

SEEDS=(3201,3202,3203)

HIST=512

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
