"""Executable checks of R1–R7, using synthetic arrays and pinned calibration functions only."""
import csv
import json
import math
import sys
import unittest
from decimal import Decimal,localcontext
from fractions import Fraction
from pathlib import Path
import numpy as np
import pandas as pd
from settings import *
from fixtures import pace,replay,deep_review,analysis,pace_call,at_issue,aci_call,width
from population import calculate,conditional,miss_threshold,share,write_csv

DETAIL={}
TABLES={}
OUT=None
LAW=None

def equalish(x,y):
    np.testing.assert_allclose(x,y,rtol=3e-12,atol=2e-12)

def block(n,k,level=1e6):
    h=np.ones(n)
    if k:h[-k:]=level
    return h

def extreme_slots(r,threshold=100.0):
    return np.flatnonzero(r["member"]/r["all_factors"]>threshold)

class Checks(unittest.TestCase):
    def test_R5_block(self):
        cases=0
        for n in (10,11,15,20,64,150):
            for rho in (.8,.87,.96,1.0):
                for k in (0,1,2,3,n):
                    h=block(n,k);_,r=at_issue(h,draws=(n,rho,1.0))
                    with localcontext() as ctx:
                        ctx.prec=70;mass=share(Decimal.from_float(rho),n,k)
                        predicted=mass>=1-P
                    self.assertEqual(len(extreme_slots(r)),N if predicted else 0,(n,rho,k))
                    self.assertEqual(bool(r["radius"]>100),predicted)
                    cases+=1
        DETAIL["block_parameter_combinations"]=cases

    def test_R5_ties(self):
        # 8 units of clean mass exactly equal .8 times 10. Strict crossing enters the tail.
        _,r=at_issue(block(10,2),draws=(10,1.,1.));self.assertTrue((r["selected"]==9).all())
        _,tie=at_issue(np.ones(10),draws=(10,1.,1.))
        # Scores tie across groups. Newest first -> 9th sorted element = original time index 1.
        self.assertTrue((tie["selected"]==1).all());self.assertTrue((tie["selected"]<8).all())
        # One arbitrary high value at the oldest age need not have the effect of a newest value.
        old=block(10,0);old[0]=1e6
        _,r0=at_issue(old,draws=(10,.8,1.));_,r1=at_issue(block(10,1),draws=(10,.8,1.))
        self.assertLess(r0["radius"],100);self.assertGreater(r1["radius"],100)
        DETAIL["boundary_mass_case"]={"n":10,"k":2,"decay":1,"clean_cumulative":8,"p_total":8,"extreme_source_index":9,"all_equal_source_index":1}

    def test_R5_arbitrary_replacement(self):
        import itertools
        n=10;rho=.93
        with localcontext() as ctx:ctx.prec=60;needed=next(k for k in range(1,n+1) if share(Decimal(str(rho)),n,k)>=1-P)
        hits_by_size={}
        for k in range(1,needed+1):
            hits=0
            for where in itertools.combinations(range(n),k):
                h=np.ones(n);h[list(where)]=1e5;_,r=at_issue(h,draws=(n,rho,1.))
                weights=np.array([rho**(n-1-j) for j in range(n)])
                expected=weights[list(where)].sum()>=(1-float(P))*weights.sum()
                self.assertEqual(r["radius"]>100,expected);hits+=int(expected)
            hits_by_size[k]=hits
        self.assertTrue(all(v==0 for j,v in hits_by_size.items() if j<needed))
        self.assertGreater(hits_by_size[needed],0)
        DETAIL["arbitrary_replacements"]={"n":n,"rho":rho,"minimum_count":needed,"breaking_subsets_by_size":hits_by_size}

    def test_R5_minimum_formula(self):
        checked=0
        for n in (10,15,77,CAP):
            for rstr in (".8",".935",".99999","1"):
                with localcontext() as c:
                    c.prec=65;rho=Decimal(rstr)
                    if rho==1:bc=math.ceil(Fraction(1-P)*n)
                    else:bc=math.ceil((P+(1-P)*rho**n).ln()/rho.ln())
                    self.assertLess(share(rho,n,bc-1),1-P);self.assertGreaterEqual(share(rho,n,bc),1-P)
                for k in (bc-1,bc):
                    _,state=at_issue(block(n,k),draws=(n,float(rho),1.))
                    self.assertEqual(len(extreme_slots(state))>0,k==bc)
                checked+=1
        DETAIL["minimum_formula_cases"]=checked

    def test_R5_initialization(self):
        rows=[]
        for seed in SEEDS:
            for k in (1,2,3):
                _,r=at_issue(block(CAP,k),seed=seed)
                pred=np.array([share(Decimal.from_float(float(rho)),int(n),k)>=1-P
                               for rho,n in zip(r["decay"],r["count"])])
                actual=extreme_slots(r)
                np.testing.assert_array_equal(actual,np.flatnonzero(pred))
                np.testing.assert_array_equal(r["top"],np.arange(TOP));equalish(r["mix"],np.full(TOP,1/TOP))
                indices=[int(x) for x in r["top"] if pred[x]]
                rows.append(dict(seed=seed,k=k,affected_all=len(actual),all_count=N,affected_selected=len(indices),selected_count=TOP,
                                 affected_selected_indices=" ".join(map(str,indices)),aggregate_affected=bool(indices)))
        TABLES["fixed-seed-initialization.csv"]=rows

    def test_R5_aggregate(self):
        # An affected slot outside the chosen five has no output slope; one inside is sufficient.
        def one_at(slot):
            rr=np.full(N,.99);rr[slot]=.8
            levels=(1e3,1e6);rs=[at_issue(block(10,1,v),draws=(10,rr,1.))[1] for v in levels]
            return (rs[1]["radius"]-rs[0]["radius"])/(levels[1]-levels[0])
        equalish(one_at(0),1/TOP);equalish(one_at(TOP),0.)
        DETAIL["aggregate_radius_slopes"]={"one_selected":float(one_at(0)),"one_unselected":float(one_at(TOP))}

    def test_R5_law_quadrature(self):
        # Independent integral: uniform grid in decay, count passing window lengths at each endpoint.
        # Monotonicity in decay brackets the integral between right and left rectangle sums.
        count=4096
        grid=np.linspace(float(RLO),float(RHI),count+1);n=np.arange(WMIN,CAP+1)
        for x in LAW:
            k=x["k"];frac=np.empty(len(grid))
            for i,r in enumerate(grid[:-1]):
                mass=-np.expm1(k*np.log(r))/-np.expm1(n*np.log(r));frac[i]=np.mean(mass >= float(1-P))
            frac[-1]=np.mean(5*k>=n) if P==Decimal(".8") else np.mean(k/n>=float(1-P))
            lo,hi=frac[1:].mean(),frac[:-1].mean()
            q=float(x["per_tracker"]);self.assertLessEqual(lo,q+1e-13);self.assertLessEqual(q,hi+1e-13)
            equalish(float(x["any_initial_five"]),1-(1-q)**TOP)
        DETAIL["independent_quadrature_subintervals"]=count

    def test_R5_roundoff(self):
        differences=[];all_cases=[];tested=0
        with localcontext() as ctx:
            ctx.prec=80
            for n,k in ((10,1),(11,2),(30,3),(100,1)):
                _,crit=conditional(n,k)
                r0=float(crit)
                for rho in sorted({np.nextafter(r0,-np.inf),r0,np.nextafter(r0,np.inf)}):
                    if not (float(RLO)<=rho<=float(RHI)):continue
                    h=block(n,k)
                    _,state=at_issue(h,draws=(n,rho,1.))
                    ideal=share(Decimal.from_float(float(rho)),n,k)
                    rational_rho=Fraction.from_float(float(rho))
                    exact=(1-rational_rho**k)/(1-rational_rho**n)
                    ideal_hit=exact>=Fraction(1-P)
                    self.assertEqual(ideal_hit,ideal>=1-P)
                    ideal_binary_p=exact>=1-Fraction.from_float(float(P))
                    # First cumulative after the last ordinary observation vs actual rounded threshold.
                    cum=state["cumulative"][0];before=float(cum[n-k-1]);threshold=float(float(P)*cum[-1])
                    code_hit=bool(state["radius"]>100);self.assertEqual(code_hit,before<=threshold);tested+=1
                    comparison=dict(n=n,k=k,rho_binary64_hex=float(rho).hex(),rho_repr=repr(float(rho)),
                            mass_decimal_80=str(ideal),ideal_cutoff=str(1-P),exact_rule_extreme=bool(ideal_hit),
                            exact_rule_with_binary_p_extreme=bool(ideal_binary_p),
                            computed_clean_cumulative=repr(before),computed_p_times_total=repr(threshold),code_extreme=code_hit)
                    all_cases.append(comparison)
                    if ideal_hit!=code_hit:differences.append(comparison)
        TABLES["near-threshold-cases.csv"]=all_cases
        TABLES["threshold-roundoff.csv"]=differences
        DETAIL["floating_boundary"]={"fixtures":tested,"different_from_real_arithmetic":len(differences)}

    def test_R5_ACI(self):
        # Initial-alpha boundary in a full or partial buffer, including clean/extreme equality at the rank boundary.
        for m in (1,6,11,20,100):
            kmin=math.floor(Fraction(A0)*(m-1))+1
            for k in sorted({0,max(0,kmin-1),kmin,m}):
                b,st=aci_call(np.array([0]),0,np.zeros(1),np.ones(1),np.array([0.]),block(m,k))
                self.assertEqual(b[0,1]>100,k>=kmin,(m,k))
        for k in (1,2,3):
            stop=miss_threshold(k)
            for M in (stop-1,stop):
                y=np.arange(1.,M+2.);y[M-k:M]=1e4+np.arange(k)
                b,st=aci_call(np.arange(M+1),0,np.zeros(M+1),np.ones(M+1),y,np.zeros(BUFFER))
                self.assertTrue((y[:M]>b[:M,1]).all());a,buf=st[M];self.assertEqual(sum(z>=1e4 for z in buf),k)
                equalish(a,float(A0-GAMMA*(1-ATARGET)*M))
                self.assertEqual(b[M,1]>=1e4,M==stop)
        DETAIL["ACI_initial_min_extremes"]=math.floor(Fraction(A0)*(BUFFER-1))+1

    def test_R5_ACI_rank_boundary(self):
        fixtures=[];difference=0
        for hits in range(50):
            alpha_exact=Fraction(A0)+hits*Fraction(GAMMA)*Fraction(ATARGET)
            for m in range(2,BUFFER+1):
                cnt=alpha_exact*(m-1)
                if cnt.denominator!=1 or not (1<=cnt<=m-hits):continue
                k=int(cnt);Q=hits+1
                b,st=aci_call(np.arange(Q),0,np.zeros(Q),np.ones(Q),np.zeros(Q),block(m-hits,k))
                alpha,state=st[-1];self.assertEqual(len(state),m)
                index=math.ceil((m-1)*(1-alpha))
                actual=bool(b[-1,1]>100)
                self.assertEqual(actual,index>=m-k)
                if actual:difference+=1
                fixtures.append(dict(m=m,k=k,hits=hits,alpha_exact=str(alpha_exact),alpha_float=repr(alpha),
                        exact_rule_extreme=False,code_extreme=actual,code_zero_based_rank=index))
        self.assertGreater(len(fixtures),0)
        TABLES["aci-rank-boundaries.csv"]=fixtures
        DETAIL["ACI_floating_boundary"]={"fixtures":len(fixtures),"different_from_real_arithmetic":difference}

    def test_R1_attribution(self):
        t,c,s,y,eh,sh=synthetic_stream()
        h=np.abs(eh)/sh
        intervals,records=pace_call(t,4,c,s,y,h,SEEDS[0])
        finite=np.isfinite(y)
        err=np.r_[np.abs(eh),np.abs(y[finite]-c[finite])]
        scale=np.r_[sh,s[finite]]
        reused=online=0
        for i,(row,r) in enumerate(zip(intervals,records)):
            src=r["selected"]
            weights=2*r["correction"]*r["mix"]*r["factor"]
            by_source=[weights[src==j].sum()*err[j]*s[i]/scale[j] for j in np.unique(src)]
            equalish(sum(by_source),width(row))
            equalish(width(row),2*s[i]*r["radius"])
            self.assertTrue(np.all(r["mix"]>0))
            reused+=int(len(np.unique(src))<len(src));online+=int(np.any(src>=len(h)))
        self.assertGreater(reused,0);self.assertGreater(online,0)
        DETAIL["R1_synthetic"]={"intervals":len(t),"duplicate_sources":reused,"online_sources":online}

    def test_R1_endpoint_rounding(self):
        center=np.array([float(2**56)])
        intervals,r=pace_call(np.array([0]),1,center,np.ones(1),np.array([np.nan]),np.ones(10),SEEDS[0],(10,1.,1.))
        intended=2*r[0]["radius"]
        self.assertGreater(intended,0);self.assertEqual(width(intervals[0]),0.)
        DETAIL["endpoint_rounding"]={"center":int(center[0]),"exact_width":int(intended),"stored_width":int(width(intervals[0]))}

    def test_R2_active_pool(self):
        t,c,s,y,eh,sh=synthetic_stream()
        h=np.abs(eh)/sh
        intervals,records=pace_call(t,4,c,s,y,h,SEEDS[1])
        for i,(row,r) in enumerate(zip(intervals,records)):
            kept=np.isfinite(y)&(t+4<t[i])
            admitted=np.r_[h,np.abs(y[kept]-c[kept])/s[kept]]
            L=int(max(r["count"]));self.assertGreater(L,0);self.assertLessEqual(L,CAP)
            active=admitted[-L:]
            lower=float(2*CLO*ALO)*s[i]*active.min()
            upper=float(2*CHI*AHI)*s[i]*active.max()
            self.assertGreaterEqual(width(row)+1e-10,lower);self.assertLessEqual(width(row),upper+1e-10)
        h=np.zeros(CAP+1);h[0]=1e9;h[-10]=1e4
        row,r=at_issue(h,draws=(10,1.,1.))
        self.assertEqual(r["count"].max(),10);self.assertEqual(h[-10:].max(),1e4)
        self.assertTrue(np.all(h[r["selected"]]==0));self.assertEqual(width(row),0.)
        for hist,window in ((np.array([3.]),10),(np.full(CAP,2.),CAP),(np.zeros(23),23)):
            for fac in (float(ALO),float(AHI)):
                row,r=at_issue(hist,draws=(window,.90,fac),scale=5.)
                equalish(width(row),2*5*r["correction"]*fac*hist[-1])
        clips=[]
        for all_hit in (False,True):
            T=174;tgrid=np.arange(T);vals=np.zeros(T) if all_hit else np.exp2(np.arange(1.,T+1))
            _,states=pace_call(tgrid,0,np.zeros(T),np.ones(T),vals,np.ones(CAP),SEEDS[2])
            clips.append(states[-1]["correction"])
        equalish(clips,[float(CHI),float(CLO)])
        DETAIL["correction_clips_reached"]=clips
        DETAIL["R2_synthetic"]={"intervals_in_stream":len(t),"unselected_active_max":float(h[-10:].max()),"associated_width":0.,"older_excluded_score":float(h[0])}

    def test_R3_scales(self):
        H=replay.HIST;M=8
        unit=replay.MINUTE
        t=np.r_[np.arange(H)*10*unit,7*replay.DAY+np.arange(M)*10*unit].astype(np.int64)
        chosen=np.arange(len(t))>=H
        y=2.+np.sin(np.arange(len(t))/12.)
        blank=np.zeros(len(t),dtype=bool)
        for median in (0.,4.):
            h=np.full(len(t),median);h[:4]=[0,0,1,9];h[H:]=[0.,1e-9,.002,1.,20.,2.,0.,3.]
            q=np.column_stack((-h,np.zeros(len(t)),h))
            found={}
            def testing_pace(ts,delay,c,s,ys,hr,seed):
                caller=sys._getframe(1).f_locals
                name=caller["name"]
                if seed==SEEDS[0]:found[name]=(s.copy(),hr.copy())
                return pace.pace_intervals(ts,delay,c,s,ys,hr,seed)
            deep_review.results(t,y,q,chosen,30,blank,blank,testing_pace,"synthetic",1.)
            for name,beta in (("pace",BETA),("pace_add_nominal",BETA),("pace_add_10pct",BETA_LARGE)):
                delta=max(float(EPS),float(beta)*np.median(h[:H]))
                sc,hr=found[name]
                expected=np.maximum(h,delta) if name=="pace" else h+delta
                equalish(sc,expected[H:]);equalish(hr,np.abs(y[:H])/expected[:H])
                ratios=sc[:,None]/expected[:H]
                upper=sc/delta if name=="pace" else 1+h[H:]/delta
                self.assertTrue(np.all(ratios <= upper[:,None] + np.maximum(1,upper[:,None])*1e-14))
                equalish(ratios[:,0],upper)
                if name=="pace" and median>0:self.assertTrue((upper<=sc/(float(BETA)*median)).all())
        DETAIL["R3_synthetic"]={"median_half_widths":[0,4],"variants":3}

    def test_R4_ew_scale(self):
        t=np.array([0,3,5,6,8,11,19,20,32])
        y=np.array([0.,np.nan,4.,0.,1.,np.nan,0.,0.,0.]);med=np.zeros_like(y)
        ret,inn=float(RETENTION),float(INNOVATION)
        for init in (0.,4.,1e-24):
            for use in (True,False):
                c,s,_=replay.ew_stream(t,5,y,med,0,(0.,init),use)
                admitted=np.array([np.sum(np.isfinite(y)&(t+5<v)) for v in t])
                for i in range(len(t)):
                    for j in range(i,len(t)):
                        rhs=ret**((admitted[j]-admitted[i])/2)*s[i]
                        self.assertGreaterEqual(s[j]+8*np.spacing(max(rhs,s[j])),rhs)
        _,s,_=replay.ew_stream(np.arange(7),0,np.zeros(7),np.zeros(7),0,(0.,4.),True)
        equalish(s,2*ret**(np.arange(7)/2))
        ratios=[]
        for e in (1.,1e3,1e9):
            _,s,_=replay.ew_stream(np.array([0,1]),0,np.array([e,0.]),np.zeros(2),0,(0.,1.),True)
            ratios.append(e/s[0]);self.assertLessEqual(e/s[1],inn**-.5+2e-15)
            equalish(s[1],(ret+inn*e**2)**.5)
        self.assertGreater(ratios[-1],1e8*ratios[0])
        DETAIL["R4_synthetic"]={"issue_time_ratios":ratios}

    def test_R6_clock(self):
        n=1200;target=float(ATARGET);gamma=float(GAMMA);a0=float(A0)
        branches=set();backlogs=set();batch=False;equal_clock=False;ran=0
        for delay in (0,65):
            t=np.r_[0,np.cumsum(np.resize([5,60,1,90,4,65,3],n-1))]
            for hard in (False,True):
                y=np.arange(1.,n+1) if hard else np.zeros(n)
                y[17::71]=np.nan
                b,st=aci_call(t,delay,np.zeros(n),np.ones(n),y,np.zeros(BUFFER))
                misses=(y>b[:,1])|(y<b[:,0]);good=np.isfinite(y)
                E=misses[good].astype(float);T=0;Pmax=0;prev_rel=0
                for i in np.flatnonzero(good):
                    rel=good&(t+delay<t[i])
                    pend=good&(t<t[i])&(t+delay>=t[i])
                    Pmax=max(Pmax,int(pend.sum()));backlogs.add(int(pend.sum()))
                    batch|=int(rel.sum())-prev_rel>1;prev_rel=int(rel.sum())
                    equal_clock|=bool((pend&(t+delay==t[i])).any())
                    alpha=st[i][0]
                    equalish(alpha,a0+gamma*(int(rel.sum())*target-misses[rel].sum()))
                    if alpha<=0:branches.add("full");self.assertFalse(misses[i])
                    if alpha>=1:branches.add("empty");self.assertTrue(misses[i])
                    v=a0+gamma*(T*target-E[:T].sum())
                    d=v-alpha
                    self.assertLessEqual(d,gamma*target*pend.sum()+1e-11)
                    self.assertGreaterEqual(d,-gamma*(1-target)*pend.sum()-1e-11)
                    T+=1
                    deviation=E[:T].mean()-target
                    self.assertLessEqual(deviation,(a0/gamma+(1-target)*(Pmax+1))/T+1e-12)
                    self.assertGreaterEqual(deviation,-((1-a0)/gamma+target*(Pmax+1))/T-1e-12)
                ran+=1
        self.assertEqual(branches,{"full","empty"});self.assertGreater(len(backlogs),2)
        self.assertTrue(batch and equal_clock)
        DETAIL["R6_synthetic"]={"streams":ran,"pending_counts":sorted(backlogs),"included_at_equality":bool(equal_clock),"batched_release":bool(batch)}

    def test_R7_interval_score(self):
        levels=np.array([0.,1.,2.,3.,6.,11.])
        H=np.array([.5,1,2,2,3.5,4.]);h=np.array([.5,.5,.5,1.,1.,1.])
        def score(y,lo,hi):
            tab=pd.DataFrame(dict(observed_kw=y,lower_kw=lo,upper_kw=hi,center_kw=(lo+hi)/2,
                                  normalizer_kw=np.ones(len(y))))
            return analysis.metrics(tab)["score_kw"].to_numpy()
        dW=2*(H-h);a=float(ATARGET)
        for sign in (-1,1):
            y=sign*levels
            diff=score(y,-H,H)-score(y,-h,h)
            exact=dW-(2/a)*np.minimum(np.maximum(np.abs(y)-h,0),dW/2)
            equalish(diff,exact)
            self.assertTrue((diff>=(1-1/a)*dW-1e-12).all());self.assertTrue((diff<=dW+1e-12).all())
        # Endpoints attained for the very same pair from the archived PACE implementation.
        br,r=at_issue(np.ones(10)*3,draws=(10,1.,1.),scale=2.)
        y=np.array([0.,20.]);H=np.full(2,br[1]);h=np.array([1.,1.])
        I=score(y,-H,H);J=score(y,-h,h)
        equalish(I-J,[2*(H[0]-1),(1-1/a)*2*(H[1]-1)])
        ids=r["selected"];j=ids[0]
        contribution=2*2*r["correction"]*np.sum(r["mix"][ids==j]*r["factor"][ids==j])*3
        lower=max(contribution,float(2*CLO*ALO)*2*3)
        self.assertTrue((I-J>=lower-J-1e-12).all())
        other=score(y,np.array([-3.,4.]),np.array([2.,9.]))
        self.assertTrue((I-other>=lower-other-1e-12).all())
        DETAIL["R7_synthetic"]={"equal_center_score_differences":(I-J).tolist()}

