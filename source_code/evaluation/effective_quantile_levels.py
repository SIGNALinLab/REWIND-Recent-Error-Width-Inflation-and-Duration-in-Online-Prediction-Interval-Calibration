"""Compute conditional quantile levels exactly; exercise only isolated study statements on synthetic inputs."""
import argparse
import ast
import csv
import hashlib
import json
import math
from collections import Counter
from fractions import Fraction
from itertools import product
from pathlib import Path

import numpy as np

from weight_theory import archived_select, cfg

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / 'reference/replay.py'
assert SOURCE.read_bytes() == (ROOT / 'proof-tests/original/replay.py').read_bytes()
digest = hashlib.sha256(SOURCE.read_bytes()).hexdigest()
with (ROOT/'proof-tests/original/sources.csv').open() as source_list:
    assert digest in source_list.read()
P = Fraction(cfg.P)
ALPHA0, TARGET, GAMMA = map(Fraction, (cfg.A0, cfg.ATARGET, cfg.GAMMA))
MISS_DECREMENT = GAMMA*(1-TARGET)
SIZE = cfg.BUFFER
assert cfg.WMIN <= SIZE <= cfg.CAP
R_COUNTS = (1, 2, 3)
# Four illustrative decays inside the archived closed box, independent of the data.
DECAYS = tuple(Fraction(cfg.RLO)+t*(Fraction(cfg.RHI)-Fraction(cfg.RLO))
               for t in (Fraction(0), Fraction(1,2), Fraction(3,4), Fraction(1)))

def tracker_level(weights, r, p):
    return p*sum(weights)/sum(weights[r:])

def geometric_level(rho, n, r, p):
    if rho == 1:
        return p*n/(n-r)
    return p*(1-rho**n)/(rho**r-rho**n)

def aci_values(m,r,alpha):
    rank=1+math.ceil((m-1)*(1-alpha))
    older=m-r
    return rank, (Fraction(m-1,older-1)*(1-alpha) if older>=2 else None)

def archived_aci_kernels():
    fun=next(x for x in ast.parse(SOURCE.read_text()).body if isinstance(x,ast.FunctionDef) and x.name=='aci')
    update=next(x for x in ast.walk(fun) if isinstance(x,ast.AugAssign) and isinstance(x.target,ast.Name) and x.target.id=='alpha')
    call=next(x for x in ast.walk(fun) if isinstance(x,ast.Call) and isinstance(x.func,ast.Attribute) and x.func.attr=='quantile')
    assert ast.unparse(call)=="np.quantile(scores, 1 - alpha, method='higher')"
    return (compile(ast.Module(body=[update],type_ignores=[]),str(SOURCE),'exec'),
            compile(ast.Expression(call),str(SOURCE),'eval'))

UPDATE, QUANTILE = archived_aci_kernels()
def update_alpha(alpha,miss):
    state={'alpha':alpha,'miss':float(miss)}
    exec(UPDATE,{'__builtins__':{}},state)
    return state['alpha']
def aci_code(scores,alpha):
    return eval(QUANTILE,{'__builtins__':{},'np':np},{'scores':np.asarray(scores), 'alpha':float(alpha)})

def exact_selection(values,weights,p):
    total=sum(weights);running=0
    for idx in sorted(range(len(values)),key=values.__getitem__):
        running+=weights[idx]
        if running>p*total:return idx
    raise ValueError('The strict quantile has no crossing at or above level one.')

