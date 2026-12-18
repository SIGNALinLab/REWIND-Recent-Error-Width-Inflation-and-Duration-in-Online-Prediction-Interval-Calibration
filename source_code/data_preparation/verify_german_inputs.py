"""Reconstruct the retained German case clocks and meter targets from PreDist."""
import csv
import hashlib
import json
from pathlib import Path
import sys
import traceback

ROOT = Path(__file__).resolve().parents[2]


class Difference(Exception):
    pass


def require(ok, message):
    if not ok:
        raise Difference(message)


def digest(p):
    with p.open("rb") as data:
        return hashlib.file_digest(data, "sha256").hexdigest()


def read(p):
    return json.loads(p.read_bytes())


def query_case(np, pd, catalog, event, record, split, counts, arrays, census):
    name = record["case_id"]
    expected = census[split, name]
    if split == "validation":
        prior = record["validation_control"]
        require(prior["window"] == next(iter(event["windows"]))
                and (arrays is not None) == prior["has_24_eval_and_1024_training"]
                and all(prior[k] == counts[k] for k in ("common_30_60_origins", "training_bundle_origins")),
                "Validation availability differs from the original eligibility audit " + name)
    require(arrays is not None and int(counts["training_bundle_origins"]) >= 1024, "Eligibility differs " + name)
    t, y, x = arrays["t"], arrays["y"], arrays["x"]
    keep = arrays["chosen"]
    issue = t[keep]
    require(int(keep.sum()) == counts["common_30_60_origins"] == int(expected["scored_by_rule"])
            and len(issue) >= 24 and not keep[:512].any(), "Origin count differs " + name)
    require(x.shape == (len(t), 12, 4) and y.shape == (len(t), 2) and np.isfinite(x).all()
            and np.isfinite(y[:512]).all() and np.isfinite(y[keep]).all() and np.all(t[1:] > t[:-1])
            and t[511] + 3600000000000 < t[512], "Historical or online clock differs " + name)
    target = ROOT / record["path"]
    require(catalog[record["path"]] == record["sha256"] == digest(target), "Archived issue identity " + name)
    cols = ["split", "station", "case_id", "window", "engine", "lead_min", "issue_ns", "observed_kw", "method", "seed"]
    frame = pd.read_csv(target, usecols=cols, float_precision="round_trip")
    for col, val in (("case_id", name), ("split", split), ("station", record["station"]),
                     ("window", next(iter(event["windows"])))):
        require(len(frame) and frame[col].eq(val).all(), "Archived case identity changed " + name + " " + col)
    require(set(frame.engine) == {"chronos2", "timesfm3"} and set(frame.lead_min) == {30, 60},
            "Model or lead missing " + name)
    selected = 0
    for engine in ("chronos2", "timesfm3"):
        for pos, lead in enumerate((30, 60)):
            sub = frame.loc[(frame.engine == engine) & (frame.lead_min == lead)]
            raw = sub.loc[(sub.method == "raw") & (sub.seed == 0)].sort_values("issue_ns")
            require(np.array_equal(issue, raw.issue_ns.to_numpy()), "Issue keys differ " + name + " " + engine + " " + str(lead))
            indices = np.searchsorted(issue, sub.issue_ns.to_numpy())
            require(len(sub) and np.all(indices < len(issue)) and
                    np.array_equal(issue[indices], sub.issue_ns.to_numpy()), "Unexpected issued origin " + name)
            require(not sub.duplicated(["method", "seed", "issue_ns"]).any(), "Repeated method key " + name)
            groups = sub.groupby(["method", "seed"], dropna=False).size()
            require(groups.eq(len(issue)).all() and sub[["method", "seed"]].notna().all().all(),
                    "Partial method or seed coverage " + name)
            require(np.array_equal(y[keep, pos][indices], sub.observed_kw.to_numpy()),
                    "Meter targets differ " + name + " " + engine + " " + str(lead))
            selected += len(sub)
    return dict(split=split, station=record["station"], case_id=name, rows=selected, scored=len(issue),
                historical=512, eligible_history=int(counts["training_bundle_origins"]), contexts=len(t),
                timestamp_sha256=hashlib.sha256(issue.astype("<i8").tobytes()).hexdigest(),
                target_sha256=hashlib.sha256(y[keep].astype("<f8").tobytes()).hexdigest(),
                status="PASS")


