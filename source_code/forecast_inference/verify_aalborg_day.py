"""REWIND. Compare one enrolled customer-day from local verified inputs."""
import argparse
from collections import Counter, defaultdict
import csv
import gzip
import hashlib
import io
import json
import os
from pathlib import Path
import sys
import traceback
import zipfile

DK_ENGINES = ("chronos2", "timesfm3")
DK_SEED = 3201
HERE = Path(__file__).resolve().parents[2]


class TrialDifference(Exception):
    pass


def insist(value, msg):
    if not value:
        raise TrialDifference(msg)


def json_at(path):
    return json.loads(path.read_bytes())


def write_report(path, obj):
    tmp = path.with_suffix(".writing")
    tmp.write_text(json.dumps(obj, sort_keys=True, ensure_ascii=True, indent=2, allow_nan=False), encoding="utf-8")
    tmp.replace(path)


def hash_file(path):
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for buf in iter(lambda: stream.read(2**20), b""):
            h.update(buf)
    return h.hexdigest()


def verify_tree(root):
    with (root / "FILE_MANIFEST.csv").open(encoding="utf-8-sig", newline="") as f:
        items = list(csv.DictReader(f))
    expected = {x["path"]: x["sha256"] for x in items}
    observed = {p.relative_to(root).as_posix(): hash_file(p) for p in root.rglob("*")
                if p.is_file() and p != root / "FILE_MANIFEST.csv"}
    insist(expected and len(expected) == len(items) and observed == expected, "Unexpected or changed trial file.")
    return expected


def enroll_one(reg):
    saved = json_at(HERE / reg["enrollment"])
    people = saved["selected"]
    insist(len(people) == len(set(people)) == 32 and min(people) == reg["meter"], "Enrollment differs.")
    records = [row for row in saved["meters"] if row["id"] == reg["meter"]]
    insist(len(records) == 1, "Ambiguous enrollment.")
    return records[0]


def module_record(reg, required):
    result = {}
    for name, relative in reg["modules"].items():
        mod = sys.modules.get(name)
        if mod is None:
            insist(not required, "A selected local module did not load " + name)
            continue
        insist(Path(mod.__file__).resolve() == (HERE / relative).resolve(), "Import escaped trial " + name)
        result[name] = relative
    if required:
        vendor = HERE / "source_code/forecast_inference/vendor/timesfm3"
        for name, mod in tuple(sys.modules.items()):
            if name == "timesfm3" or name.startswith("timesfm3."):
                path = Path(mod.__file__).resolve()
                insist(vendor in path.parents, "External TimesFM implementation " + name)
                result[name] = path.relative_to(HERE).as_posix()
        insist("timesfm3" in result, "The retained TimesFM module did not load.")
    return result


def smoke_sample(data, archive, root, meter, enrolled, pd):
    # Same parsing and eligibility as E34. The published enrollment fixes the
    # customer before the raw data are opened. No model scores drive selection.
    raw = data.download(str(archive))
    with zipfile.ZipFile(raw) as pack:
        names = sorted(n for n in pack.namelist() if n.startswith("01_Data/01_anonymised_raw_data/")
                       and n.endswith(".csv"))
    if len(names) != 25 or len(set(names)) != 25:
        raise ValueError("Expected all 25 publisher CSV files.")
    parts, identity, owners = [], None, defaultdict(set)
    for index, name in enumerate(names, 1):
        print(f"Checking public archive member {index} of {len(names)}.", flush=True)
        target = root / "raw" / f"part-{index}.csv.gz"
        data.read_member((raw, name, target))
        frame = pd.read_csv(target, dtype={"customer": str, "meter": str})
        for pair, group in frame.groupby(["customer", "meter"], sort=False):
            owners[pair[1]].add(pair[0])
            if hashlib.sha256(("E34-AAL-1|" + "|".join(pair)).encode()).hexdigest() == meter:
                if identity is not None and identity != pair:
                    raise ValueError("Ambiguous anonymous customer identifier.")
                identity = pair
                parts.append(group.copy())
        target.unlink()
    if not parts or len(owners[identity[1]]) != 1:
        raise ValueError("The original enrolled customer could not be reconstructed unambiguously.")
    sample = data.sample(pd.concat(parts, ignore_index=True))
    if not sample or sample[1] is None:
        raise ValueError("The selected customer failed the original eligibility checks.")
    if enrolled.get("status") != "included" or any(enrolled.get(k) != v for k, v in sample[0].items()):
        raise ValueError("The raw historical, test or conflict counts differ from the frozen enrollment.")
    return sample[1]


