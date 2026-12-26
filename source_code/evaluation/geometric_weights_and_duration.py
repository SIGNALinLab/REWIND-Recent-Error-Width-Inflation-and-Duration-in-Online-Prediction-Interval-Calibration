"""Exact finite-window formulas, synthetic tests of archived statements, and a vector theory figure."""
import argparse
import ast
import bisect
from collections import Counter
from fractions import Fraction
from itertools import accumulate, combinations
import json
from pathlib import Path
import sys
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.collections import PolyCollection
from matplotlib.colors import BoundaryNorm, ListedColormap
from matplotlib.cm import ScalarMappable

from duration import kernel, SRC
from study import save
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'proof-tests/code'))
import settings as cfg
P = Fraction(cfg.P)
Q = 1-P
K_PAIR = 2
MESH = 1000
def geo_prefix(decay, nmax):
    num,den = decay.as_integer_ratio()
    return [0,*accumulate(num**age * den**(nmax-1-age) for age in range(nmax))]
def threshold(total,q):
    return (total*q.numerator+q.denominator-1)//q.denominator
def cut(prefix,n,p,k):
    target = threshold(prefix[n],1-p)
    count = bisect.bisect_left(prefix,target,1,n+1)
    last=-1
    for age in range(min(n-k,int(k*p/(1-p)))+1):
        if prefix[age+k]-prefix[age]<target:break
        last=age
    return count,last

def archived_select(values, weights, p):
    vals=np.asarray(values,dtype=float)
    state=dict(np=np,samples=vals,weights=np.asarray([weights],dtype=float),count=np.array([len(weights)]),target=float(p),factor=np.ones(1))
    exec(kernel,{'__builtins__':{}},state)
    return int(state['order'][np.argmax(state['crossings'][0])]),state['member'][0]

