"""Initial-profile probabilities, moment cutoffs and the scope of the saved German trace."""
import argparse
import csv
from decimal import Decimal, localcontext
from fractions import Fraction
import gzip
from itertools import product
import json
import math
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'proof-tests/code'))
from population import conditional
import settings as cfg

def read(path):
    with path.open(encoding='utf-8',newline='') as handle:
        return list(csv.DictReader(handle))

def write(path, value):
    path.write_text(json.dumps(value,indent=2,ensure_ascii=False)+'\n',encoding='utf-8')

def build(results):
    old={int(r['k']):r for r in read(results/'front-table.csv')}
    with localcontext() as ctx:
        ctx.prec=80
        cumulative=[]
        single=[]
        for k in (1,2):
            per=sum(conditional(n,k)[0] for n in range(cfg.WMIN,cfg.CAP+1))/(cfg.CAP-cfg.WMIN+1)
            value=1-(1-per)**cfg.TOP
            assert per==Decimal(old[k]['expected_tracker_share'])
            assert value==Decimal(old[k]['probability_any_five'])
            cumulative.append(value)
            single.append(per)
        probabilities=(cumulative[0],cumulative[1]-cumulative[0],1-cumulative[1])
        assert all(x>0 for x in probabilities) and sum(probabilities)==1
        given=[Decimal('.0239'),Decimal('.9433')]
        comparisons=[dict(expected=str(g),computed=str(x),difference=str(x-g),
                          matches_expected_precision=x.quantize(g)==g)
                     for x,g in zip(probabilities[:2],given)]
        assert all(r['matches_expected_precision'] for r in comparisons)
        min_aci=math.floor(Fraction(cfg.A0)*(cfg.BUFFER-1))+1
        assert min_aci==int(old[1]['aci_extremes'])==20
        data=dict(cdf=[str(x) for x in cumulative],per_tracker=[str(x) for x in single],
                  probabilities=[str(x) for x in probabilities],cutoffs=[1,2,3],
                  aci_count=min_aci,comparisons=comparisons,unconditional_pace_count=1,
                  profile_draws=cfg.TOP,quadrature='Analytic uniform-window average; monotone-root bisection with 80-digit arithmetic, 220 iterations.')
    # Exact finite-profile mixture checks the new averaging argument. At each member
    # profile independently draw count one or two with probabilities 1/4 and 3/4.
    q=Fraction(1,4)
    draws=list(product((1,2),repeat=cfg.TOP))
    masses=[math.prod(q if z==1 else 1-q for z in x) for x in draws]
    assert sum(masses)==1
    assert sum(v for v,x in zip(masses,draws) if min(x)==1)==1-(1-q)**cfg.TOP
    assert sum(v for v,x in zip(masses,draws) if min(x)==2)==(1-q)**cfg.TOP
    # Single-slot mixture: n=3 with Bernoulli exceedances. At p=1/2,
    # weights (3,1,1) select the newest entry, uniform weights select the median.
    from weight_theory import archived_select
    for u in (Fraction(1,3),Fraction(1,10),Fraction(1,1000)):
        exact=Fraction(0)
        for profile,prob in (((3,1,1),q),((1,1,1),1-q)):
            for pattern in product((0,1),repeat=3):
                hits=sum(pattern)
                hit=archived_select(pattern,profile,Fraction(1,2))[1]>0
                exact+=prob*u**hits*(1-u)**(3-hits)*int(hit)
        assert exact==q*u+(1-q)*(3*u*u-2*u**3) and q*u<=exact<=3*u
    data['independent_profile_fixture']='Exact iid profile enumeration and archived-quantile Bernoulli mixture passed.'
    # Pritsker's published geometric VaR example. Compute the last selected age
    # under a separated singleton, and check every age with the archived kernel.
    example=json.loads((ROOT/'reference/historical-simulation-example.json').read_text())
    n=example['window']
    tail=Fraction(example['upper_tail'])
    ages=[]
    for decay in map(Fraction,example['decays']):
        weights=[decay**age for age in range(n)]
        qualifying=[age for age,w in enumerate(weights) if w>=tail*sum(weights)]
        selected=[]
        flo=[float(w) for w in weights]
        for age in range(n):
            scores=[0]*n
            scores[age]=1
            if archived_select(scores,flo,1-tail)[1]==1:
                selected.append(age)
        assert selected==qualifying==list(range(qualifying[-1]+1))
        ages.append(qualifying[-1])
    data['historical_simulation']=dict(**example,last_selected_ages=ages)
    write(results/'initial-moment-regimes.json',data)
    gaps=read(results/'release-order-coverage.csv')
    uncertain=[r for r in gaps if int(r['possible_additional_issue_times'])>0]
    with gzip.open(results/'german-native-selected.csv.gz','rt',encoding='utf-8',newline='') as handle:
        slots=above=0
        for row in csv.DictReader(handle):
            slots+=1
            above+=int(row['extreme'].lower()=='true')
    archived=json.loads((results/'study-summary.json').read_text())
    assert (above,slots)==(archived['extreme_slots'],archived['slots']) and uncertain
    write(results/'native-admission-audit.json',dict(scope='Post hoc; supplied saved German native outputs.',
          selected_slots=slots,selected_above=above,selected_fraction_exact=str(Fraction(above,slots)),
          run_day_records_with_uncertain_issue_times=len(uncertain),example=uncertain[0],
          admitted_score_denominator=None,admitted_above_threshold=None,
          decision='Omitted. Selected-slot rows repeat or omit admissions; the release-order audit leaves possible additional issues. No complete all-admissions table with source target, center and native issuance scale is included. A full admission rate and an empirical f/q comparison are unidentified from these returns.'))
    return data

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--results',type=Path,required=True)
    print(json.dumps(build(parser.parse_args().results),indent=2))