def synthetic_stream():
    hidx=np.arange(179);hist_scale=.5+(hidx%13)/8
    hist_e=np.cos(hidx*.9)*(1+hidx%17)
    i=np.arange(225);t=np.cumsum(1+i%3)
    c=np.cos(i/3);s=.25+(i%9)/4
    y=c+((i%11)-5)*(.5+i/8);y[19::33]=np.nan
    return t,c,s,y,hist_e,hist_scale

def main():
    import argparse
    global OUT,LAW
    p=argparse.ArgumentParser();p.add_argument("--out",required=True,type=Path)
    OUT=p.parse_args().out;OUT.mkdir(parents=True,exist_ok=True)
    LAW=calculate(OUT)
    rows=[];ok=True
    for name in unittest.defaultTestLoader.getTestCaseNames(Checks):
        result=unittest.TestResult();Checks(name).run(result)
        errors=[trace for _,trace in result.errors+result.failures]
        status="FAIL" if errors else "PASS"
        rows.append({"test":name,"status":status,"detail":"\n".join(errors)})
        print(f"{status}  {name}",flush=True)
        for msg in errors:print(msg,flush=True)
        ok=ok and not errors
    write_csv(OUT/"test-results.csv",rows)
    for name,records in TABLES.items():
        if records:write_csv(OUT/name,records)
    (OUT/"test-details.json").write_text(json.dumps(DETAIL,indent=2,sort_keys=True)+"\n",encoding="utf-8",newline="\n")
    return 0 if ok else 1

if __name__=="__main__":raise SystemExit(main())
