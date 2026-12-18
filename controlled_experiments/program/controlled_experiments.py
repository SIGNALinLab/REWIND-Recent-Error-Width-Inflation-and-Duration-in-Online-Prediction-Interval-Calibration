"""Controlled experiments with complete state records for the REWIND study.

The settings in this file are frozen by controlled_experiments_plan.md and its fingerprint.
The program uses the study's own PACE and ACI routines, unmodified, to issue the intervals.
Line-for-line copies of those routines that also record their internal state are run on the
same inputs and must return identical intervals.

Run through ce_run_once.py. Direct use:  python controlled_experiments.py --code DIR --out DIR --mode frozen|pilot
"""
import argparse
import csv
import gzip
import hashlib
import io
import json
import math
import sys
import time
from collections import deque
from fractions import Fraction
from pathlib import Path

if "--libs" in sys.argv:                       # isolated interpreter: the numerical library is named explicitly
    sys.path.append(sys.argv[sys.argv.index("--libs") + 1])
import numpy as np

# ---------------------------------------------------------------- frozen settings (see the plan)
FROZEN = dict(census_seeds=100_000, census_seed0=4_000_000, streams=2_000, pace_seed0=5_000_000,
              entropy=20261217, label="frozen")
PILOT = dict(census_seeds=20_000, census_seed0=9_000_000, streams=60, pace_seed0=9_500_000,
             entropy=777, label="pilot")
HISTORY = 150            # historical scores before the first issue (fills every window)
BURN = 600               # issues before the earliest intervention
POST = 64                # issues from the intervention issue onward
LEVEL = 1.0e6            # injected score, and scale of the shifted regime
BLOCKS = (1, 2, 3)       # sizes of the injected block
LAWS = ("half_normal", "pareto2")
MAX_OFFSET = 40
CHECKPOINTS = (0, 15, 30, 60, 120, 240, 480)   # issues of the control arm at which the profile is also recorded
SIZE, CAP, TARGET, TOP = 30, 150, 0.8, 5
Q = 1.0 - TARGET         # exact in binary arithmetic
BUFFER, GAMMA, ALPHA_STAR = 100, 0.005, 0.2
BOUNDARY = 1e-9          # relative margin below which a mass comparison is called a boundary case
Z_LIMIT = 3.2905267314919255   # two-sided 0.001 normal quantile


