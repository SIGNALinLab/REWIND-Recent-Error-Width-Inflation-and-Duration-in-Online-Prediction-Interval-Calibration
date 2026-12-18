"""Reproducible synthetic checks of the fixed-state distributional results. No study data."""
import argparse
from collections import Counter
from decimal import Decimal, localcontext
from fractions import Fraction as F
from itertools import combinations, product
import json
import math
from pathlib import Path
import sys

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'code'))
from weight_theory import archived_select
from effective_levels import aci_code
from gaussian_tail import fixture_erfc
from verify_review import check_shift_assumption
import settings as cfg

D = Decimal
P = F(cfg.P)
SEED = 260721
DRAWS = 2_000_000
CHUNK = 25_000
Z_LIMIT = 6
PARETO_INDEX = F(3,2)
PARETO_THRESHOLD = 10
LEVELS = (F(4,5), F(9,10), F(1,2), F(3,4), F(1,3))
DECAYS = (F(85,100), F(95,100), F(1))
TAIL_EXPECTED = [('4.414173E-2', 1, 1), ('2.466130E-2', 2, 28), ('2.466130E-2', 2, 28)]
RATIO_EXPECTED = ['1.135170', '1.001400', '1.000014']


def require(value, message):
    if not value:
        raise AssertionError(message)


def prefix_cross(weights, p):
    total = sum(weights)
    mass = 0
    for i, w in enumerate(weights, 1):
        mass += w
        if mass >= (1-p)*total:
            return i
    raise ValueError("Empty or invalid positive profile")


def exact_quantile(values, weights, p):
    mass = 0
    target = p*sum(weights)
    for i in sorted(range(len(values)), key=values.__getitem__):
        mass += weights[i]
        if mass > target:
            return values[i]
    raise ValueError("No strict crossing")


def counts_by_size(weights, p):
    n = len(weights)
    cutoff = (1-p)*sum(weights)
    return [sum(sum(weights[i] for i in subset) >= cutoff for subset in combinations(range(n), k))
            for k in range(n+1)]


def tail(counts, u):
    n = len(counts)-1
    if u == 0 or u == 1:
        return u
    return sum(count * u**k * (1-u)**(n-k) for k,count in enumerate(counts))


def vector_quantile(scores, weights, p):
    """Batch translation of the archived stable sort, strict crossing, and unit multiplier."""
    order = np.argsort(scores, axis=1, kind='stable')
    cdf = np.cumsum(weights[order], axis=1)
    positions = (cdf > float(p)*cdf[:, -1:]).argmax(axis=1)
    chosen = order[np.arange(len(scores)), positions]
    return scores[np.arange(len(scores)), chosen]


def code_check(scores, weights, p, quantiles):
    for row, value in zip(scores, quantiles, strict=True):
        require(archived_select(row, weights, p)[1] == value, 'Batched and archived PACE quantiles differ')


def rounded_comparison(observed, requested):
    benchmark = D(requested)
    displayed = observed.quantize(D(1).scaleb(benchmark.as_tuple().exponent))
    return dict(computed=str(observed), expected=requested, difference=str(observed-benchmark),
                matches_expected_precision=displayed == benchmark)


