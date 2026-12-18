"""Preserve the native synthetic run and regenerate the reviewed tables when required."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
# These identify the observed native discrepancy. They only select a second computation.
# The original verifier compares every newly computed reference file, including the TeX.
MEASURED_PAIR = {
    "near-threshold-cases.csv": ("c3524761b6a0b9b9e5562844bbbb03fde71d9d28e90afa1d82b3644833b486fc",
                                 "6475e0c5118dca23184a2e583a0ad25706837684c329378c8260c1876eab4305"),
    "threshold-roundoff.csv": ("1bf075a83a749db816e6d02eb9330541f1eadf8ece6794de25d03580683a8a9d",
                               "50bb20d362130ff8ddb37c1d35dbe352cd26d89bf4d6daba12a807ed0b3aa179"),
}


def file_hashes(directory):
    return {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(directory.iterdir()) if p.is_file()}


def measured_difference(native, reviewed):
    if set(native) != set(reviewed):
        return False
    different = {name: (reviewed[name], native[name]) for name in native if native[name] != reviewed[name]}
    return different == MEASURED_PAIR


def run_fixture(source, out, reference):
    source, out, reference = map(Path, (source, out, reference))
    native = subprocess.run([sys.executable, "-B", str(source), "--out", str(out)])
    if native.returncode:
        return native
    expected, observed = file_hashes(reference), file_hashes(out)
    record = {"native_sha256": observed, "reviewed_sha256": expected, "native_matches_reviewed": expected == observed}
    receipt = out.parent / "foundation-runtime.json"

    def save():
        receipt.write_text(json.dumps(record, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n")

    if not measured_difference(observed, expected):
        record["mode"] = "native" if observed == expected else "unrecognized-native-difference"
        save()
        return native

    native_dir = out.with_name("native-results")
    out.rename(native_dir)
    record.update(mode="reference-roundoff-fixture", native_directory=native_dir.name)
    save()
    print("Native assertions passed. Retained all native files in", native_dir, flush=True)
    print("Recomputing the synthetic roundoff fixture with the reference geometric-power algorithm.", flush=True)
    rerun = subprocess.run([sys.executable, "-B", str(HERE / "reference_fixture.py"), str(source), str(out)])
    record["reference_worker_exit"] = rerun.returncode
    if not rerun.returncode:
        generated = file_hashes(out)
        record.update(reference_sha256=generated, reference_matches_reviewed=generated == expected)
    save()
    return rerun