# ---------------------------------------------------------------- recording copies of the study routines
def pace_recorded(t, lead, center, scale, y, hres, seed, tag, first, keep=()):
    """Copy of pace_tracker.pace_intervals. Statements that only record are marked '# rec'."""
    generator = np.random.default_rng(seed)
    size, cap, target = 30, 150, .8
    window = generator.integers(10,cap+1,size=size)
    decay = generator.uniform(.8,1.,size)
    factor = generator.uniform(.5,1.8,size)
    ages = np.arange(cap)
    count = np.minimum(window,len(hres))
    fitness = np.full(size,target)
    lineage = np.zeros(size, np.int32)
    weights = decay[:,None] ** ages
    eps = .001
    corr = 1.
    recent = deque(maxlen=80)
    member_at_issue = np.empty((len(t),size))
    lineage_at_issue = np.empty((len(t),size),np.int32)
    out = np.empty(len(t))
    ids = np.flatnonzero(np.isfinite(y))
    cut = np.searchsorted(t[ids]+lead,t,side='left')
    z = np.abs(y-center)/scale
    history = np.r_[hres, z[ids]]
    tagged = np.r_[np.zeros(len(hres),bool), tag[ids]]                                   # rec
    records = []                                                                         # rec
    profiles = {}                                                                        # rec
    start, cursor = len(hres), 0
    for i, end in enumerate(cut):
        while cursor < end:
            j = ids[cursor]
            survived = lineage_at_issue[j] == lineage
            hit = z[j] <= member_at_issue[j]
            fitness[survived] += .07*(hit[survived]-fitness[survived])
            count = np.minimum(count+1,window)
            recent.append(bool(z[j]<=out[j]))
            if len(recent)==recent.maxlen:
                cov = sum(recent)/len(recent)
                if cov < .78:
                    corr = min(1.25,corr*1.01)
                elif cov > .83:
                    corr = max(.85,corr/1.01)
            cursor += 1
            if cursor%15==0:
                order = np.argsort(np.abs(fitness-target),kind='stable')
                parents, kids = order[:10], order[-10:]
                window[kids] = np.rint(window[parents]+generator.normal(0,12,10)).clip(10,150).astype(int)
                decay[kids] = np.clip(decay[parents]+generator.normal(0,.02,10),.8,1.)
                factor[kids] = np.clip(factor[parents]+generator.normal(0,.12,10),.5,1.8)
                fitness[kids] = target+.9*(fitness[parents]-target)
                count[kids] = np.minimum(count[parents],window[kids])
                lineage[kids] += 1
                weights[kids] = decay[kids,None]**ages
        stop = start+cursor
        samples = history[max(0,stop-cap):stop][::-1]
        order = np.argsort(samples,kind='stable')
        ordered_weights = weights[:,order]*(order[None,:]<count[:,None])
        cumulative = np.cumsum(ordered_weights,axis=1)
        crossings = cumulative > target*cumulative[:,-1,None]
        chosen = order[np.argmax(crossings,axis=1)]                                      # rec
        member = factor*samples[order[np.argmax(crossings,axis=1)]]
        top = np.argsort(np.abs(fitness-target),kind='stable')[:5]
        mix = 1/(np.abs(fitness[top]-target)+eps)
        out[i] = corr*np.average(member[top],weights=mix)
        member_at_issue[i] = member
        lineage_at_issue[i] = lineage
        if i in keep:                                                                    # rec
            profiles[i] = dict(count=count.copy(), weights=weights.copy(), top=top.copy())  # rec
        if i >= first:                                                                   # rec
            records.append(dict(issue=i, count=count.copy(), decay=decay.copy(), weights=weights.copy(),
                                chosen=chosen.copy(), top=top.copy(), factor=factor.copy(), mix=mix.copy(),
                                corr=corr, samples=samples.copy(),
                                mark=tagged[max(0,stop-cap):stop][::-1].copy()))
    return np.stack((center-out*scale,center+out*scale),axis=-1), records, profiles


def aci_recorded(t, lead, c, s, y, hres):
    """Copy of german_matched_calibrators.aci that also returns the radius and the level at each issue."""
    z=np.abs(y-c)/s
    scores=deque(hres[-100:],maxlen=100)
    alpha=.2
    rad=np.empty(len(t))
    levels=np.empty(len(t))                                                              # rec
    sizes=np.empty(len(t),int)                                                           # rec
    seen=0
    for i,now in enumerate(t):
        while seen<i and t[seen]+lead<now:
            if np.isfinite(y[seen]):
                miss=float(z[seen]>rad[seen])
                alpha+=.005*(.2-miss)
                scores.append(z[seen])
            seen+=1
        levels[i]=alpha                                                                  # rec
        sizes[i]=len(scores)                                                             # rec
        if alpha<=0:
            rad[i]=np.inf
        elif alpha>=1:
            rad[i]=-np.inf
        else:
            rad[i]=np.quantile(scores,1-alpha,method='higher')
    return np.column_stack((c-s*rad,c+s*rad)), rad, levels, sizes


# ---------------------------------------------------------------- theory computed from a recorded profile
def breakdown_counts(weights, count):
    """K for every tracker: the least r whose newest-r weight reaches Q times the active weight."""
    active = np.arange(weights.shape[1])[None, :] < count[:, None]
    cs = np.cumsum(weights * active, axis=1)
    total = cs[np.arange(len(count)), count - 1]
    return np.argmax(cs >= Q * total[:, None], axis=1) + 1


def last_selected_age(weights, count, k):
    """Largest age b of the newest member at which a block of k neighbours, intact or partly
    evicted from the active window, still qualifies (-1: never). Corollary 3 with partial eviction."""
    result = np.full(len(count), -1)
    for row in range(len(count)):
        n = int(count[row])
        cs = np.concatenate(([0.0], np.cumsum(weights[row, :n])))
        b = np.arange(n)
        block = cs[np.minimum(b + k, n)] - cs[b]
        ok = np.flatnonzero(block >= Q * cs[n])
        if len(ok):
            result[row] = int(ok[-1])
    return result


