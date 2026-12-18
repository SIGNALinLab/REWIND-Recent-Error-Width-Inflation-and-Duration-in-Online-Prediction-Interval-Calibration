"""Test the duration corollary against the isolated stable weighted-quantile statements."""
import argparse,ast,csv,hashlib,json,math
from decimal import Decimal,localcontext
from fractions import Fraction
from pathlib import Path
import numpy as np
import pandas as pd
from clocks import Packing,G
ROOT=Path(__file__).resolve().parents[1]
SRC=ROOT/'reference/pace.py'
assert hashlib.sha256(SRC.read_bytes()).hexdigest()=='6996bc75f05fc55185cc091ab3c0cececfbcc1f5ac9ce59c9ba7d9eb57e4485c'
tree=ast.parse(SRC.read_text());body=[n for n in ast.walk(tree) if isinstance(n,ast.Assign) and 68<=n.lineno<=72]
body.sort(key=lambda n:n.lineno)
assert [n.targets[0].id for n in body]==['order','ordered_weights','cumulative','crossings','member']
kernel=compile(ast.Module(body=body,type_ignores=[]),str(SRC),'exec')
def select(scores,rho,n):
    state=dict(np=np,samples=scores,weights=float(rho)**np.arange(len(scores))[None,:],count=np.array([n]),target=.8,factor=np.ones(1))
    exec(kernel,{'__builtins__':{}},state)
    return bool(state['member'][0]>1)
def cutoff(n,k,r):
    with localcontext() as ctx:
        ctx.prec=90
        h=Decimal(1)/5
        if r==1:return (n-k,n-math.ceil(Fraction(n,5))) if Fraction(k,n)>=Fraction(1,5) else (-1,-1)
        val=(1-r**k)/(1-r**n)
        if val<h:return -1,-1
        x=math.floor((h/val).ln()/r.ln())
        y=math.floor((h+(1-h)*r**n).ln()/r.ln())
        return min(n-k,x),min(n-1,x,y)
def test(out):
    out.mkdir(exist_ok=True,parents=True)
    ncase=ntest=0;events=[];fra=Fraction(1,5)
    for n in (10,11,15,23,80,150):
        for r in (.8,.875,.95,1.):
            rf=Fraction.from_float(r)
            for k in sorted(set((1,2,3,n//2,n))):
                observed=[];full=[]
                for b in range(n+1):
                    length=min(k,n-b)
                    # Inactive high-valued entries exercise the zero-weight mask.
                    vals=np.ones(n+3);vals[n:]=1000
                    vals[b:b+length]=100.
                    if r==1:h=Fraction(length,n)
                    else:h=rf**b*(1-rf**length)/(1-rf**n)
                    predicted=h>=fra
                    hit=select(vals,r,n)
                    if hit!=predicted:raise AssertionError((n,k,r,b,h,hit))
                    if hit:observed.append(b)
                    if hit and b+k<=n:full.append(b)
                    ntest+=1
                bf,ba=cutoff(n,k,Decimal.from_float(r))
                assert full==list(range(bf+1)) and observed==list(range(ba+1)),(n,k,r,full,observed,bf,ba)
                events.append(dict(n=n,k=k,rho=r,last_intact=bf,last_any=ba));ncase+=1
    # Exhaustively validate the clock packing bound on a small time lattice which permits off-phase issues.
    import itertools
    positions=list(range(0,5*G+1,G//2))
    valid=[set(x) for m in range(7) for x in itertools.combinations(positions,m) if all(y-x>=G for x,y in zip(x,x[1:]))]
    queries=0
    for known in [set(),{0,2*G},{G//2,3*G},{0,5*G}]:
        pack=Packing(known)
        feasible=[x-known for x in valid if known<=x]
        for a in positions:
            for b in positions:
                if b<=a:continue
                upper=pack.gaps(a,b)
                assert max(sum(a<=t<b for t in x) for x in feasible)<=upper
                queries+=1
    # With n at least 10, S_n/rho exceeds five for every permitted decay.
    lower=2+sum(Fraction(4,5)**j for j in range(1,9))
    assert lower>5
    for r in np.linspace(.8,1,21):
        for n in range(10,151):
            v=np.ones(n);v[1]=100
            assert not select(v,r,n)
    ref=pd.read_csv(ROOT/'reference/initialization-law.csv',dtype=str)
    with localcontext() as ctx:
        ctx.prec=80
        state=Fraction(1,5);m=100
        # The saved study code is also pinned, and its constants/quantile convention are checked.
        src=(ROOT/'reference/replay.py').read_text()
        assert 'alpha=.2' in src and 'maxlen=100' in src and "method='higher'" in src and 'alpha+=.005*(.2-miss)' in src
        front=[]
        for _,v in ref.iterrows():
            k=int(v.k);threshold=(state-Fraction(k,m-1))/(Fraction(5,1000)*(1-state))
            M=max(0,math.floor(threshold)+1)
            assert M==int(v.aci_consecutive_misses)
            # Reintegrate the initialization law from the pinned study constants.
            source=SRC.read_text()
            assert 'size, cap, target = 30, 150, .8' in source and 'integers(10,cap+1' in source and 'uniform(.8,1.,size)' in source
            limit=Decimal('.2');low=Decimal('.8');terms=[]
            for n in range(10,151):
                if Decimal(k)/n>=limit:terms.append(Decimal(1));continue
                if (1-low**k)/(1-low**n)<limit:terms.append(Decimal(0));continue
                left,right=low,Decimal(1)
                for _ in range(220):
                    mid=(left+right)/2
                    if (1-mid**k)/(1-mid**n)>=limit:left=mid
                    else:right=mid
                terms.append(((left+right)/2-low)/(1-low))
            prob=sum(terms)/len(terms)
            assert prob==Decimal(v.per_tracker) and 1-(1-prob)**5==Decimal(v.any_initial_five)
            front.append(dict(k=k,expected_tracker_share=str(prob),expected_count_all=str(30*prob),
                              probability_any_five=str(1-(1-prob)**5),aci_extremes=math.floor(state*(m-1))+1,consecutive_misses=M))
    fixed=pd.read_csv(ROOT/'reference/fixed-seed-initialization.csv')
    counts=[]
    for seed,rows in fixed.groupby('seed'):
        rng=np.random.default_rng(int(seed));windows=rng.integers(10,151,size=30)
        decays=rng.uniform(.8,1.,30)
        for row in rows.itertuples():
            vals=np.ones(150);vals[:row.k]=100
            chosen=[select(vals,rho,int(w)) for w,rho in zip(windows,decays)]
            if sum(chosen)!=row.affected_all or sum(chosen[:5])!=row.affected_selected:raise ArithmeticError((seed,row.k))
            counts.append(dict(seed=seed,k=row.k,affected_all=sum(chosen),affected_selected=sum(chosen[:5])))
    pd.DataFrame(counts).to_csv(out/'initial-seed-counts.csv',index=False,lineterminator='\n')
    pd.DataFrame(front).to_csv(out/'front-table.csv',index=False,lineterminator='\n')
    pd.DataFrame(events).to_csv(out/'duration-cutoffs-tests.csv',index=False,lineterminator='\n')
    out.joinpath('duration-tests.json').write_text(json.dumps(dict(parameter_sets=ncase,age_cases=ntest,
          packing_queries=queries,single_extreme_cases=21*141,archived_kernel_lines=[68,72],status='PASS'),indent=2)+'\n',encoding='utf-8',newline='\n')
    print(ncase,ntest,queries,'PASS')
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--out',required=True,type=Path);test(p.parse_args().out)
