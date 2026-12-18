"""Certify German release counts from saved evidence. Ages are never filled by elapsed time alone."""
from bisect import bisect_left
import numpy as np
import pandas as pd

MIN=60_000_000_000
G=10*MIN
DAY=144*G

def times(x):return sorted(set(map(int,x)))
def count(a,lo,hi):return bisect_left(a,hi)-bisect_left(a,lo) if hi>lo else 0
def stamp(x):return pd.Timestamp(x,tz="UTC").value if pd.Timestamp(x).tzinfo is None else pd.Timestamp(x).value

class Packing:
    """Upper bound on additional origins with minimum separation G from known issued origins."""
    def __init__(self,known):
        self.a=times(known)
        self.prefix=[0]
        for x,y in zip(self.a,self.a[1:]):
            if y-x<G:raise ValueError("German minimum issue separation contradicted")
            self.prefix.append(self.prefix[-1]+(y-x)//G-1)
    def gaps(self,lo,hi):
        a=self.a;l=bisect_left(a,lo);r=bisect_left(a,hi)
        def empty(x,y,prev,nxt):
            if prev is not None:x=max(x,prev+G)
            if nxt is not None:y=min(y,nxt-G+1)
            return max(0,(y-x-1)//G+1)
        prev=a[l-1] if l else None;nxt=a[r] if r<len(a) else None
        if r==l:return empty(lo,hi,prev,nxt)
        return (empty(lo,a[l],prev,a[l])+self.prefix[r-1]-self.prefix[l]
                +empty(a[r-1]+1,hi,a[r-1],nxt))

class Evidence:
    def __init__(self,event,scored,traces,counts,raw=None):
        start,end=map(stamp,event["training"])
        wlo,whi=map(stamp,next(iter(event["windows"].values())))
        self.hist_end=end-6*G;self.start=max(end+1,(wlo//DAY-1)*DAY);self.end=whi
        self.eval0=max(wlo,end+1);self.eval1=whi-6*G
        scored=set(map(int,scored))
        assert len(scored)==counts["scored_by_rule"]
        historical=set();online={30:set(scored),60:set(scored)}
        for lead,t in traces:
            historical.update(times(t.loc[t.source_segment=="historical","source_issue_ns"]))
            online[lead].update(times(t.loc[t.source_segment=="online","source_issue_ns"]))
        anchors=set.union(historical,*online.values());complete=set();links=set()
        for t in anchors:
            complete.update(t-j*G for j in range(12));links.update(t-j*G for j in range(11))
        for t in historical:complete.update((t+3*G,t+6*G))
        power=set(complete)
        for lead,issued in online.items():power.update(t+lead*MIN for t in issued)
        self.certified={30:[],60:[]}
        if raw is not None:
            t=pd.to_datetime(raw.utc,utc=True).astype("int64").to_numpy()
            vals=raw[["p_net_meter_heat_power","p_net_meter_flow","p_net_supply_temperature","p_net_return_temperature"]].to_numpy(float)
            assert np.all(np.diff(t)>0)
            complete.update(map(int,t[np.isfinite(vals).all(axis=1)]))
            power.update(map(int,t[np.isfinite(vals[:,0])]))
            links.update(map(int,t[1:][np.diff(t)==G]))
            for lead in online:self.certified[lead].append((int(t[0])+11*G,int(t[-1])-lead*MIN+1))
        eligible=set(anchors)
        eligible.update(t for t in complete if all(t-j*G in complete for j in range(12))
                        and all(t-j*G in links for j in range(11)))
        hist_known=historical|{t for t in eligible if t>=start+11*G and t<self.hist_end and t+3*G in complete and t+6*G in complete}
        self.hist=times(hist_known);self.issued=times(eligible);self.pack=Packing(self.issued)
        self.positive={}
        for lead in online:
            pos=online[lead]|{t for t in eligible if self.start<=t<self.end and t+lead*MIN in power}
            self.positive[lead]=times(pos)
            expected=len(scored)+counts["missing_60_only" if lead==30 else "missing_30_only"]
            observed=count(self.positive[lead],self.eval0,self.eval1)
            if observed>expected:raise ValueError(("positive labels exceed per-case census",lead,observed,expected))
            if observed==expected:self.certified[lead].append((self.eval0,self.eval1))
        self.histset=set(self.hist)
    def active(self,day,lead,nissue):
        start=max(self.start,(day-1)*DAY);end=min(self.end,(day+1)*DAY)
        extra=int(nissue)-count(self.issued,start,end)
        if extra<0:raise ValueError(("known issues exceed stored daily total",extra))
        return Session(self,lead,start,end,extra)

class Session:
    def __init__(self,c,lead,start,end,extra):
        self.c=c;self.lead=lead;self.delay=lead*MIN
        self.start=start;self.end=end;self.extra=extra
        self.a=c.positive[lead];self.cache={}
    def bounds(self,lo,hi,hist=False):
        key=lo,hi,hist
        if key in self.cache:return self.cache[key]
        if hi<=lo:return (0,0)
        c=self.c;pos=c.hist if hist else self.a
        known=count(pos,lo,hi);cert=[] if hist else c.certified[self.lead]
        breaks=sorted({lo,hi}|{d for interval in cert for d in interval if lo<d<hi})
        maybe=0;unknown_issues=0
        for left,right in zip(breaks,breaks[1:]):
            if any(x<=left and right<=y for x,y in cert):continue
            maybe+=count(c.issued,left,right)-count(pos,left,right)
            unknown_issues+=c.pack.gaps(left,right)
        if not hist:unknown_issues=min(unknown_issues,self.extra)
        upper=known+maybe+unknown_issues
        if upper<known:raise ValueError("invalid age bounds")
        self.cache[key]=(known,upper)
        return known,upper
    def age(self,source,issue,historical):
        cut=issue-self.delay
        if historical:
            if source not in self.c.histset:raise ValueError("uncertified historical source")
            a,b=self.bounds(source+1,self.c.hist_end,True)
            x,y=self.bounds(self.start,cut)
            a+=x;b+=y
        else:
            if not self.start<=source<cut:raise ValueError("bad online chronology")
            a,b=self.bounds(source+1,cut)
        if a>149:raise ValueError(("selected age exceeds cap",a))
        b=min(149,b)
        return a if a==b else None,a,b
    def recent(self,issue,day0,R):
        cut=issue-self.delay;j=bisect_left(self.a,cut)
        avail=self.a[max(j-R,0):j]
        if len(avail)<R or avail[0]<max(self.start,day0):return None,"three_same_run_labels_unavailable"
        a,b=self.bounds(avail[0],cut)
        if a!=R or b!=R:return None,"release_order_uncertified"
        return avail,"ok"