def mass_prediction(rec):
    """Theorem 1 for every tracker at one issue: (predicted, observed, boundary).

    The comparison of the group weight with Q times the active weight is made in double precision.
    When the two differ by less than BOUNDARY (relative), the case is a boundary case and the
    prediction is recomputed in exact rational arithmetic on the stored binary weights."""
    cap = rec["weights"].shape[1]
    mark = np.zeros(cap, bool)
    mark[:len(rec["mark"])] = rec["mark"]
    active = np.arange(cap)[None, :] < rec["count"][:, None]
    group = (rec["weights"] * (active & mark[None, :])).sum(axis=1)
    total = (rec["weights"] * active).sum(axis=1)
    margin = group / total - Q
    predicted = margin >= 0
    near = np.abs(margin) < BOUNDARY
    for row in np.flatnonzero(near):
        n = int(rec["count"][row])
        exact = [Fraction(float(w)) for w in rec["weights"][row, :n]]
        inside = sum((w for a, w in enumerate(exact) if mark[a]), Fraction(0))
        predicted[row] = inside >= (1 - Fraction(TARGET)) * sum(exact, Fraction(0))
    return predicted, mark[rec["chosen"]], near


def separated(rec):
    mark = rec["mark"]
    if not mark.any() or mark.all():
        return True
    return bool(rec["samples"][mark].min() > rec["samples"][~mark].max())


# ---------------------------------------------------------------- streams
def scores(law, generator, n):
    if law == "half_normal":
        return np.abs(generator.standard_normal(n))
    if law == "pareto2":                      # survival x**-2 for x >= 1; only a square root is used
        return 1.0 / np.sqrt(1.0 - generator.random(n))
    raise ValueError(law)


def stream(cfg, law, s):
    generator = np.random.default_rng(np.random.SeedSequence([cfg["entropy"], LAWS.index(law), s]))
    hres = scores(law, generator, HISTORY)
    tau = BURN + s % 15
    base = scores(law, generator, tau + POST)
    return hres, base, tau


def run_pair(study, hres, y, seed, tag, first, keep=()):
    """Issue PACE and ACI intervals with the study routines and with the recording copies."""
    n = len(y)
    t = np.arange(n, dtype=np.float64)
    zero, one = np.zeros(n), np.ones(n)
    pace_ref = study["pace"](t, 0.5, zero, one, y, hres, seed)
    pace_new, records, profiles = pace_recorded(t, 0.5, zero, one, y, hres, seed, tag, first, keep)
    aci_ref = study["aci"](t, 0.5, zero, one, y, hres)
    aci_new, rad, levels, sizes = aci_recorded(t, 0.5, zero, one, y, hres)
    same = bool(np.array_equal(pace_ref, pace_new)) and bool(np.array_equal(aci_ref, aci_new))
    return dict(same=same, pace=pace_new[:, 1], aci=rad, levels=levels, sizes=sizes, records=records,
                profiles=profiles)


# ---------------------------------------------------------------- experiment 1: initial profiles
def census(cfg, reference):
    affected = np.zeros(3)
    any_five = np.zeros(3)
    ages = np.arange(CAP)
    for j in range(cfg["census_seeds"]):
        generator = np.random.default_rng(cfg["census_seed0"] + j)
        window = generator.integers(10, CAP + 1, size=SIZE)
        decay = generator.uniform(.8, 1., SIZE)
        counts = breakdown_counts(decay[:, None] ** ages, window)
        for a, k in enumerate(BLOCKS):
            affected[a] += int((counts <= k).sum())
            any_five[a] += int((counts[:TOP] <= k).any())
    rows = []
    for a, k in enumerate(BLOCKS):
        for name, hits, trials, expected in (("tracker_share", affected[a], cfg["census_seeds"] * SIZE,
                                               float(reference[k]["expected_tracker_share"])),
                                              ("any_of_first_five", any_five[a], cfg["census_seeds"],
                                               float(reference[k]["probability_any_five"]))):
            observed = hits / trials
            se = math.sqrt(expected * (1 - expected) / trials)
            zscore = (observed - expected) / se
            rows.append(dict(block=k, quantity=name, trials=int(trials), hits=int(hits), observed=observed,
                             printed=expected, standard_error=se, z=zscore, consistent=bool(abs(zscore) <= Z_LIMIT)))
    return rows


