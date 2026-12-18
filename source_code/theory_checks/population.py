"""Analytic integration over the initialization law (no random sampling)."""
import csv
from decimal import Decimal,localcontext
from fractions import Fraction
from pathlib import Path
from settings import CAP,WMIN,P,RLO,RHI,TOP,N,A0,GAMMA,ATARGET,BUFFER

def share(r,n,k):
    k=min(n,k)
    if r==1:return Decimal(k)/Decimal(n)
    return (1-r**k)/(1-r**n)
def conditional(n,k):
    """Probability and decay cutoff, given a full effective window of n."""
    if share(RHI,n,k)>=1-P:return Decimal(1),RHI
    if share(RLO,n,k)<1-P:return Decimal(0),None
    lo,hi=RLO,RHI
    for _ in range(220):
        mid=(lo+hi)/2
        if share(mid,n,k)>=1-P:lo=mid
        else:hi=mid
    cutoff=(lo+hi)/2
    return (cutoff-RLO)/(RHI-RLO),cutoff
def miss_threshold(k,m=BUFFER):
    a,g,target=map(Fraction,(A0,GAMMA,ATARGET))
    if m==1:return 0 if k else None
    threshold=(a-Fraction(k,m-1))/(g*(1-target))
    return max(0,threshold.numerator//threshold.denominator+1)
def write_csv(path,rows):
    with path.open('w',encoding='utf-8',newline='') as f:
        wr=csv.DictWriter(f,fieldnames=list(rows[0]));wr.writeheader();wr.writerows(rows)
def calculate(out):
    results=[];windows=[]
    with localcontext() as ctx:
        ctx.prec=80
        for k in (1,2,3):
            values=[]
            for n in range(WMIN,CAP+1):
                q,crit=conditional(n,k);values.append(q)
                windows.append(dict(k=k,n=n,rho_cutoff=str(crit),conditional_probability=str(q)))
            q=sum(values)/len(values);misses=miss_threshold(k)
            results.append(dict(k=k,per_tracker=str(q),mean_affected_all=str(N*q),mean_affected_selected=str(TOP*q),
                 any_initial_five=str(1-(1-q)**TOP),any_initial_population=str(1-(1-q)**N),
                 aci_consecutive_misses=misses,alpha_at_min=str(A0-GAMMA*(1-ATARGET)*misses),
                 alpha_one_earlier=str(A0-GAMMA*(1-ATARGET)*(misses-1))))
    write_csv(out/'initialization-law.csv',results);write_csv(out/'window-cutoffs.csv',windows)
    return results
if __name__=="__main__":
    import argparse
    p=argparse.ArgumentParser();p.add_argument("--out",required=True,type=Path);a=p.parse_args()
    a.out.mkdir(parents=True,exist_ok=True)
    for r in calculate(a.out):
        print(r["k"],*(f"{float(r[v]):.9f}" for v in ("per_tracker","mean_affected_all","any_initial_five")),r["aci_consecutive_misses"])