def smoke_indices(t, y, data, np):
    # Keep the original pairwise inference batches, including an adjacent
    # context if a boundary cuts a pair. Only one UTC day is scored.
    usable = np.flatnonzero((t >= data.BEGIN) & (t < data.END) & np.isfinite(y))
    if not len(usable) or len(t) <= 512 or not np.isfinite(y[:512]).all() or not np.all(np.diff(t) > 0):
        raise ValueError("Aalborg historical or scored times are incomplete.")
    day = int(t[usable[0]] // data.DAY * data.DAY)
    begin = max(512, int(np.searchsorted(t, day - data.DAY)))
    stop = int(np.searchsorted(t, day + data.DAY))
    keep = np.r_[0:512, begin - begin % 2:min(len(t), stop + stop % 2)]
    if len(keep) > 512 + 70 or np.any(keep[::2] % 2):
        raise ValueError("Unexpected one-day batch layout.")
    return day, keep


def smoke_intervals(sample, q, day, meter, engine, a, np, pd):
    """Compose the archived calibrators for one PACE seed. Leave the three-seed verifier intact."""
    t, y, x, elapsed = (sample[k] for k in ("t", "y", "x", "dt_min"))
    h, lead = a.H, a.LEAD
    if (h != 512 or t[h-1] + lead >= t[h] or t[h] < a.BEGIN - a.DAY or tuple(a.SEEDS) != (3201, 3202, 3203)
            or q.shape != (len(t), 3) or not np.isfinite(q).all()):
        raise ValueError("Forecast array or original calibration contract differs.")
    q = np.asarray(q, dtype=np.float64)
    lo, med, hi = np.minimum(q[:, 0], q[:, 2]), q[:, 1], np.maximum(q[:, 0], q[:, 2])
    half = (hi-lo)/2
    floor = max(1e-8, .001*np.median(half[:h]))
    native = np.maximum(half, floor)
    norm = max(1., float(np.abs(y[:h]).mean()))
    expansion = max(0., np.quantile(np.maximum(lo[:h]-y[:h], y[:h]-hi[:h]), .8))
    last = x[:, -1, 0].astype(float)
    offset = np.quantile(y[:h]-last[:h], [.1, .9])
    ix = np.flatnonzero((np.arange(len(t)) >= h) & (t >= day-a.DAY) & (t < day+a.DAY))
    now, targets = t[ix], y[ix]
    choose = (now >= day) & np.isfinite(targets)
    if not choose.any():
        raise ValueError("No eligible origins on the selected UTC day.")
    frames = []
    def emit(method, seed, bounds, center, scale=None):
        frames.append(pd.DataFrame(dict(meter=meter, engine=engine, issue_ns=now[choose], method=method,
            seed=seed, elapsed_min=elapsed[ix][choose],
            target_ns=now[choose]+np.rint(elapsed[ix][choose]*a.MIN).astype(np.int64),
            observed_kw=targets[choose], normalizer_kw=norm, native_half_width_kw=half[ix][choose],
            native_floor_kw=floor, adaptive_scale_kw=np.nan if scale is None else scale[choose],
            center_kw=center[choose], lower_kw=bounds[choose, 0], upper_kw=bounds[choose, 1])))
    emit("raw", 0, np.column_stack([lo[ix], hi[ix]]), med[ix])
    emit("fixed", 0, np.column_stack([lo[ix]-expansion, hi[ix]+expansion]), med[ix])
    emit("persistence", 0, last[ix, None]+offset[None, :], last[ix])
    for family in ("foundation_native", "foundation_ew", "past_load_ew"):
        if family == "foundation_native":
            center, scale = med[ix], native[ix]
            history = np.abs(y[:h]-med[:h])/native[:h]
        else:
            model = family == "foundation_ew"
            history, state = a.ew_setup(t, y, q, lead, model)
            center, scale, _ = a.ew_stream(now, lead, targets, med[ix], 0, state, model)
        emit("aci_"+family, 0, a.aci(now, lead, center, scale, targets, history), center, scale)
        bounds = a.pace_intervals(now, lead, center, scale, targets, history, DK_SEED)
        emit("pace_"+family, DK_SEED, bounds, center, scale)
    return pd.concat(frames, ignore_index=True)


def check_one_seed_adapter(a, np, pd):
    # Test the one-seed composition against the original unmodified three-seed
    # routine using synthetic inputs in the restored scientific environment.
    hour = 60 * a.MIN
    day = a.BEGIN
    t = day + np.r_[np.arange(-538, -26), np.arange(-24, 24)].astype(np.int64) * hour
    i = np.arange(len(t), dtype=np.float64)
    y = 5.0 + np.sin(i / 19) + 0.1 * np.cos(i / 3)
    y[-9] = np.nan
    elapsed = np.full(len(t), 60.0)
    elapsed[-9] = 80.0
    x = np.zeros((len(t), 12, 4), dtype=np.float32)
    x[:, -1, 0] = 5 + np.sin((i - 1) / 19)
    center = 5 + np.sin((i - 2) / 19)
    q = np.column_stack([center - .15, center, center + .25]).astype(np.float32)
    sample = dict(t=t, y=y, x=x, dt_min=elapsed)
    full = a.per_issue(t, y, x, q, elapsed, "fixture", DK_ENGINES[0])
    expected = full[full.seed.isin((0, DK_SEED))].reset_index(drop=True)
    fresh = smoke_intervals(sample, q, day, "fixture", DK_ENGINES[0], a, np, pd)
    if len(expected) != 23 * 9 or not expected.equals(fresh):
        raise ValueError("Synthetic one-seed results differ from the original all-seed implementation.")


def smoke_row_map(rows, all_seeds):
    # The full archive must still contain the original 15 rows per issue.
    expected = {(m, 0) for m in ("raw", "fixed", "persistence")}
    for family in ("foundation_native", "foundation_ew", "past_load_ew"):
        expected.add(("aci_" + family, 0))
        for seed in ((3201, 3202, 3203) if all_seeds else (DK_SEED,)):
            expected.add(("pace_" + family, seed))
    groups, selected = defaultdict(set), {}
    for row in rows:
        issue = int(row["issue_ns"])
        pair = row["method"], int(row["seed"])
        if pair in groups[issue] or pair not in expected:
            raise ValueError("Duplicate or unexpected method and seed in the one-day check.")
        groups[issue].add(pair)
        if pair[1] in (0, DK_SEED):
            selected[(issue, *pair)] = row
    if not groups or any(seen != expected for seen in groups.values()):
        raise ValueError("Incomplete methods or seeds in the one-day check.")
    return selected


def smoke_compare_rows(expected, current):
    if expected.keys() != current.keys():
        raise ValueError("The customer-day forecast issue, method or seed keys differ.")
    differences = Counter()
    for key, row in expected.items():
        got = current[key]
        if list(row) != list(got):
            raise ValueError("The endpoint schema differs from the archived schema.")
        differences.update(field for field in row if row[field] != got[field])
    if differences:
        raise ValueError("Exact endpoint comparison failed. Differing cell counts by field: " + str(dict(differences)))
    encoded = json.dumps([current[k] for k in sorted(current)], sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(encoded.encode()).hexdigest()


def check_smoke_engine(original, config, engine, day, fresh, analysis, pd):
    name = config["paths"][engine]
    stored = (original / name).read_bytes()
    if hashlib.sha256(stored).hexdigest() != config["endpoints"][engine]:
        raise ValueError("The selected endpoint file differs from the resolved archive member.")
    text = gzip.decompress(stored).decode("utf-8-sig")
    archived = [row for row in csv.DictReader(io.StringIO(text)) if day <= int(row["issue_ns"]) < day+analysis.DAY]
    expected = smoke_row_map(archived, True)
    current = smoke_row_map(csv.DictReader(io.StringIO(fresh.to_csv(index=False))), False)
    pin = smoke_compare_rows(expected, current)
    # Evaluate both sets with the same archived score function, including coverage,
    # normalization, interval width and over/under prediction losses.
    keys = ["issue_ns", "method", "seed"]
    def scores(frame):
        result = analysis.metrics(frame.sort_values(keys).reset_index(drop=True))
        return result[keys + list(analysis.METRICS) + ["invalid"]]
    reference = pd.read_csv(io.StringIO(text), float_precision="round_trip", dtype={"meter": str})
    reference = reference[(reference.issue_ns >= day) & (reference.issue_ns < day+analysis.DAY)
                          & reference.seed.isin((0, DK_SEED))]
    actual, approved = scores(fresh), scores(reference)
    if not actual.equals(approved):
        raise ValueError("One-day scores do not agree exactly with scores from the archived rows.")
    if (len(actual) != len(expected) or not fresh.elapsed_min.between(55, 65).all()
            or not (fresh.target_ns - fresh.issue_ns == fresh.elapsed_min * analysis.MIN).all()
            or len(expected) != 9 * fresh.issue_ns.nunique()):
        raise ValueError("The one-day scoring coverage is incomplete.")
    return {"engine": engine, "endpoint_rows": len(expected), "issues": int(fresh.issue_ns.nunique()),
            "methods": 9, "seed": DK_SEED, "archived_rows_inspected": len(archived), "exact_endpoint_fields": True,
            "exact_scores": True, "invalid_rows": int(actual.invalid.sum()), "selected_rows_sha256": pin,
            "archive_member_sha256": config["endpoints"][engine]}



def make_sample(reg, task, dest, enrolled, data, np, pd):
    # Fail before streaming the publisher archive if the relocated imports,
    # archived environment or one-seed adapter are unusable.
    import aalborg_campaign as campaign
    import aalborg_scores as analysis
    import foundation_gpu
    import timesfm_backend
    import torch
    if not torch.cuda.is_available() or campaign.pinned_env() != reg["packages"]:
        raise RuntimeError("CUDA or the archived scientific environment is unavailable.")
    module_record(reg, False)
    check_one_seed_adapter(analysis, np, pd)
    print("Synthetic one-seed and runtime checks completed before raw input processing.", flush=True)
    raw = task / "inputs" / reg["raw"]
    insist(hash_file(raw) == reg["raw_sha256"], "Wrong public data digest.")
    print("Reading the 25 raw files using the frozen enrollment and original observation clock.", flush=True)
    sample = smoke_sample(data, raw, dest, reg["meter"], enrolled, pd)
    day, keep = smoke_indices(sample["t"], sample["y"], data, np)
    take = {key: sample[key][keep] for key in ("t", "y", "dt_min", "x")}
    date = pd.Timestamp(day, unit="ns", tz="UTC").date().isoformat()
    insist(date == reg["day"] and len(keep) == reg["contexts"], "Selected date or inference batch boundary differs.")
    from result_storage import npz
    path = task / "sample.npz"
    npz(path, **take)
    write_report(task / "prepared_sample.json", dict(raw_sha256=reg["raw_sha256"], meter=reg["meter"],
                 date=date, day=day, contexts=len(keep), sample_sha256=hash_file(path), enrollment_checked=True))


def run_selection(task, dest, reg, data, np, pd):
    import aalborg_campaign as campaign
    import aalborg_scores as analysis
    import result_storage as storage
    import torch
    from foundation_gpu import model_caches
    from timesfm_config import REVISION, SOURCE_COMMIT
    versions = campaign.pinned_env()
    if not torch.cuda.is_available() or not __debug__:
        raise RuntimeError("This run requires CUDA and enabled Python assertions.")
    insist(versions == reg["packages"] and tuple(analysis.ENGINES) == DK_ENGINES, "Different package versions or engines.")
    insist(REVISION == reg["revisions"]["timesfm3"] and SOURCE_COMMIT == reg["vendor_commit"], "TimesFM source changed.")
    receipt = json_at(HERE / reg["chronos_receipt"])
    insist(receipt["revision"] == reg["revisions"]["chronos2"], "Wrong Chronos revision.")
    module_record(reg, False)
    check_one_seed_adapter(analysis, np, pd)
    print("Synthetic one-seed calibration agrees with the retained three-seed routine.", flush=True)
    directories = {k: task / "inputs" / k for k in DK_ENGINES}
    actual_hashes = {}
    for engine, loc in directories.items():
        actual_hashes[engine] = hash_file(loc / "model.safetensors")
        insist(hash_file(loc / "config.json") == reg["configs"][engine] == hash_file(HERE / reg["config_paths"][engine]),
               "Invalid model configuration " + engine)
    insist(actual_hashes == reg["weight_hashes"], "Wrong local pretrained weights.")
    caches = model_caches(dict(chronos_cache=directories["chronos2"], timesfm_cache=directories["timesfm3"]))
    insist(caches == directories, "Model loader selected an unexpected cache.")
    source = task / "sample.npz"
    info = json_at(task / "prepared_sample.json")
    day = info["day"]
    meter = reg["meter"]
    insist(info["enrollment_checked"] is True and info["meter"] == meter and info["raw_sha256"] == reg["raw_sha256"]
           and info["date"] == reg["day"] == pd.Timestamp(day, unit="ns", tz="UTC").date().isoformat()
           and info["sample_sha256"] == hash_file(source), "Unverified sample checkpoint.")
    with np.load(source, allow_pickle=False) as saved:
        insist(set(saved.files) == {"t", "y", "x", "dt_min"}, "Sample array keys differ.")
        sample = {k: saved[k] for k in saved.files}
    t = sample["t"]
    insist(len(t) == info["contexts"] == reg["contexts"] and np.all(np.diff(t) > 0) and
           sample["x"].shape == (len(t), 12, 4) and np.isfinite(sample["x"]).all(), "Wrong input contexts.")
    storage.npz(dest / "inputs" / (meter + ".npz"), **sample)
    insist(not (dest / "gpu").exists(), "Prior inference outputs are prohibited.")
    policy = reg["policy"]
    print("Running both pretrained models on CUDA with fresh historical, warm-up and scoring contexts.", flush=True)
    campaign.forecasts(dest, [meter], caches, policy)
    checks, differences = [], []
    for engine in DK_ENGINES:
        proof = json_at(dest / (engine + "_qualification.json"))
        insist(proof["passed"] is True and proof["requested_batch"] == 2, "Batch test failed " + engine)
        parts = []
        for i in range(0, len(t), 32):
            path = dest / "gpu" / engine / meter / f"{i:06d}.npz"
            insist(campaign.valid_chunk(path, t[i:i+32]), "Invalid generated chunk for " + engine)
            with np.load(path, allow_pickle=False) as payload:
                parts.append(payload["q"])
        fresh = smoke_intervals(sample, np.concatenate(parts), day, meter, engine, analysis, np, pd)
        try:
            result = check_smoke_engine(HERE, reg, engine, day, fresh, analysis, pd)
        except ValueError as exc:
            differences.append(engine + " " + str(exc))
            write_report(task / (engine + "_result.json"),
                         dict(engine=engine, status="FAIL", reason=str(exc), qualification=proof))
            print(engine, "comparison failed.", str(exc), flush=True)
            continue
        result["qualification"] = proof
        checks.append(result)
        write_report(task / (engine + "_result.json"), result)
        print(engine, result["endpoint_rows"], "exact one-seed rows and corresponding scores.", flush=True)
    modules = module_record(reg, True)
    write_report(task / "loaded_modules.json", modules)
    if differences:
        raise TrialDifference(" | ".join(differences))
    write_report(task / "comparison.json", dict(status="matched", models=checks, scored_utc_date=info["date"],
        historical_issues=512, warmup_days=1, forecast_contexts_per_engine=len(t), eligibility_matches_archive=True,
        synthetic_all_seed_equivalence=True, model_hashes=actual_hashes, model_revisions=reg["revisions"],
        customer_digest=meter, packages=versions, cuda=json_at(dest / "device_profile.json"),
        policy=policy, reference_archive_sha256=reg["reference_archive_sha256"], fresh_inference=True))


def run_gpu_trial():
    parser = argparse.ArgumentParser(allow_abbrev=False)
    parser.add_argument("--level", choices=("B",), required=True)
    parser.add_argument("--check", action="store_true", required=True)
    pick = parser.add_mutually_exclusive_group(required=True)
    pick.add_argument("--stage", choices=("prepare-data",))
    pick.add_argument("--smoke", action="store_true")
    args = parser.parse_args()
    task = Path.cwd().resolve()
    if task == HERE or not __debug__:
        raise RuntimeError("Run in a separate work area with assertions enabled.")
    payload = verify_tree(HERE)
    reg = json_at(HERE / "input_data/aalborg_smoke.json")
    for directory in sorted({(HERE / name).parent for name in reg["modules"].values()}, key=str):
        sys.path.insert(0, str(directory))
    import numpy as np
    import pandas as pd
    import aalborg_meters as data
    dest = task / "out"
    dest.mkdir(exist_ok=True)
    enrolled = enroll_one(reg)
    module_record(reg, False)
    if args.stage == "prepare-data":
        make_sample(reg, task, dest, enrolled, data, np, pd)
    else:
        run_selection(task, dest, reg, data, np, pd)
    insist(verify_tree(HERE) == payload, "An immutable trial input changed.")


if __name__ == "__main__":
    try:
        run_gpu_trial()
    except Exception as exc:
        write_report(Path.cwd() / "trial_failure.json", dict(kind="verdict" if isinstance(exc, TrialDifference) else "tooling",
                     error=type(exc).__name__, reason=str(exc)[:700],
                     frames=[[Path(f.filename).name, f.name, f.lineno] for f in traceback.extract_tb(exc.__traceback__)[-10:]]))
        raise
