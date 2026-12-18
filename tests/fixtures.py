"""Synthetic fixtures and read-only observation of the archived Python functions."""
import inspect
import sys
from contextlib import ExitStack
from types import SimpleNamespace
from unittest.mock import patch
import numpy as np
from settings import ORIGINAL,N,TOP

sys.path.insert(0,str(ORIGINAL))
import pace
import trace_pace
import replay
import deep_review
import analysis

class FixedGenerator:
    """Supply one deterministic initial population at a single issue."""
    def __init__(self,n,rho,factor):
        self.window=np.broadcast_to(n,(N,)).astype(int).copy()
        self.decay=np.broadcast_to(rho,(N,)).astype(float).copy()
        self.factor=np.broadcast_to(factor,(N,)).astype(float).copy()
        self.order=iter((self.decay,self.factor))
    def integers(self,low,high,size):
        assert size==N and np.all((self.window>=low)&(self.window<high))
        return self.window.copy()
    def uniform(self,low,high,size):
        # An upper endpoint exercises a state reachable by mutation rather than this initial law.
        value=next(self.order);assert size==N and np.all((low<=value)&(value<=high))
        return value.copy()

class NumpyWithDraws:
    def __init__(self,spec):
        self.random=SimpleNamespace(default_rng=lambda seed:FixedGenerator(*spec))
    def __getattr__(self,key):return getattr(np,key)

def pace_call(t,delay,c,s,y,history,seed,draws=None):
    records=[]
    def observe(i,selected,top,mix,factor,correction,radius):
        # The archived callback exports selected sources. The issuing frame makes the other
        # 25 slots visible for unit tests without changing any production variable.
        loc=sys._getframe(1).f_locals
        rec={k:np.array(loc[k],copy=True) for k in ("count","window","decay","member","samples","order","cumulative","lineage")}
        rec.update(i=i,selected=np.array(selected,copy=True),top=top.copy(),mix=mix.copy(),
                   factor=factor.copy(),all_factors=loc["factor"].copy(),correction=float(correction),radius=float(radius))
        records.append(rec)
    with ExitStack() as stack:
        if draws is not None:
            for mod in (pace,trace_pace):stack.enter_context(patch.object(mod,"np",NumpyWithDraws(draws)))
        args=t,delay,c,s,y,history,seed
        original=pace.pace_intervals(*args)
        traced=trace_pace.pace_intervals(*args,emit=observe)
    np.testing.assert_array_equal(original,traced)
    return original,records

def at_issue(history,seed=3201,draws=None,scale=1.0):
    a=np.array([0]);c=np.array([0.]);s=np.array([float(scale)]);y=np.array([np.nan])
    bounds,rec=pace_call(a,1,c,s,y,np.asarray(history,dtype=float),seed,draws)
    return bounds[0],rec[0]

def aci_call(t,delay,c,s,y,history):
    """Record the existing state after the maturity loop, before choosing this issue's radius."""
    code=replay.aci.__code__
    src,start=inspect.getsourcelines(replay.aci)
    boundary=start+next(i for i,line in enumerate(src) if line.strip()=="if alpha<=0:")
    states=[]
    def observer(frame,event,arg):
        if frame.f_code is not code:return None
        if event=="line" and frame.f_lineno==boundary:
            v=frame.f_locals;states.append((float(v["alpha"]),tuple(v["scores"])))
        return observer
    prev=sys.gettrace();sys.settrace(observer)
    try:bounds=replay.aci(t,delay,c,s,y,history)
    finally:sys.settrace(prev)
    assert len(states)==len(t)
    return bounds,states

def width(row):return row[1]-row[0]
