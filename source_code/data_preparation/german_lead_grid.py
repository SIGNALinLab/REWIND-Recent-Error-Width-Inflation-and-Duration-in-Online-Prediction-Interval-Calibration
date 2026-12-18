"""Pre-specified E33 issue/release replay and station-level comparison."""
import math
import numpy as np
import pandas as pd

from pace_tracker import SEEDS, pace_intervals
from german_observation_clock import STEP, masks, ns

DAY = 144 * STEP
LEADS = (3, 6)
ENGINES = ('chronos2', 'timesfm3')


def build_case(t, values, event, availability):
    """Create only historically observable inputs. Filter target eligibility at scoring."""
    start, end = map(ns, event['training'])
    lo, hi = map(ns, next(iter(event['windows'].values())))
    past, good, bundled = availability
    train = np.flatnonzero((t - 11*STEP >= start) & (t + 6*STEP < end) & bundled)
    chosen = np.flatnonzero((t >= lo) & (t > end) & (t + 6*STEP < hi) & good)
    count = dict(common_30_60_origins=len(chosen), training_bundle_origins=len(train))
    if len(train) < 1024 or len(chosen) < 24:
        return count, None
    train = train[-512:]
    # A civil day's forecasts always have the same previous-midnight initialization.
    first = (lo // DAY - 1) * DAY
    replay = np.flatnonzero((t >= first) & (t > end) & (t < hi) & past)
    ids = np.r_[train, replay]
    if not np.all(np.diff(ids) > 0):
        raise ValueError('Overlapping reference and replay')
    x = values[ids[:, None] + np.arange(-11, 1)]
    if not np.isfinite(x).all():
        raise ValueError('Nonfinite past observations')
    y = np.full((len(ids), 2), np.nan)
    for h, lead in enumerate(LEADS):
        requested = t[ids] + lead * STEP
        j = np.minimum(np.searchsorted(t, requested), len(t)-1)
        hit = (t[j] == requested) & np.isfinite(values[j, 0])
        y[hit, h] = values[j[hit], 0]
    chosen = np.isin(ids, chosen)
    if not np.isfinite(y[:512]).all() or not np.isfinite(y[chosen]).all():
        raise ValueError('Historical/evaluation target mismatch')
    return count, dict(t=t[ids], x=x.astype('float32'), y=y, chosen=chosen,
                       current=values[ids, 0])


def scores(t, y, chosen, current, forecast, station, cid, window, engine, check):
    nt = 512
    if forecast.shape != (len(t), 2, 3) or not np.isfinite(forecast).all():
        raise ValueError('Prediction shape or value mismatch')
    if np.any(np.diff(t) <= 0) or chosen[:nt].any() or t[nt-1]+6*STEP >= t[nt]:
        raise ValueError('Issue and historical-target ordering mismatch')
    scale_kw = max(1., float(np.mean(np.abs(y[:nt]))))
    sorted_bounds = np.sort(forecast[..., [0, 2]], axis=-1).astype(float)
    hist = sorted_bounds[:nt]
    expansion = max(0., float(np.quantile(np.maximum(hist[..., 0]-y[:nt], y[:nt]-hist[..., 1]), .8)))
    frames = []
    for day in np.unique(t[chosen] // DAY):
        use = np.flatnonzero((t >= (day-1)*DAY) & (t < (day+1)*DAY) & (np.arange(len(t)) >= nt))
        score_mask = chosen[use] & (t[use] // DAY == day)
        for j, lead in enumerate(LEADS):
            check()
            raw = sorted_bounds[use, j]
            cal = hist[:, j]
            center = forecast[use, j, 1].astype(float)
            half = (cal[:, 1]-cal[:, 0]) / 2
            floor = max(1e-8, .001*float(np.median(half)))
            hres = np.abs(y[:nt, j]-forecast[:nt, j, 1]) / np.maximum(half, floor)
            spread = np.maximum((raw[:, 1]-raw[:, 0])/2, floor)
            base_err = y[:nt, j] - current[:nt]
            methods = [('raw', 0, raw), ('frison', 0, raw+[-expansion, expansion]),
                       ('persistence', 0, current[use, None] + np.quantile(base_err, [.1, .9]))]
            for seed in SEEDS:
                bounds = pace_intervals(t[use], lead*STEP, center, spread, y[use, j], hres, seed, check)
                methods.append(('pace', seed, bounds))
            rows = use[score_mask]
            for method, seed, bounds in methods:
                a, b = bounds[score_mask].T
                target = y[rows, j]
                loss = b-a + 10*(np.maximum(a-target, 0)+np.maximum(target-b, 0))
                if not np.isfinite(loss).all() or np.any(a>b):
                    raise ValueError('Invalid scored interval')
                frames.append(pd.DataFrame(dict(station=station, case_id=cid, window=window,
                    engine=engine, lead_min=lead*10, method=method, seed=seed, issue_ns=t[rows],
                    observed_kw=target, lower_kw=a, upper_kw=b, historical_scale_kw=scale_kw,
                    interval_score_kw=loss, normalized_score=loss/scale_kw, width_kw=b-a,
                    covered=((a<=target)&(target<=b)).astype(float))))
    return pd.concat(frames, ignore_index=True)


def summarize(frame):
    dims = ['window','station','case_id','engine','lead_min','method']
    metrics = ['normalized_score','interval_score_kw','width_kw','covered']
    if frame.empty: return {}, dict(eligible_pre_service_stations=0, status='descriptive_only')
    # Average metrics across stochastic seeds before assigning weights to origins.
    orig = frame.groupby(dims+['issue_ns'],as_index=False)[metrics].mean()
    case = orig.groupby(dims,as_index=False)[metrics].mean()
    station = case.groupby([k for k in dims if k!='case_id'],as_index=False)[metrics].mean()
    group = ['window','engine','lead_min','method']
    equal = station.groupby(group,as_index=False)[metrics].mean()
    pooled = orig.groupby(group,as_index=False)[metrics].mean()
    tables = dict(case=case,station=station,station_balanced=equal,origin_pooled=pooled)
    fault = station[station.window=='pre_service']
    if fault.empty: return tables, dict(eligible_pre_service_stations=0,status='descriptive_only')
    p = fault.groupby(['station','method']).normalized_score.mean().unstack()
    diff = p.pace - p.frison
    positives, negatives = int((diff>0).sum()), int((diff<0).sum())
    tables['primary_paired_stations'] = pd.DataFrame(dict(station=p.index,pace=p.pace.values,
        frison=p.frison.values,pace_minus_frison=diff.values))
    order=np.sort(diff.to_numpy())
    total=len(order)
    ranks=[k for k in range(1,(total+1)//2+1)
           if 2*sum(math.comb(total,i) for i in range(k))/2**total<=.05]
    median_ci=None if not ranks else [float(order[ranks[-1]-1]),float(order[-ranks[-1]])]
    n = positives+negatives
    pvalue = min(1., 2*sum(math.comb(n,k) for k in range(min(positives,negatives)+1)) / 2**n)
    winner = 'pace' if p.pace.mean()<p.frison.mean() else 'frison'
    other = 'frison' if winner=='pace' else 'pace'
    df = equal.query("window=='pre_service'")
    cells = df.pivot(index=['engine','lead_min'],columns='method',values='normalized_score')
    denom = float(p[other].mean())
    gain = float(1-p[winner].mean()/denom) if denom>0 else None
    floor_cov = float(df[df.method==winner].covered.min())
    consistent = bool((cells[winner]<cells[other]).all())
    aligned = negatives>positives if winner=='pace' else positives>negatives
    ok = aligned and len(p)>=8 and pvalue<=.05 and gain is not None and gain>=.05 and consistent and floor_cov>=.78
    return tables, dict(status='meets_frozen_comparison' if ok else 'descriptive_only',
        eligible_pre_service_stations=len(p),comparison='PACE versus Frison transfers',
        lower_mean_score=winner if diff.mean()!=0 else 'tie',pace_lower_stations=negatives,
        median_paired_pace_minus_frison=float(np.median(order)),median_paired_95pct_order_stat_interval=median_ci,
        frison_lower_stations=positives,tied_stations=len(p)-n,two_sided_exact_sign_p=pvalue,
        relative_gain=gain,majority_favors_lower_mean_score=aligned,all_four_cells_same_direction=consistent,
        lowest_cell_coverage_lower_score_method=floor_cov)