def tests():
    cnt=Counter()
    for n in range(2,9):
        profiles = {(1,)*n, tuple(range(n,0,-1)),tuple(1+(n-j)//3 for j in range(n)),(7,)+(2,)*(n-1)}
        for weights in sorted(profiles):
            pref=[0,*accumulate(weights)]
            for p in [Fraction(1,2),Fraction(3,4),Fraction(7,8),P]:
                goal=threshold(pref[-1],1-p)
                predicted=bisect.bisect_left(pref,goal)
                empirical=n+1
                for length in range(n+1):
                    for indices in combinations(range(n),length):
                        scores=[float(i%(max(1,n//2))) for i in range(n)]
                        for j in indices:scores[j]=100+(j%2)
                        selected=archived_select(scores,weights,p)[0]
                        hit=selected in indices
                        assert hit==(sum(weights[j] for j in indices)>=goal)
                        if hit:empirical=min(empirical,length)
                        cnt['separated_sets']+=1
                assert predicted==empirical
                cnt['replacement_minima']+=1
                for k in range(1,n+1):
                    for b in range(n):
                        actual=min(k,n-b)
                        scores=[1.0]*n;scores[b:b+actual]=[128.0]*actual
                        hit=archived_select(scores,weights,p)[1]==128
                        assert hit==(pref[b+actual]-pref[b]>=goal)
                        if hit:assert b<=actual*p/(1-p)
                        cnt['intact_and_evicted_blocks']+=1
                # Start with a full ordinary window. All later admissions are separated.
                old=list(range(n)); touches=[]
                for r in range(n+1):
                    stream=[200+r-j for j in range(r)]+old[:n-r]
                    touches.append(archived_select(stream,weights,p)[1]>=200)
                    cnt['shift_issues']+=1
                assert touches==[r>=predicted for r in range(n+1)]
    # Sharp integer ages for nonintegral as well as integral real bounds.
    for p in (Fraction(1,2),Fraction(2,3),Fraction(3,4),P,Fraction(7,8)):
        for k in range(1,10):
            b=int(k*p/(1-p));n=b+k
            assert archived_select([1]*b+[200]*k,[1]*n,p)[1]==200
            assert archived_select([1]*(b+1)+[200]*k,[1]*(n+1),p)[1]==1
            cnt['sharp_integer_pairs']+=1
    # The mass theorem also allows positive weights without age monotonicity.
    for w in ([1,8,2,7,3],[3,1,5,1,6,2]):
        goal=threshold(sum(w),Fraction(1,4))
        for size in range(len(w)+1):
            for group in combinations(range(len(w)),size):
                values=[100 if i in group else 1 for i in range(len(w))]
                assert (archived_select(values,w,Fraction(3,4))[0] in group)==(sum(w[i] for i in group)>=goal)
                cnt['unordered_weight_sets']+=1
    # At positive real equality the group fills the oldest suffix and the weights are flat.
    for k in (1,2,3):
        b=int(k*P/Q);n=b+k
        for weights in ([1]*n,[1]*(n+1),[2]+[1]*(n-1),[2]*(n-1)+[1]):
            vals=[1]*len(weights);vals[b:b+k]=[100]*k
            assert (archived_select(vals,weights,P)[1]==100)==(len(weights)==n and len(set(weights))==1)
            cnt['real_equality_cases']+=1
    # Stable order for cross-boundary score ties; binary-exact p and integer masses.
    assert archived_select([5,5,1,1],[1]*4,Fraction(1,2))[0]==0
    cnt['tie_fixtures']+=1
    node=next(x for x in ast.walk(ast.parse(SRC.read_text())) if isinstance(x,ast.Assign) and x.lineno==75)
    aggregation=compile(ast.Module(body=[node],type_ignores=[]),str(SRC),'exec')
    def archived_average(members,coefficients):
        state=dict(np=np,out=np.zeros(1),i=0,corr=1,member=np.array(members),top=np.arange(len(members)),mix=np.array(coefficients))
        exec(aggregation,{'__builtins__':{}},state);return state['out'][0]
    profiles=[[3,2,1,1,1],[1]*10,[2]*11,[7,7,6,6,5,4,3,2,1],[1]*15]
    counts=[bisect.bisect_left(list(accumulate(w)),threshold(sum(w),Q))+1 for w in profiles]
    for coeff in [(1,)*5,(2,7,1,4,13)]:
        for r in range(max(map(len,profiles))+1):
            member=lambda M:[archived_select(([M]*r+[1]*len(w))[:len(w)],w,P)[1] for w in profiles]
            delta=archived_average(member(65536),coeff)-archived_average(member(1024),coeff)
            assert (delta>0)==(r>=min(counts))
            cnt['positive_mixtures']+=1
    # A nonlinear counterexample: in this shared-history test a positive harmonic mean
    # diverges only when all component quantiles are replaced, at max(counts).
    for r in range(max(map(len,profiles))+1):
        scale=2.0**24
        v=np.array([archived_select(([scale]*r+[1]*len(w))[:len(w)],w,P)[1] for w in profiles])
        h=len(v)/np.sum(1/v)
        assert (h>len(v))==(r>=max(counts))
        cnt['nonlinear_counterexamples']+=1
    for n in range(cfg.WMIN,cfg.CAP+1):
        for decay in (Fraction(cfg.RLO),Fraction(cfg.RHI)):
            expected,_=cut(geo_prefix(decay,n),n,P,K_PAIR)
            # Decimal 0.8 vs binary arithmetic at extreme n is covered by the boundary appendix.
            assert expected==(1 if decay==Fraction(cfg.RLO) else (Q*n).__ceil__())
    cnt['exact_box_endpoints']=2*(cfg.CAP-cfg.WMIN+1)
    return dict(status='pass',counts=dict(cnt),kernel='reference/pace.py:68-72,75',inputs='synthetic only')

def grid():
    rows=[]
    for r in range(int(MESH*Fraction(cfg.RLO)),int(MESH*Fraction(cfg.RHI))+1):
        prefix=geo_prefix(Fraction(r,MESH),cfg.CAP)
        for n in range(cfg.WMIN,cfg.CAP+1):
            count,last=cut(prefix,n,P,K_PAIR)
            rows.append(dict(window=n,decay_milli=r,breakdown=count,last_intact_age=last))
    df=pd.DataFrame(rows)
    assert sorted(df.breakdown.unique())==list(range(1,int(np.ceil(float(Q*cfg.CAP)))+1))
    return df

def figure(df,dst):
    plt.rcParams.update({'font.size':8,'font.family':'DejaVu Sans','pdf.fonttype':42,'svg.fonttype':'none','svg.hashsalt':'monotone-tracker-duration-v1','axes.spines.right':False,'axes.spines.top':False})
    fig,axes=plt.subplots(1,2,figsize=(7.05,3.55))
    fig.subplots_adjust(left=.08,right=.974,bottom=.34,top=.87,wspace=.28)
    for k,(ax,field,title) in enumerate(zip(axes,['breakdown','last_intact_age'],['(a)   Tracker breakdown count','(b)   Last intact age of a pair'])):
        if k==0:
            mx=int(df[field].max()); colors=plt.get_cmap('viridis')(np.linspace(.12,.95,mx))
            lower=1;ticks=[1,5,10,15,20,25,mx];lab='Replaced labels'
        else:
            mx=int(df[field].max()); colors=['#dddddd',*plt.get_cmap('magma')(np.linspace(.20,.88,mx+1))]
            lower=-1;ticks=list(range(-1,mx+1));lab='Released labels since pair'
        cmap=ListedColormap(colors);norm=BoundaryNorm(np.arange(lower-.5,mx+1.5),len(colors))
        # Layer exact unions of grid cells. Each level has one contiguous window
        # interval per sampled decay. Closing stair-step polygons avoids grid seams.
        matrix=df.pivot(index='decay_milli',columns='window',values=field)
        nvals=matrix.columns.to_numpy();decays=matrix.index.to_numpy()/MESH
        edges=np.r_[float(cfg.RLO),(decays[1:]+decays[:-1])/2,float(cfg.RHI)]
        ax.set_facecolor(colors[0])
        for level in range(lower+1,mx+1):
            mask=matrix.to_numpy()>=level
            active=np.flatnonzero(mask.any(axis=1))
            if not len(active):continue
            for band in np.split(active,np.flatnonzero(np.diff(active)>1)+1):
                left=[];right=[]
                for row in band:
                    indexes=np.flatnonzero(mask[row])
                    assert indexes[-1]-indexes[0]+1==len(indexes)
                    xleft=nvals[indexes[0]]-.5;xright=nvals[indexes[-1]]+.5
                    left.extend([(xleft,edges[row]),(xleft,edges[row+1])])
                    right.extend([(xright,edges[row]),(xright,edges[row+1])])
                ax.add_collection(PolyCollection([left+right[::-1]],facecolors=[colors[level-lower]],edgecolors='none',antialiaseds=False))
        ax.set_xlim(cfg.WMIN-.5,cfg.CAP+.5);ax.set_ylim(float(cfg.RLO),float(cfg.RHI))
        ax.set_title(title,loc='left',fontsize=9,fontweight='bold');ax.set_xlabel('Active window (labels)')
        ax.set_ylabel('Decay');ax.set_xticks([10,40,75,110,150]);ax.set_yticks([.8,.85,.9,.95,1.]);ax.tick_params(length=3)
        corner_n=cfg.CAP if k==0 else cfg.WMIN
        corner=int(matrix.loc[int(Fraction(cfg.RHI)*MESH),corner_n])
        ax.plot(corner_n,float(cfg.RHI),marker='o',markersize=3.2,markerfacecolor='white',markeredgecolor='black',markeredgewidth=.7,clip_on=False)
        ax.annotate(str(corner)+(' labels' if k==0 else ' releases'),xy=(corner_n,float(cfg.RHI)),xytext=((.73,.82) if k==0 else (.15,.79)),textcoords='axes fraction',
                    color='#202020',fontsize=7,ha='left',va='center',bbox=dict(boxstyle='round,pad=.18',fc='white',ec='none',alpha=.93),
                    arrowprops=dict(arrowstyle='-',lw=.65,color='#505050',shrinkA=1,shrinkB=2))
        bounds=ax.get_position();cax=fig.add_axes([bounds.x0,.14,bounds.width,.034])
        cb=fig.colorbar(ScalarMappable(norm=norm,cmap=cmap),cax=cax,orientation='horizontal',ticks=ticks)
        cb.ax.minorticks_off();cb.ax.tick_params(labelsize=7,length=2);cb.set_label(lab,fontsize=8)
        if k:cb.ax.set_xticklabels(['none' if t==-1 else str(t) for t in ticks])
    fig.savefig(dst/'weight-duration.pdf',metadata={'Creator':'Mathematics reproducibility package','CreationDate':None,'ModDate':None})
    fig.savefig(dst/'weight-duration.svg',metadata={'Date':None,'Creator':'Mathematics reproducibility package'})
    plt.close(fig)

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--results',type=Path,required=True);p.add_argument('--out',type=Path,required=True)
    args=p.parse_args(); report=tests(); df=grid()
    vals=dict(p=str(cfg.P),odds=int(P/Q),bound_ages=[int(k*P/Q) for k in (1,2,3)],range_min=int(df.breakdown.min()),range_max=int(df.breakdown.max()),pair_k=K_PAIR,uniform_windows=[int(k/Q) for k in (1,2,3)],step=1/MESH)
    for name,record in [('general-weight-tests',report),('theory-constants',vals)]:
        (args.results/(name+'.json')).write_text(json.dumps(record,indent=2)+'\n',encoding='utf8')
    save(df,args.results,'weight-duration-grid.csv.gz');figure(df,args.out);print(report,flush=True)
if __name__=='__main__':main()