# ---------------------------------------------------------------- experiments 2 and 3
def analyse_stream(cfg, study, law, s):
    hres, base, tau = stream(cfg, law, s)
    seed = cfg["pace_seed0"] + s
    n = len(base)
    result = dict(law=law, stream=s, tau=tau, same=True, separated=True, checks=0, mismatches=0, boundary=0, boundary_differ=0,
                  aci_checks=0, aci_mismatches=0, aci_boundary=0, ceiling_violations=0)
    arms = {}
    for k in (0,) + BLOCKS:
        y = base.copy()
        tag = np.zeros(n, bool)
        y[tau:tau + k] = LEVEL
        tag[tau:tau + k] = True
        arms[k] = run_pair(study, hres, y, seed, tag, tau, CHECKPOINTS if k == 0 else ())
    y = base.copy()
    y[tau:] = LEVEL * (1.0 + base[tau:])
    tag = np.zeros(n, bool)
    tag[tau:] = True
    arms["shift"] = run_pair(study, hres, y, seed, tag, tau)
    result["same"] = all(a["same"] for a in arms.values())

    # state at the last issue before the intervention (identical in every arm)
    state = arms[0]["records"][0]
    assert state["issue"] == tau
    for other in arms.values():
        first = other["records"][0]
        assert np.array_equal(first["count"], state["count"]) and np.array_equal(first["decay"], state["decay"]) \
            and np.array_equal(first["top"], state["top"])
    counts = breakdown_counts(state["weights"], state["count"])
    top = state["top"]
    result["k_star"] = int(counts[top].min())
    result["k_all"] = [int(v) for v in np.bincount(np.minimum(counts, 4), minlength=5)[1:]]      # 1, 2, 3, >=4 of 30
    result["alpha_tau"] = float(arms[0]["levels"][tau])
    result["path"] = {}
    for issue, profile in arms[0]["profiles"].items():
        early = breakdown_counts(profile["weights"], profile["count"])
        result["path"][issue] = (int(early[profile["top"]].min()), int((early <= 1).sum()))
    result["top_decay"] = float(state["decay"][top].mean())
    result["all_decay"] = float(state["decay"].mean())
    result["top_count"] = float(np.median(state["count"][top]))
    result["all_count"] = float(np.median(state["count"]))
    result["corr_tau"] = float(state["corr"])

    # every recorded issue: Theorem 1 for all trackers, separation, ACI rank criterion
    for key, arm in arms.items():
        for rec in arm["records"]:
            if not rec["mark"].any():
                continue
            if not separated(rec):
                result["separated"] = False
            predicted, observed, near = mass_prediction(rec)
            result["checks"] += int((~near).sum())
            result["boundary"] += int(near.sum())
            result["mismatches"] += int(((predicted != observed) & ~near).sum())
            result["boundary_differ"] += int(((predicted != observed) & near).sum())
            i = rec["issue"]
            inside = int(rec["mark"][:arm["sizes"][i]].sum())          # tagged scores in the ACI buffer
            level, m = arm["levels"][i], int(arm["sizes"][i])
            if 0 < level < 1:
                edge = inside - level * (m - 1)
                uses = bool(arm["aci"][i] >= LEVEL)
                if abs(edge) < BOUNDARY:
                    result["aci_boundary"] += 1
                else:
                    result["aci_checks"] += 1
                    result["aci_mismatches"] += int(uses != (edge > 0))

    # experiment 2: injected blocks
    control = arms[0]
    result["blocks"] = {}
    for k in BLOCKS:
        arm = arms[k]
        first_full = tau + k                     # block complete and newest: offset 0
        last_age = last_selected_age(state["weights"], state["count"], k)
        eligible = [int(l) for l in top if counts[l] <= k]
        static_ever = bool(eligible)
        static_last = max((int(last_age[l]) for l in eligible), default=-1)
        ever, observed_last, partial = False, -1, False
        used = np.zeros(MAX_OFFSET + 1, bool)
        number = np.zeros(MAX_OFFSET + 1, int)
        tracker_last = np.full(SIZE, -1)
        for rec in arm["records"]:
            i = rec["issue"]
            if i <= tau:
                continue
            mark = rec["mark"]
            cap_mark = np.zeros(CAP, bool)
            cap_mark[:len(mark)] = mark
            chosen = cap_mark[rec["chosen"]]
            d = i - first_full
            if d >= 0:
                tracker_last[chosen] = np.maximum(tracker_last[chosen], d)
            hits = int(chosen[rec["top"]].sum())
            if hits:
                ever = True
                if d < 0:
                    partial = True
                else:
                    observed_last = max(observed_last, d)
            if 0 <= d <= MAX_OFFSET:
                used[d] = hits > 0
                number[d] = hits
        result["ceiling_violations"] += int((tracker_last > 4 * k).sum()) + int(observed_last > 4 * k)
        span = np.arange(first_full, first_full + MAX_OFFSET + 1)
        result["blocks"][k] = dict(static_ever=static_ever, static_last=static_last, ever=ever, partial=partial,
                                   last=observed_last, used=used, number=number,
                                   pace_ratio=arm["pace"][span] / control["pace"][span],
                                   aci_ratio=arm["aci"][span] / control["aci"][span],
                                   aci_used=bool((arm["aci"][tau:] >= LEVEL).any()))

    # experiment 3: separated upward shift
    arm = arms["shift"]
    first_any, first_all = None, None
    for rec in arm["records"]:
        r = rec["issue"] - tau
        if r < 1:
            continue
        cap_mark = np.zeros(CAP, bool)
        cap_mark[:len(rec["mark"])] = rec["mark"]
        hits = int(cap_mark[rec["chosen"]][rec["top"]].sum())
        if hits and first_any is None:
            first_any = r
        if hits == TOP and first_all is None:
            first_all = r
    aci_first = next((int(i - tau) for i in range(tau + 1, len(y)) if arm["aci"][i] >= LEVEL), None)
    level, predicted_aci = float(arms[0]["levels"][tau]), None
    for r in range(1, POST):
        level += GAMMA * (ALPHA_STAR - 1.0)
        if r > level * (BUFFER - 1):
            predicted_aci = r
            break
    window = slice(tau, tau + 30)
    result["shift"] = dict(static=int(counts[top].min()), static_all=int(counts[top].max()), first=first_any,
                           first_all=first_all, aci_first=aci_first, aci_predicted=predicted_aci,
                           pace_misses=int((y[window] > arm["pace"][window]).sum()),
                           aci_misses=int((y[window] > arm["aci"][window]).sum()))
    return result