def check_mass(rng):
    comparisons = ties = 0
    for n in range(1,13):
        for _ in range(40):
            weights = [int(i) for i in rng.integers(1,25,size=n)]
            scores = [F(int(x),2) for x in rng.integers(0,7,size=n)]
            ties += int(len(set(scores)) < n)
            for p in LEVELS:
                chosen = exact_quantile(scores, weights, p)
                for tick in range(-1,16):
                    x = F(tick,4)
                    above = sum(w for w,z in zip(weights,scores) if z>x)
                    require((chosen>x)==(above >= (1-p)*sum(weights)), 'Exact exceedance mass mismatch')
                    comparisons += 1
    checked = skipped = 0
    for idx in range(1800):
        n = int(rng.integers(cfg.WMIN,cfg.CAP+1))
        rho = float(rng.uniform(float(cfg.RLO),1)) if idx % 8 else 1.
        weights = rho**np.arange(n)
        values = 1+rng.pareto(float(PARETO_INDEX),n)
        picked = archived_select(values,weights,P)[1]
        ordered = np.sort(values)
        for x in (0.,*ordered[::max(1,n//9)],picked,float(ordered[-1])+1.):
            mass = math.fsum(weights[values>x])
            total = math.fsum(weights)
            if abs(mass/total - float(1-P)) <= 64*n*np.finfo(float).eps:
                skipped += 1
                continue
            require((picked>x)==(mass >= float(1-P)*total),'Floating mass mismatch outside boundary band')
            checked += 1
    require(skipped>0 and ties>0,'Boundary and tied cases expected')
    return dict(exact_checks=comparisons,tied_vectors=ties,floating_checks=checked,
                near_boundary_skips=skipped,mismatches=0)


def probability_check(count, size, probability):
    observed = count/size
    tolerance = Z_LIMIT*math.sqrt(probability*(1-probability)/size)+1/size
    require(abs(observed-probability)<=tolerance, 'Probability beyond pre-set Monte Carlo tolerance')
    return dict(exceedances=count, draws=size, empirical=observed, theoretical=probability,
                tolerance=tolerance)


def analytic_tails():
    output = []
    for rho, (expected,k0,nk0) in zip(DECAYS,TAIL_EXPECTED,strict=True):
        weights = [rho**j for j in range(8)]
        counts = counts_by_size(weights,P)
        k = next(j for j,v in enumerate(counts) if v)
        from_code=[0]*9
        for pattern in product((0,1),repeat=8):
            hit=archived_select(pattern,weights,P)[1]>0
            from_code[sum(pattern)]+=int(hit)
        require(from_code==counts,'Every Bernoulli pattern checked against archived strict crossing')
        require((k,counts[k])==(k0,nk0),'Replacement count or leading multiplicity differs')
        # The coefficients of u^K in the degree-n Bernstein basis count supersets
        # of one fixed K-set. These two inequalities imply the bounds for every u in [0,1].
        for j in range(k,9):
            c = math.comb(8-k,j-k)
            require(c <= counts[j] <= math.comb(8,k)*c,'All-threshold coefficient certificate failed')
        with localcontext() as ctx:
            ctx.prec = 65
            cutoff=D(PARETO_THRESHOLD)
            u = D(1)/(cutoff*cutoff.sqrt())
            p10 = tail(counts,u)
            comparisons = [rounded_comparison(tail(counts,D(t))/D(t)**k,e)
                           for t,e in zip(('0.01','0.0001','0.000001'),RATIO_EXPECTED)] if rho==DECAYS[0] else []
            comp = rounded_comparison(p10,expected)
        ratios = {}
        for u in (F(1,100),F(1,10000),F(1,1000000)):
            ratios[str(u)] = str(tail(counts,u)/u**k)
        # Integrating each monomial of the exact tail for x>=1 gives the Pareto moment.
        power = [sum(counts[j]*math.comb(8-j,h-j)*(-1)**(h-j) for j in range(h+1)) for h in range(9)]
        require(next(i for i,v in enumerate(power) if v)==k and power[k]==counts[k],
                'Leading nonzero power for moment criterion')
        a = PARETO_INDEX
        s = F(1,2)
        moment = 1+sum(s*power[h]/(a*h-s) for h in range(k,9))
        if rho==1:
            rank = 8-k+1
            beta_ratio = math.exp(math.lgamma(9)+math.lgamma(9-rank-float(s/a))
                                  -math.lgamma(9-float(s/a))-math.lgamma(9-rank))
            require(math.isclose(float(moment),beta_ratio,rel_tol=1e-12),'Uniform Pareto order-statistic moment')
        require(moment>1 and power[k]>0,'Pareto moment and positive boundary log term')
        output.append(dict(decay=str(rho),K=k,N_K=counts[k],counts=counts,archived_pattern_checks=2**len(weights),
                           probability_at_10=comp,ratio_checks=comparisons,tail_ratios_exact=ratios,
                           all_threshold_bounds='Bernstein coefficients verified',
                           pareto_half_moment_exact=str(moment),first_divergent_order=str(a*k)))
    return output


def simulate_tails_and_aggregate(rng, exact):
    profiles = [float(d)**np.arange(8) for d in DECAYS]
    # A positive mixture on suffixes of one shared history; no independence between members.
    members = [(8,.85,.45), (6,.95,.35), (5,1.,.20)]
    # The uniform n=5 profile sits at exact mass equality. NumPy and exact strict
    # crossing coincide (target times five is exactly four).
    thresholds = (3.,6.,10.)
    bounds = []
    for x in thresholds:
        lower = (max(1.,x/members[0][2]))**-1.5
        upper = 0
        for n,rho,w in members:
            kval = prefix_cross(sorted([F(str(rho))**j for j in range(n)],reverse=True),P)
            upper += math.comb(n,kval)*min(1.,x**-1.5)**kval
        bounds.append((lower,upper))
    hits = np.zeros(3,dtype=np.int64)
    mix_hits = np.zeros(len(thresholds),dtype=np.int64)
    checked_kernel = 0
    for start in range(0,DRAWS,CHUNK):
        data = 1+rng.pareto(float(PARETO_INDEX),(min(CHUNK,DRAWS-start),8))
        ordered = [vector_quantile(data,w,P) for w in profiles]
        hits += [np.count_nonzero(z>PARETO_THRESHOLD) for z in ordered]
        for w,z in zip(profiles,ordered,strict=True):
            code_check(data[:4],w,P,z[:4])
            checked_kernel += 4
        qs = [ordered[0]]
        for n,rho,_ in members[1:]:
            w=rho**np.arange(n)
            z=vector_quantile(data[:,:n],w,P)
            code_check(data[:4,:n],w,P,z[:4])
            checked_kernel+=4
            qs.append(z)
        mix=sum(w*z for (_,_,w),z in zip(members,qs,strict=True))
        for i,x in enumerate(thresholds):
            require(np.all((members[0][2]*qs[0]<=x)|(mix>x)), 'Lower event inclusion')
            require(np.all((mix<=x)|np.any(np.array(qs)>x,axis=0)), 'Upper event inclusion')
            mix_hits[i]+=np.count_nonzero(mix>x)
    for row,h in zip(exact,hits,strict=True):
        row['simulation']=probability_check(int(h),DRAWS,float(row['probability_at_10']['computed']))
    mixture=[]
    for x,(lo,hi),h in zip(thresholds,bounds,mix_hits,strict=True):
        obs=h/DRAWS
        require(lo<=obs<=hi,'Aggregate empirical estimate outside analytical bounds')
        mixture.append(dict(x=x,lower=lo,empirical=float(obs),upper=hi,count=int(h)))
    return dict(draws=DRAWS,profiles=members,thresholds=mixture,archived_pace_crosschecks=checked_kernel)


def aci_check(rng):
    m, alpha = 20,F(1,5)
    k=math.floor(alpha*(m-1))+1
    rank=m-k+1
    require((rank,k)==(17,4),'ACI rank')
    x=4.
    u=x**-1.5
    pr=sum(math.comb(m,j)*u**j*(1-u)**(m-j) for j in range(k,m+1))
    h=cases=0
    for _ in range(20):
        data=1+rng.pareto(float(PARETO_INDEX),(CHUNK,m))
        v=np.quantile(data,1-float(alpha),axis=1,method='higher')
        for row,value in zip(data[:8],v[:8],strict=True):
            require(value==aci_code(row,alpha),'Archived ACI quantile')
            cases+=1
        require(np.array_equal(v>x,(data>x).sum(axis=1)>=k),'ACI event count')
        h+=np.count_nonzero(v>x)
    return dict(buffer_length=m,alpha=str(alpha),rank=rank,K=k,threshold=x,archived_checks=cases,simulation=probability_check(int(h),20*CHUNK,pr))


def dependence_check(rng):
    n=10
    weights=.9**np.arange(n)
    levels=np.array([1.5,2.,2.5,3.])
    hits=np.zeros(len(levels),dtype=int)
    draws=400_000
    correlation=.6
    checked=0
    for _ in range(draws//CHUNK):
        data=np.abs(math.sqrt(correlation)*rng.normal(size=(CHUNK,1))+
                    math.sqrt(1-correlation)*rng.normal(size=(CHUNK,n)))
        quant=vector_quantile(data,weights,P)
        code_check(data[:10],weights,P,quant[:10]);checked+=10
        for i,x in enumerate(levels):
            above=(data>x)@weights
            require(np.array_equal(quant>x,above>=float(1-P)*weights.sum()),'Dependent event mass')
            hits[i]+=np.count_nonzero(quant>x)
    rows=[]
    for x,h in zip(levels,hits,strict=True):
        upper=fixture_erfc(x/math.sqrt(2))/float(1-P)
        require(h/draws<=upper,'Common-marginal upper bound')
        rows.append(dict(x=float(x),count=int(h),empirical=float(h/draws),upper=upper))
    # An exact finite joint law. Each pair has mass 1/(4*C(10,2)); the empty set has mass 3/4.
    states=[((),F(3,4))]+[(group,F(1,4*math.comb(n,2))) for group in combinations(range(n),2)]
    marg=[F(0)]*n
    pr=F(0)
    for group,prob in states:
        v=[2 if i in group else 0 for i in range(n)]
        pr+=prob*(float(archived_select(v,[1]*n,P)[1])>1)
        for i in group: marg[i]+=prob
    require(set(marg)=={F(1,20)} and pr==F(1,4),'Sharp uniform construction')
    mixed_weights=(2,5,1,3)
    law=[((0,0,0,0),F(9,20)),((1,0,0,0),F(1,4)),((0,1,0,1),F(1,10)),((1,0,1,0),F(1,5))]
    mixed_marg=[sum(v*event[i] for event,v in law) for i in range(len(mixed_weights))]
    mixed_event=sum(v*int(archived_select(event,mixed_weights,P)[1]>0) for event,v in law)
    mixed_bound=sum(w*x for w,x in zip(mixed_weights,mixed_marg))/((1-P)*sum(mixed_weights))
    require(len(set(mixed_marg))>1 and mixed_event<=mixed_bound,'Distinct marginal tails')
    return dict(heterogeneous_marginal_fixture={'event':str(mixed_event),'bound':str(mixed_bound)},draws=draws,window=n,age_decay=.9,latent_normal_correlation=correlation,thresholds=rows,
                archived_checks=checked,exact_sharp_probability=str(pr),each_marginal=str(marg[0]))


def check_frequency(rng):
    n=8
    weights=.85**np.arange(n)
    draws=400_000
    stream=1+rng.pareto(float(PARETO_INDEX),draws+n-1)
    windows=np.lib.stride_tricks.sliding_window_view(stream,n)[:,::-1]
    exceed=[]
    for start in range(0,draws,CHUNK):
        block=windows[start:start+CHUNK]
        q=vector_quantile(block,weights,P)
        code_check(block[:4],weights,P,q[:4])
        exceed.append(q>4)
    hits=np.concatenate(exceed)
    pr=float(tail(counts_by_size([F(17,20)**j for j in range(n)],P),F(1,8)))
    classes=[probability_check(int(hits[j::n].sum()),len(hits[j::n]),pr) for j in range(n)]
    require(sum(z['exceedances'] for z in classes)==int(hits.sum()),'Disjoint-window decomposition')
    return dict(length=draws,x=4,probability=pr,empirical=float(hits.mean()),residue_classes=classes,
                interpretation='Finite synthetic check of the disjoint-window construction; convergence is proved in the article.')


def check_shift(rng):
    tests=equalities=strict=0
    for n in range(1,12):
        for _ in range(28):
            random=[int(w) for w in rng.integers(1,30,n)]
            p=F(3,4)
            for weights in (random,sorted(random,reverse=True)):
                counts=counts_by_size(weights,p)
                k=next(j for j,c in enumerate(counts) if c)
                t=prefix_cross(weights,p)
                for j in range(n+1):
                    values=[12]*j+[1]*(n-j)
                    require((archived_select(values,weights,p)[1]==12)==(j>=t),'Sequential shift')
                require(k<=t,'Unrestricted replacement vs prefix')
                if weights==sorted(weights,reverse=True):
                    require(k==t,'Monotone profile')
                    equalities+=1
                strict+=int(k<t)
                tests+=1
    require(strict>0,'Strict example expected')
    # The two trackers share newest-first positions but use different suffixes.
    # A nonmonotone profile permits a one-position replacement, while the sum
    # first includes a shifted score after two consecutive admissions.
    aggregate_profiles=[([1,1,8],F(2,5)),([1,1,1,1,1],F(3,5))]
    level=F(3,4)
    def aggregate_exceeds(values):
        return sum(float(coef)*archived_select(values[:len(weights)],weights,level)[1]
                   for weights,coef in aggregate_profiles)>0
    pool=max(len(w) for w,_ in aggregate_profiles)
    exhaustive=min(sum(event) for event in product((0,1),repeat=pool) if aggregate_exceeds(event))
    first=min(j for j in range(pool+1) if aggregate_exceeds([1]*j+[0]*(pool-j)))
    require((exhaustive,first)==(1,2),'Aggregate replacement count and first response')
    return dict(aggregate_fixture={'count':exhaustive,'time':first},profiles=tests,monotone_equalities=equalities,strict_inequalities=strict,
                fixtures=check_shift_assumption(),mismatches=0)


def run(out):
    seeds=np.random.SeedSequence(SEED).spawn(6)
    generators=[np.random.default_rng(s) for s in seeds]
    exact=analytic_tails()
    result={'pareto_fixture':{'tail_index':str(PARETO_INDEX),'threshold':PARETO_THRESHOLD,
                             'study_level':str(P),'window':len(exact[0]['counts'])-1},
            'seed':SEED,'sampling_tolerance_sigma':Z_LIMIT,'1a':check_mass(generators[0]),'1b':exact,
            '1c_aggregate':simulate_tails_and_aggregate(generators[1],exact),'1c_aci':aci_check(generators[2]),
            '1d':dependence_check(generators[3]),'1e':check_frequency(generators[4]),'1f':check_shift(generators[5])}
    mismatches=[]
    for row in exact:
        for case in [row['probability_at_10'],*row['ratio_checks']]:
            if not case['matches_expected_precision']:
                mismatches.append(dict(decay=row['decay'],**case))
    result['requested_benchmark_discrepancies']=mismatches
    result['status']='scientific checks passed'
    out.parent.mkdir(parents=True,exist_ok=True)
    out.write_text(json.dumps(result,indent=2,ensure_ascii=False)+'\n',encoding='utf-8')
    print('Synthetic checks passed. Differences at requested precision:',len(mismatches))
    return result


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,required=True)
    run(parser.parse_args().output)
