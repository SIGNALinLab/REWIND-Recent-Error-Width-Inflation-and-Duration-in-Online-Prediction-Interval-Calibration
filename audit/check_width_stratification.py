"""Check the inputs needed for a matched-width contrast using synthetic endpoint records."""
import json
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "code"))
from study import FAMILIES, MIN, SEEDS, matched


def check():
    plan = json.loads((ROOT / "adjacency-plan.json").read_text(encoding="utf-8"))
    thresholds = plan["thresholds"]
    high_error = max(thresholds) + 1
    source_minutes = (0, 60, 120, 240)
    center = 10
    patterns = {
        "lone": plan["comparison"]["lone"],
        "adjacent_pair": plan["comparison"]["adjacent_pair"],
        "two_earlier": [1, 1, 0],
    }
    results = {}
    for name, history in patterns.items():
        records = []
        for (_, _, pace, aci) in FAMILIES.values():
            for minute, flag in zip(source_minutes, [*history, 0], strict=True):
                shared = dict(issue_ns=minute * MIN, center_kw=center, adaptive_scale_kw=1,
                              observed_kw=center + flag * high_error)
                records.append(dict(shared, method=aci, seed=0, lower_kw=center-1, upper_kw=center+1))
                for seed in SEEDS:
                    records.append(dict(shared, method=pace, seed=seed, lower_kw=center-2, upper_kw=center+2))
        issued = matched(pd.DataFrame(records), "Aalborg", {})
        last = [row for row in issued if row["issue_ns"] == source_minutes[-1] * MIN]
        assert {row["family"] for row in last} == set(FAMILIES)
        for row in last:
            assert row["status"] == "ok" and row["width_ratio"] == 2
            assert [row[f"source_{i}_ns"] for i in (1, 2, 3)] == [minute * MIN for minute in source_minutes[:-1]]
            for threshold in thresholds:
                assert [int(row[f"relative_error_{i}"] > threshold) for i in (1, 2, 3)] == history
        results[name] = {"oldest_to_newest": history, "current_width_ratio": last[0]["width_ratio"]}
    return results


if __name__ == "__main__":
    print(json.dumps(check(), indent=2))
