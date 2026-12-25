"""Rerun the frozen controlled experiments and compare the output with the stored results.

The launcher uses only the standard library and requires Python 3.10 or newer on Windows.
A run takes about 30 to 90 minutes on one CPU core. All output goes to a new folder,
regenerated_results/controlled_experiments_<time>. The original files and stored results stay unchanged.

    python rerun_experiments.py [--repository DIR] [--software DIR]

By default, the repository root is the parent of this script's directory, and the software is in
REWIND_software/ at the root. The script checks the Level A interpreter files and the locked numpy
wheel against the software index. The three result tables must match those in results/ byte for byte.
Only the running time may differ in summary.json.
"""
import argparse
import csv
import datetime
import hashlib
import json
import os
import shutil
import subprocess
import sys
import time
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
PLAN_SHA = "0624aeddb5cb109b37bddd1fd674aa2c095b8165edd17e715a31acdac125d810"
PROGRAM_SHA = "506275778283afc64e456e2d68729d6534086d456fb788379e33f2465b42a3be"
STUDY = {"source_code/interval_calibration/pace_tracker.py": "6996bc75f05fc55185cc091ab3c0cececfbcc1f5ac9ce59c9ba7d9eb57e4485c",
         "source_code/interval_calibration/german_matched_calibrators.py": "a47dbb49385e1a365f14f9920d2d8cca2b8ddd3f1a63a3dedd9194246cad378c",
         "reference_results/front_table.csv": "e5231f6df7af89416444263f045606c8e004adc8ea23ae96b0b92e6fcc1c86cf"}
SOFTWARE_INDEX = "85c92aaff4f52e6e257b41de48138ca75720e7d79915c68972577cf9bfc3b989"
NUMPY = ("wheels/numpy-2.3.5-cp312-cp312-win_amd64.whl", "86945f2ee6d10cdfd67bcb4069c1662dd711f7e2a4343db5cecec06b87cf31aa")
TABLES = ("census.csv", "offsets.csv", "streams.csv")


class Stop(Exception):
    pass


def need(ok, text):
    if not ok:
        raise Stop(text)