def run():
    if not __debug__ or sys.argv[1:] != ["--level", "B", "--check", "--stage", "verify-german-inputs"]:
        raise RuntimeError("Wrong German input trial invocation or disabled assertions")
    with (ROOT / "FILE_MANIFEST.csv").open(encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    files = {r["path"]: r["sha256"] for r in rows}
    observed = {p.relative_to(ROOT).as_posix(): digest(p) for p in ROOT.rglob("*")
                if p.is_file() and p != ROOT / "FILE_MANIFEST.csv"}
    require(files and len(files) == len(rows) and observed == files, "Changed or unlisted package file")
    plan = read(ROOT / "input_data/protocol/german_campaign.json")
    paths = plan["implementations"]
    for parent in sorted({(ROOT / name).parent for name in paths.values()}, key=str):
        sys.path.insert(0, str(parent))
    import numpy as np
    import pandas as pd
    import run_german_campaign as run_case
    import reconstruct_german_source_history
    import path_checks
    for key, name in paths.items():
        module = sys.modules.get(key)
        if module is None or Path(module.__file__).resolve() != (ROOT / name).resolve():
            raise RuntimeError("Wrong local German import " + key)
    archive = Path.cwd() / "inputs" / plan["raw"]
    require(digest(archive) == plan["raw_sha256"], "Unexpected PreDist digest")
    schedules = read(ROOT / plan["schedules"])
    rows = read(ROOT / plan["census"])
    census = {(r["split"], r["case"]): r for r in rows}
    require(len(census) == len(rows), "Repeated census keys")
    seen = set()
    result, failures = [], []
    for split in ("validation", "test"):
        part = plan["splits"][split]
        for station, spec in sorted(part["stations"].items()):
            members = [r for r in part["events"] if r["station"] == station]
            require(members and spec["split"] == split, "Unassigned station")
            times, values, masks = run_case.station_inputs(archive, split, station, spec)
            for record in members:
                name = record["case_id"]
                require((split, name) not in seen, "Repeated German case " + name)
                seen.add((split, name))
                event = schedules[split][name]
                require(event.get("station", station) == station and event.get("case_id", name) == name,
                        "Misrouted case " + name)
                require(path_checks.within(ROOT, record["path"]).resolve() == (ROOT / record["path"]).resolve(),
                        "Case target escapes the verified package")
                counts, arrays = run_case.build_case(times, values, event, masks)
                try:
                    result.append(query_case(np, pd, files, event, record, split, counts, arrays, census))
                except Difference as exc:
                    failures.append(dict(split=split, case_id=name, message=str(exc)))
                print("German input", len(seen), "of 44", split, name, flush=True)
            del times, values, masks
    report = dict(cases=result, failures=failures, comparisons="exact timestamps, identities and meter values",
                  inference=False, source_sha256=plan["raw_sha256"])
    (Path.cwd() / "german_checks.json").write_text(json.dumps(report, indent=2, allow_nan=False), encoding="utf-8")
    require(not failures and len(seen) == len(result) == 44, "German input comparison differs. See german_checks.json")


if __name__ == "__main__":
    try:
        run()
    except Exception as exc:
        report = dict(kind="verdict" if isinstance(exc, Difference) else "tooling", error=type(exc).__name__,
                      reason=str(exc)[:700],
                      frames=[[Path(f.filename).name, f.name, f.lineno] for f in traceback.extract_tb(exc.__traceback__)[-10:]])
        (Path.cwd() / "trial_failure.json").write_text(json.dumps(report), encoding="utf-8")
        raise