# ---------------------------------------------------------------- summaries
def quantile(values, p):
    values = np.sort(np.asarray(values, float))
    return float(values[min(len(values) - 1, int(math.ceil(p * len(values))) - 1)]) if len(values) else float("nan")


def tally(values):
    out = {}
    for v in values:
        key = "none" if v is None else str(v)
        out[key] = out.get(key, 0) + 1
    return dict(sorted(out.items(), key=lambda kv: (kv[0] == "none", int(kv[0]) if kv[0] != "none" else 0)))


def summarise(law, rows):
    n = len(rows)
    out = dict(law=law, streams=n,
               identical_intervals=sum(r["same"] for r in rows), separated_streams=sum(r["separated"] for r in rows),
               theorem1=dict(checks=sum(r["checks"] for r in rows), mismatches=sum(r["mismatches"] for r in rows),
                             boundary=sum(r["boundary"] for r in rows),
                             boundary_differ=sum(r["boundary_differ"] for r in rows)),
               aci_rank=dict(checks=sum(r["aci_checks"] for r in rows), mismatches=sum(r["aci_mismatches"] for r in rows),
                             boundary=sum(r["aci_boundary"] for r in rows)),
               ceiling_violations=sum(r["ceiling_violations"] for r in rows))
    kstar = [r["k_star"] for r in rows]
    spread = np.array([r["k_all"] for r in rows]).sum(axis=0)
    out["adapted_state"] = dict(
        k_star=tally([min(v, 4) for v in kstar]),
        share_k_star_at_most={str(k): sum(v <= k for v in kstar) / n for k in BLOCKS},
        tracker_share_at_most={str(k): float(spread[:k].sum()) / (SIZE * n) for k in BLOCKS},
        path={str(c): dict(share_k_star_at_most={str(k): sum(r["path"][c][0] <= k for r in rows) / n for k in BLOCKS},
                           tracker_share_k_1=sum(r["path"][c][1] for r in rows) / (SIZE * n)) for c in CHECKPOINTS},
        mean_decay_selected_five=float(np.mean([r["top_decay"] for r in rows])),
        mean_decay_all=float(np.mean([r["all_decay"] for r in rows])),
        median_active_count_selected_five=quantile([r["top_count"] for r in rows], 0.5),
        median_active_count_all=quantile([r["all_count"] for r in rows], 0.5),
        median_alpha=quantile([r["alpha_tau"] for r in rows], 0.5),
        median_correction=quantile([r["corr_tau"] for r in rows], 0.5))
    out["blocks"] = {}
    tables = []
    for k in BLOCKS:
        b = [r["blocks"][k] for r in rows]
        ever = [x["ever"] for x in b]
        last = [x["last"] for x in b if x["ever"]]
        out["blocks"][str(k)] = dict(
            share_ever_selected=sum(ever) / n,
            static_ever_agreement=sum(x["ever"] == x["static_ever"] for x in b) / n,
            static_ever_predicted=sum(x["static_ever"] for x in b) / n,
            static_last_agreement=sum(x["last"] == x["static_last"] for x in b) / n,
            static_last_agreement_when_selected=(sum(x["last"] == x["static_last"] for x in b if x["ever"]) / max(1, sum(ever))),
            selected_before_complete=sum(x["partial"] for x in b) / n,
            last_offset=tally(last), median_last_offset=quantile(last, 0.5), max_last_offset=max(last, default=-1),
            ceiling=4 * k, aci_ever_selected=sum(x["aci_used"] for x in b))
        for d in range(MAX_OFFSET + 1):
            quiet = [x for x in b if not x["used"][d]]
            tables.append(dict(law=law, block=k, offset=d,
                               share_selected=sum(x["used"][d] for x in b) / n,
                               mean_selected_trackers=float(np.mean([x["number"][d] for x in b])),
                               streams_not_selected=len(quiet),
                               pace_ratio_median_not_selected=quantile([x["pace_ratio"][d] for x in quiet], 0.5),
                               pace_ratio_p90_not_selected=quantile([x["pace_ratio"][d] for x in quiet], 0.9),
                               pace_share_wider_not_selected=(sum(x["pace_ratio"][d] > 1 for x in quiet) / max(1, len(quiet))),
                               pace_share_narrower_not_selected=(sum(x["pace_ratio"][d] < 1 for x in quiet) / max(1, len(quiet))),
                               aci_ratio_median=quantile([x["aci_ratio"][d] for x in b], 0.5),
                               aci_ratio_p90=quantile([x["aci_ratio"][d] for x in b], 0.9),
                               aci_share_wider=sum(x["aci_ratio"][d] > 1 for x in b) / n))
    sh = [r["shift"] for r in rows]
    found = [x for x in sh if x["first"] is not None]
    out["shift"] = dict(
        pace_first=tally([x["first"] for x in sh]), pace_first_median=quantile([x["first"] for x in found], 0.5),
        static=tally([x["static"] for x in sh]),
        static_agreement=sum(x["first"] == x["static"] for x in sh) / n,
        earlier_than_static=sum(x["first"] is not None and x["first"] < x["static"] for x in sh) / n,
        later_than_static=sum(x["first"] is None or x["first"] > x["static"] for x in sh) / n,
        pace_all_five=tally([x["first_all"] for x in sh]),
        aci_first=tally([x["aci_first"] for x in sh]), aci_predicted=tally([x["aci_predicted"] for x in sh]),
        aci_prediction_agreement=sum(x["aci_first"] == x["aci_predicted"] for x in sh) / n,
        pace_misses_median=quantile([x["pace_misses"] for x in sh], 0.5),
        aci_misses_median=quantile([x["aci_misses"] for x in sh], 0.5),
        pace_misses=tally([x["pace_misses"] for x in sh]), aci_misses=tally([x["aci_misses"] for x in sh]),
        streams_pace_fewer_misses=sum(x["pace_misses"] < x["aci_misses"] for x in sh),
        streams_aci_fewer_misses=sum(x["aci_misses"] < x["pace_misses"] for x in sh))
    return out, tables