def unit_tests():
    count=Counter(secondary_float_boundary_changes=0)
    # All short score orders, including ties and interleaving across the removed boundary.
    for n in range(2,7):
        profiles={(1,)*n,tuple(range(n,0,-1)),tuple((2*j+1)%5+1 for j in range(n))}
        for w in sorted(profiles):
            for p in (Fraction(1,2), Fraction(3,4)):
                for scores in product((0,1,2),repeat=n):
                    i,full=archived_select(scores,w,p)
                    assert i==exact_selection(scores,w,p)
                    for r in range(1,n):
                        level=tracker_level(w,r,p)
                        above=min(scores[:r])>full
                        separated=min(scores[:r])>max(scores[r:])
                        if separated:
                            assert (i<r)==(level>=1)
                            count['separated_below' if level<1 else 'separated_equality' if level==1 else 'separated_above']+=1
                        if not above:continue
                        assert level<1 and level>p
                        oi=exact_selection(scores[r:],w[r:],level)
                        assert r+oi==i
                        # The older call rescales the threshold in binary64. Record any
                        # selection change caused by rounding at a cumulative-weight jump.
                        oi_code,_=archived_select(scores[r:],w[r:],float(level))
                        if r+oi_code!=i:
                            assert abs(float(level)*sum(w[r:])-float(p)*sum(w))<=np.spacing(float(p)*sum(w))*2
                            count['secondary_float_boundary_changes']+=1
                        else:
                            count['full_and_renormalized_archived_crossings_agree']+=1
                        count['identity_full_kernel_and_exact_older_rule']+=1
                        if not separated:count['identity_without_complete_separation']+=1
    # The real-arithmetic boundary alone cannot identify membership without separation.
    scores=[0,2,1]; idx,_=archived_select(scores,[1]*3,Fraction(1,2))
    assert idx==2 and tracker_level([1]*3,2,Fraction(1,2))>1
    count['interleaved_boundary_counterexample']+=1
    for m in range(2,18):
        for a in (Fraction(1,4),Fraction(1,2),Fraction(3,4),ALPHA0):
            for r in range(1,m):
                j,level=aci_values(m,r,a)
                old=list(range(1,m-r+1))
                all_scores=old+[128+i for i in range(r)]
                observed=aci_code(all_scores,a)
                assert observed==sorted(all_scores)[j-1]
                if j<=len(old):
                    assert observed==old[j-1] and r<=a*(m-1)
                    if level is not None:
                        assert level<=1
                        got=np.quantile(old,float(level),method='higher')
                        assert got==observed
                        if level==1:count['aci_level_one_selects_older_maximum']+=1
                    count['aci_rank_on_older_scores']+=1
                else:
                    assert observed>=128 and r>a*(m-1)
                    count['aci_upper_group']+=1
    # r newest need only exceed the output, not every remaining score.
    scores=[0,1,2,8,100,10,11]
    assert aci_code(scores,Fraction(1,2))==aci_code(scores[:-2],Fraction(1,4))==8
    count['aci_interleaved_scores']+=1
    alpha=float(ALPHA0)
    for r in R_COUNTS:
        alpha=update_alpha(alpha,1)
        exact=ALPHA0-r*MISS_DECREMENT
        assert abs(alpha-float(exact))<=2*np.spacing(float(ALPHA0))
        old=np.arange(1,SIZE-r+1);scores=np.r_[old,[10000]*r]
        j,level=aci_values(SIZE,r,exact)
        assert aci_code(scores,alpha)==old[j-1]==np.quantile(old,float(level),method='higher')
        count['actual_miss_step_and_table_rank']+=1
        for rho in DECAYS:
            w=[rho**j0 for j0 in range(SIZE)]
            ell=geometric_level(rho,SIZE,r,P)
            assert ell==tracker_level(w,r,P)
            # Reverse the ascending older scores so the retained ages matter.
            z=[10000.0]*r+list(range(SIZE-r,0,-1))
            idx,_=archived_select(z,w,P)
            assert idx==exact_selection(z,w,P)
            if ell<1:
                i_old,_=archived_select(z[r:],w[r:],ell)
                assert idx==r+i_old
            else:assert idx<r
            count['geometric_table_cells']+=1
    assert all(count[k] for k in ['identity_without_complete_separation','separated_below','separated_equality','separated_above','aci_level_one_selects_older_maximum'])
    return dict(status='pass',cases=dict(sorted(count.items())),source='reference/pace.py:68-72 and reference/replay.py:51,59',
                precision='Nominal exact arithmetic compared with isolated archived binary64 statements; boundary changes of a separately normalized floating implementation are counted.',
                calibration_on_study_data=False)

def build(out):
    out.mkdir(parents=True,exist_ok=True)
    tests=unit_tests()
    (out/'effective-level-tests.json').write_text(json.dumps(tests,indent=2)+'\n',encoding='utf8')
    rows=[]
    for r in R_COUNTS:
        alpha=ALPHA0-r*MISS_DECREMENT
        rank,aci_level=aci_values(SIZE,r,alpha)
        for rho in DECAYS:
            ep=geometric_level(rho,SIZE,r,P)
            rows.append(dict(n=SIZE,m=SIZE,r=r,decay=str(rho),p=str(P),recent_weight_share=str(1-P/ep),
                             pace_effective_exact=str(ep),pace_branch='upper' if ep>=1 else 'older',
                             alpha_initial=str(ALPHA0),miss_decrement=str(MISS_DECREMENT),alpha_after_misses=str(alpha),
                             aci_nominal=str(1-alpha),aci_effective_exact=str(aci_level),aci_rank=rank,older_count=SIZE-r))
    with (out/'effective-levels.csv').open('w',newline='',encoding='utf8') as f:
        writer=csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator='\n')
        writer.writeheader();writer.writerows(rows)
    print(json.dumps(tests),flush=True)
if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out',type=Path,required=True)
    build(parser.parse_args().out)