def sha(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def copy_checked(source, target, pin):
    target.parent.mkdir(parents=True, exist_ok=True)
    need(not target.exists(), "Already present: " + target.name)
    shutil.copyfile(source, target)
    need(sha(target) == pin, "A copied file differs from its fingerprint: " + source.name)


def child(command, env, log, cwd):
    """Run a program, show its output live and keep it in a log. Returns (exit code, text)."""
    lines = []
    with open(log, "ab") as record:
        process = subprocess.Popen([str(c) for c in command], cwd=str(cwd), env=env, stdin=subprocess.DEVNULL,
                                   stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        for raw in process.stdout:
            record.write(raw)
            record.flush()
            text = raw.decode("utf-8", "replace").rstrip()
            lines.append(text)
            print("   | " + text, flush=True)
        return process.wait(), "\n".join(lines)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--repository", dest="package", metavar="DIR", type=Path, default=HERE.parent)
    parser.add_argument("--software", metavar="DIR", type=Path, default=HERE.parent / "REWIND_software")
    opts = parser.parse_args()
    package, software = opts.package.resolve(), opts.software.resolve()
    plan, program = HERE / "plan" / "controlled_experiments_plan.md", HERE / "program" / "controlled_experiments.py"
    stored = HERE / "results"

    print("1. Fingerprints", flush=True)
    need(sha(plan) == PLAN_SHA, "The plan differs from the frozen plan")
    need(sha(program) == PROGRAM_SHA, "The program differs from the frozen program")
    for name, pin in STUDY.items():
        need(sha(package / Path(*name.split("/"))) == pin, "A study file differs: " + name)
    need(sha(software / "files.csv") == SOFTWARE_INDEX, "The software folder has a different index")
    with open(software / "files.csv", newline="", encoding="utf-8-sig") as f:
        index = {r["path"]: r["sha256"] for r in csv.DictReader(f)}
    need(index.get(NUMPY[0]) == NUMPY[1] and "py/python.exe" in index, "The software index lacks the interpreter or numpy")

    stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    run = package / "regenerated_results" / ("controlled_experiments_" + stamp)
    need(not run.exists(), "The run folder already exists; start again in a moment")
    runtime, code, log = run / "runtime", run / "code", run / "log.txt"
    interpreter = [p for p in index if p.startswith("py/")]
    longest = max(len(str(runtime / Path(*p.split("/")))) for p in interpreter)
    need(longest < 240, "The folder path is too long for the interpreter files (%d characters)" % longest)

    print("2. Private runtime (%d interpreter files and numpy)" % len(interpreter), flush=True)
    run.mkdir(parents=True)
    for rel in interpreter:
        copy_checked(software / Path(*rel.split("/")), runtime / Path(*rel.split("/")), index[rel])
    wheel = software / Path(*NUMPY[0].split("/"))
    need(sha(wheel) == NUMPY[1], "The numpy wheel differs from its fingerprint")
    libs = runtime / "libs"
    with zipfile.ZipFile(wheel) as z:
        for info in z.infolist():
            if info.is_dir() or info.filename.lower().endswith((".pyc", ".pyo")):
                continue
            parts = info.filename.split("/")
            if parts[0].endswith(".data") and len(parts) > 2 and parts[1] in ("purelib", "platlib"):
                parts = parts[2:]
            need(all(s not in ("", ".", "..") and ":" not in s and "\\" not in s for s in parts), "Unsafe wheel member")
            target = libs.joinpath(*parts)
            need(len(str(target)) < 250, "A numpy path is too long here")
            target.parent.mkdir(parents=True, exist_ok=True)
            with z.open(info) as source, open(target, "xb") as out:
                shutil.copyfileobj(source, out, 1 << 20)
    copy_checked(program, code / program.name, PROGRAM_SHA)
    for name, pin in STUDY.items():
        copy_checked(package / Path(*name.split("/")), code / name.split("/")[-1], pin)
    tmp = run / "tmp"
    tmp.mkdir()
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith(("PYTHON", "PIP_"))
           and k.upper() not in ("VIRTUAL_ENV", "__PYVENV_LAUNCHER__")}
    env.update(PYTHONDONTWRITEBYTECODE="1", PYTHONNOUSERSITE="1", PYTHONUTF8="1", OPENBLAS_NUM_THREADS="1",
               TEMP=str(tmp), TMP=str(tmp))
    base = [runtime / "py" / "python.exe", "-I", "-B", "-S", "-X", "utf8", code / program.name, "--libs", libs, "--code", code]
    if sys.platform == "win32":
        import ctypes
        ctypes.windll.kernel32.SetThreadExecutionState(0x80000000 | 0x00000001)     # keep the system awake

    print("3. Frozen experiments (progress every 50 streams)", flush=True)
    rc, text = child(base + ["--out", run / "result", "--mode", "frozen"], env, log, run)
    need(rc == 0, "The run did not finish (exit %s)" % rc)

    print("4. Comparison with the stored results", flush=True)
    ok = True
    for name in TABLES:
        same = sha(run / "result" / name) == sha(stored / name)
        ok &= same
        print("   %-12s %s" % (name, "identical" if same else "DIFFERENT"))
    new = json.loads((run / "result" / "summary.json").read_text(encoding="utf-8"))
    old = json.loads((stored / "summary.json").read_text(encoding="utf-8"))
    new["runtime"].pop("minutes"), old["runtime"].pop("minutes")
    same = new == old
    ok &= same
    print("   %-12s %s" % ("summary.json", "identical apart from the running time" if same else "DIFFERENT"))
    print("RESULT", "REPRODUCED" if ok else "NOT REPRODUCED")
    return 0 if ok else 1


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Stop as exc:
        print("STOP.", exc)
        print("RESULT NOT DONE")
        raise SystemExit(1)
    except Exception as exc:                                  # Limit the exception text to 300 characters.
        print("STOP. Unexpected problem:", type(exc).__name__, str(exc)[:300])
        print("RESULT NOT DONE")
        raise SystemExit(1)
