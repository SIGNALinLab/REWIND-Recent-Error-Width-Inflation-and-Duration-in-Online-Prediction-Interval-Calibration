"""Check the probability assumptions on synthetic inputs and the peak attribution on saved outputs."""
from collections import defaultdict
from datetime import datetime, timezone
from fractions import Fraction
from itertools import product
import json
import math
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'code'))
from weight_theory import archived_select, cfg


def median_event(bits):
    # This executes the archived tracker statements on a synthetic vector.
    _, chosen = archived_select(bits, (1, 1, 1), Fraction(1, 2))
    return bool(chosen > 0)


def probability_examples():
    """The independent and perfectly dependent triples have identical age marginals."""
    u = Fraction(1, 4)
    independent = sum(u**sum(bits) * (1-u)**(3-sum(bits))
                      for bits in product((0, 1), repeat=3) if median_event(bits))
    common = sum(prob for bit, prob in ((0, 1-u), (1, u)) if median_event((bit,)*3))
    assert independent == 3*u*u-2*u**3 == Fraction(5, 32)
    assert common == u and common != independent

    # For this median, u^2 <= 3u^2-2u^3 <= 3u^2. For x >= 1 let
    # u(x)=1/[x(1+log x)^d]. At the boundary s=2=aK, set x=exp(v).
    # The criterion up to x=exp(L) is integral_0^L (1+v)^(-2d) dv.
    # For d=0 the integral is L. For d=1 it is L/(1+L).
    checks = []
    for upper in (1, 4, 16, 64):
        L = Fraction(upper)
        with_slow_factor = 1 - 1/(1+L)
        assert with_slow_factor == L/(1+L) and 0 < with_slow_factor < 1
        checks.append({'log_cutoff':upper, 'pure_power_integral':str(L),
                       'with_log_factor_integral':str(with_slow_factor)})
    return {'binomial_equal_weights':{'marginal':str(u), 'iid_probability':str(independent),
                                      'perfect_dependence_probability':str(common)},
            'moment_boundary':{'count':2,'tail_index':1,'moment_order':2,
                               'pure_power_limit':'infinite','with_log_factor_limit':'1',
                               'truncated_integrals':checks}}


def peak_attribution():
    data = json.loads((ROOT/'reference/focal-event.json').read_text(encoding='utf-8'))
    summary = json.loads((ROOT/'results/study-summary.json').read_text(encoding='utf-8'))
    row = max(data['results'], key=lambda r:r['reproduced_width_kw'])
    contributions = defaultdict(list)
    for slot in row['member_sources']:
        contributions[slot['source_issue_utc']].append(slot['width_contribution_kw'])
    totals = {issue:math.fsum(values) for issue,values in contributions.items()}
    assert all(v > 0 for v in totals.values())
    total = math.fsum(totals.values())
    assert math.isclose(total, row['reproduced_width_kw'], rel_tol=1e-13, abs_tol=1e-8)
    source = max(totals,key=totals.get)
    sec, ns = divmod(summary['peak_source_a'], 10**9)
    assert ns == 0 and source == datetime.fromtimestamp(sec, timezone.utc).isoformat()
    assert len(totals) > 1 and totals[source] > total/2
    return {'members':len(row['member_sources']), 'distinct_source_issues':len(totals),
            'seed':row['seed'], 'saved_width_kw':row['reproduced_width_kw'],
            'contribution_sum_kw':total, 'contributions_by_source_kw':dict(sorted(totals.items())),
            'largest_contribution_fraction':totals[source]/total}


def initial_count_probabilities():
    """Enclose each continuous initial probability using integer geometry on a fixed grid."""
    denominator = 10**12
    rho_min = Fraction(cfg.RLO)
    first = int(rho_min*denominator)
    last = denominator
    assert Fraction(first, denominator) == rho_min and cfg.RHI == 1
    q = 1 - Fraction(cfg.P)
    windows = range(cfg.WMIN, cfg.CAP+1)

    def qualifies(point, window, k):
        if point == last:
            return Fraction(k, window) >= q
        # For rho=point/denominator, compare 1-rho^k and q*(1-rho^n)
        # after multiplying through by the positive grid denominator^n.
        block = (denominator**k-point**k)*denominator**(window-k)
        whole = denominator**window-point**window
        return block*q.denominator >= whole*q.numerator

    def initial_cdf(k):
        lower_steps = upper_steps = 0
        for window in windows:
            if qualifies(last, window, k):
                low = high = last
            elif not qualifies(first, window, k):
                low = high = first
            else:
                low, high = first, last
                while high-low > 1:
                    midpoint = (high+low)//2
                    if qualifies(midpoint, window, k):
                        low = midpoint
                    else:
                        high = midpoint
            lower_steps += low-first
            upper_steps += high-first
        norm = (last-first)*len(windows)
        return tuple(1-(1-Fraction(steps, norm))**cfg.TOP for steps in (lower_steps,upper_steps))

    lo1, hi1 = initial_cdf(1)
    lo2, hi2 = initial_cdf(2)
    bounds = [(lo1, hi1), (lo2-hi1, hi2-lo1), (1-hi2, 1-lo2)]
    saved = json.loads((ROOT/'results/initial-moment-regimes.json').read_text())['probabilities']
    rows = []
    for value, (lo,hi) in zip(saved, bounds, strict=True):
        assert lo <= Fraction(value) <= hi
        assert round(lo*10**8) == round(hi*10**8) == round(Fraction(value)*10**8)
        rows.append({'lower_exact':str(lo), 'upper_exact':str(hi),
                     'agree_to_eight_decimal_places':True})
    return rows


def run():
    return {**probability_examples(), 'german_peak':peak_attribution(),
            'initial_count_probability_enclosures':initial_count_probabilities()}


if __name__ == '__main__':
    print(json.dumps(run(),indent=2))