def text_table(rows):
    buf = io.StringIO(newline="")
    writer = csv.DictWriter(buf, fieldnames=list(rows[0]), lineterminator="\n")
    writer.writeheader()
    for r in rows:
        writer.writerow({k: (("" if not math.isfinite(v) else format(v, ".10g")) if isinstance(v, float)
                             else ("" if v is None else v)) for k, v in r.items()})
    return buf.getvalue().encode("utf-8")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--code", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--mode", choices=("frozen", "pilot"), required=True)
    parser.add_argument("--libs", type=Path)
    parser.add_argument("--streams", type=int)
    parser.add_argument("--census", type=int)
    opts = parser.parse_args()
    cfg = dict(FROZEN if opts.mode == "frozen" else PILOT)
    if opts.mode == "pilot":
        cfg["streams"] = opts.streams or cfg["streams"]
        cfg["census_seeds"] = opts.census or cfg["census_seeds"]
    elif opts.streams or opts.census:
        raise SystemExit("The frozen sizes cannot be changed")
    sys.path.insert(0, str(opts.code))
    import pace_tracker
    import german_matched_calibrators
    study = dict(pace=pace_tracker.pace_intervals, aci=german_matched_calibrators.aci)
    with (opts.code / "front_table.csv").open(encoding="utf-8", newline="") as handle:
        reference = {int(r["k"]): r for r in csv.DictReader(handle)}
    opts.out.mkdir(parents=True, exist_ok=False)
    began = time.monotonic()
    print("Mode", cfg["label"], "| numpy", np.__version__, "| python", sys.version.split()[0], flush=True)

    census_rows = census(cfg, reference)
    print("Experiment 1 done: %d seeds, %.1f min" % (cfg["census_seeds"], (time.monotonic() - began) / 60), flush=True)

    summaries, tables, per_stream = {}, [], []
    for law in LAWS:
        rows = []
        for s in range(cfg["streams"]):
            rows.append(analyse_stream(cfg, study, law, s))
            if (s + 1) % 50 == 0:
                print("  %s: %d of %d streams, %.1f min" % (law, s + 1, cfg["streams"], (time.monotonic() - began) / 60), flush=True)
        summaries[law], law_tables = summarise(law, rows)
        tables += law_tables
        for r in rows:
            per_stream.append(dict(law=law, stream=r["stream"], tau=r["tau"], k_star=r["k_star"],
                                   alpha_tau=r["alpha_tau"], correction_tau=r["corr_tau"],
                                   **{"ever_%d" % k: int(r["blocks"][k]["ever"]) for k in BLOCKS},
                                   **{"last_%d" % k: r["blocks"][k]["last"] for k in BLOCKS},
                                   **{"static_last_%d" % k: r["blocks"][k]["static_last"] for k in BLOCKS},
                                   shift_first=r["shift"]["first"], shift_static=r["shift"]["static"],
                                   shift_all_five=r["shift"]["first_all"], aci_first=r["shift"]["aci_first"],
                                   aci_predicted=r["shift"]["aci_predicted"], pace_misses=r["shift"]["pace_misses"],
                                   aci_misses=r["shift"]["aci_misses"]))

    exact = all(s["identical_intervals"] == s["streams"] and s["separated_streams"] == s["streams"]
                and s["theorem1"]["mismatches"] == 0 and s["aci_rank"]["mismatches"] == 0
                and s["ceiling_violations"] == 0 and s["shift"]["aci_prediction_agreement"] == 1.0
                for s in summaries.values())
    summary = dict(mode=cfg["label"], settings=dict(cfg, history=HISTORY, burn=BURN, post=POST, level=LEVEL,
                                                    blocks=list(BLOCKS), laws=list(LAWS), boundary=BOUNDARY),
                   runtime=dict(numpy=np.__version__, python=sys.version.split()[0],
                                minutes=round((time.monotonic() - began) / 60, 2)),
                   experiment_1=dict(rows=census_rows, all_consistent=all(r["consistent"] for r in census_rows)),
                   experiments_2_3=summaries, exact_statements_hold=exact)
    def clean(value):
        if isinstance(value, dict):
            return {str(k): clean(v) for k, v in value.items()}
        if isinstance(value, (list, tuple)):
            return [clean(v) for v in value]
        if isinstance(value, float) and not math.isfinite(value):
            return None
        return value
    files = {"summary.json": (json.dumps(clean(summary), indent=1, sort_keys=True, allow_nan=False) + "\n").encode("utf-8"),
             "census.csv": text_table(census_rows), "offsets.csv": text_table(tables),
             "streams.csv": text_table(per_stream)}
    for name, raw in files.items():
        (opts.out / name).write_bytes(raw)
    index = {name: hashlib.sha256(raw).hexdigest() for name, raw in files.items()}
    (opts.out / "result_hashes.json").write_bytes((json.dumps(index, indent=1, sort_keys=True) + "\n").encode("utf-8"))

    print("\n===== RESULT (%s) =====" % cfg["label"])
    for r in census_rows:
        print("E1 block %d %-18s observed %.5f printed %.5f z %+.2f %s" % (r["block"], r["quantity"], r["observed"],
              r["printed"], r["z"], "consistent" if r["consistent"] else "NOT CONSISTENT"))
    for law, s in summaries.items():
        print("%s | identical intervals %d of %d | Theorem 1 mismatches %d of %d (boundary cases %d, of which differing %d) | ACI rank mismatches %d of %d | ceiling violations %d"
              % (law, s["identical_intervals"], s["streams"], s["theorem1"]["mismatches"], s["theorem1"]["checks"],
                 s["theorem1"]["boundary"], s["theorem1"]["boundary_differ"], s["aci_rank"]["mismatches"], s["aci_rank"]["checks"], s["ceiling_violations"]))
        print("  adapted K*: %s | share K*<=1,2,3: %s" % (s["adapted_state"]["k_star"],
              " ".join("%.3f" % v for v in s["adapted_state"]["share_k_star_at_most"].values())))
        print("  share K*=1 by issue: " + " ".join("%s:%.3f" % (c, v["share_k_star_at_most"]["1"])
              for c, v in s["adapted_state"]["path"].items()))
        for k in BLOCKS:
            b = s["blocks"][str(k)]
            print("  block %d: ever selected %.3f (fixed-profile prediction %.3f, agreement %.3f) | last offset median %s max %s ceiling %d | ACI selected %d"
                  % (k, b["share_ever_selected"], b["static_ever_predicted"], b["static_ever_agreement"],
                     b["median_last_offset"], b["max_last_offset"], b["ceiling"], b["aci_ever_selected"]))
        sh = s["shift"]
        print("  shift: PACE first use %s | agreement with fixed-profile count %.3f | ACI first use %s (formula agreement %.3f) | misses in 30: PACE median %s, ACI median %s"
              % (sh["pace_first"], sh["static_agreement"], sh["aci_first"], sh["aci_prediction_agreement"],
                 sh["pace_misses_median"], sh["aci_misses_median"]))
    print("summary.json SHA-256", index["summary.json"])
    print("EXACT STATEMENTS", "HOLD" if exact else "DO NOT ALL HOLD")
    print("E1", "CONSISTENT" if summary["experiment_1"]["all_consistent"] else "NOT CONSISTENT")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
