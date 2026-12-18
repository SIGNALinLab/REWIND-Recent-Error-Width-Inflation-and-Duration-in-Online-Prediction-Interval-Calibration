"""REWIND offline CPU calculation and comparison runner for the isolated trial."""
from __future__ import annotations
import argparse
import ast
import builtins
import contextlib
import csv
import gzip
import hashlib
import io
import json
import os
import re
import runpy
import shutil
import stat
import subprocess
import sys
import tempfile
from collections import Counter, defaultdict
from functools import wraps
from pathlib import Path, PurePosixPath, PureWindowsPath

MAX_BLOCK = 1024 * 1024
MATH_SAVED = ("german_history", "comparator_flags", "aalborg_endpoints")
MATH_PRINTS = (("article", "rewind_article", None), ("supplement", "rewind_supplement", None))


class Mismatch(Exception):
    pass


def need(ok, msg):
    if not ok:
        raise Mismatch(msg)


def checked_math_inputs(base):
    base = Path(base).resolve()
    area = Path(__file__).resolve().parent
    need(base == area / "tree", "Unexpected study root")
    index = read_json(area / "records.json")
    members = {p: pin for entry in index.values() for p, pin in entry["leaves"].values()}
    declared = list(load_csv(base / "archived_outputs/checksums.csv"))
    need(len(declared) == len(members) == 464 and
         {r["path"]: r["sha256"] for r in declared} == members, "Input checksums disagree with the read map")
    return {name: ReportRecords(base, index, name) for name in MATH_SAVED}


def selected_math_archive(record):
    need(isinstance(record, ReportRecords) and record.name in MATH_SAVED, "Unregistered dataset")
    return record


MATH_RUNS = {'m_duration': ('duration', '--out', 'results'), 'm_study': ('study', '--inputs', '@records', '--out', 'results'), 'm_audit': ('audit', '--inputs', '@records', '--results', 'results'), 'm_effective_levels': ('effective_levels', '--out', 'results'), 'm_barber_changepoints': ('barber_changepoints', '--out', 'results'), 'm_adjacency': ('adjacency', '--results', 'results'), 'm_weight_theory': ('weight_theory', '--results', 'results', '--out', 'report'), 'm_study_box': ('study_box', '--results', 'results'), 'm_exhibits': ('exhibits', '--results', 'results', '--out', 'report'), 'm_verify_review': ('verify_review', '--inputs', '@records', '--results', 'results', '--out', 'qa/review-checks.json'), 'm_endpoint_scores': ('endpoint_scores', '--inputs', '@records', '--out', 'article/evidence'), 'm_distributional': ('distributional_tests', '--output', 'proof-tests/distributional-results.json')}
PROOF_MODES = ('proof_native', 'proof_reference', 'proof_values')


def digest(path):
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(MAX_BLOCK), b""):
            h.update(block)
    return h.hexdigest()


def write_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent,
                                     delete=False) as f:
        tmp = Path(f.name)
        try:
            json.dump(data, f, sort_keys=True, ensure_ascii=True, indent=2)
            f.write("\n")
        except BaseException:
            f.close()
            tmp.unlink(missing_ok=True)
            raise
    try:
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


def read_json(path):
    return json.loads(path.read_bytes())


def csv_rows(path, columns, rows):
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(columns)
        writer.writerows(rows)


def safe_rel(value):
    win = PureWindowsPath(value)
    parts = value.split("/")
    if (win.drive or win.root or "\\" in value or any(
        not p or p in (".", "..") or p.endswith((".", " ")) or
        PureWindowsPath(p).is_reserved() or re.search(r'[\x00-\x1f:*?"<>|]', p) for p in parts
    )):
        raise ValueError("Unsafe inventory member: " + repr(value))
    return Path(*PurePosixPath(value).parts)


def forbid_links(path):
    for item in (path, *path.parents):
        try:
            info = item.lstat()
        except FileNotFoundError:
            continue
        if stat.S_ISLNK(info.st_mode) or getattr(info, "st_file_attributes", 0) & 0x400:
            raise ValueError("A path traverses a file link or reparse point: " + str(item))


def plain_files(base):
    def propagate(error):
        raise error
    forbid_links(base)
    if not base.is_dir():
        raise FileNotFoundError("Missing directory: " + str(base))
    for parent, dirs, files in os.walk(base, onerror=propagate):
        dirs.sort()
        for name in dirs:
            item = Path(parent) / name
            info = item.lstat()
            if stat.S_ISLNK(info.st_mode) or getattr(info, "st_file_attributes", 0) & 0x400:
                raise ValueError("Linked directory: " + str(item))
        for name in sorted(files):
            item = Path(parent) / name
            info = item.lstat()
            if not stat.S_ISREG(info.st_mode) or getattr(info, "st_file_attributes", 0) & 0x400:
                raise ValueError("Non-regular file: " + str(item))
            yield item


def canonical(value):
    s = os.path.abspath(os.fsdecode(value))
    if s.startswith("\\\\?\\UNC\\"):
        s = "\\\\" + s[8:]
    elif s.startswith("\\\\?\\"):
        s = s[4:]
    return os.path.normcase(os.path.normpath(s))


def beneath(path, root):
    return path == root or path.startswith(root.rstrip(os.sep) + os.sep)


def open_mode(mode):
    if isinstance(mode, str):
        return "read-write" if "+" in mode else "write" if any(k in mode for k in "wax") else "read"
    if mode & os.O_RDWR:
        return "read-write"
    return "write" if mode & (os.O_CREAT | os.O_WRONLY | os.O_TRUNC) else "read"


def stream_digest(stream, copy=None):
    h = hashlib.sha256()
    total = 0
    for block in iter(lambda: stream.read(MAX_BLOCK), b""):
        total += len(block)
        h.update(block)
        if copy is not None:
            copy.write(block)
    return h.hexdigest(), total


def load_csv(path):
    with path.open("r", encoding="utf-8-sig", newline="") as stream:
        yield from csv.DictReader(stream)


def sha_bytes(data):
    return hashlib.sha256(data).hexdigest()


def text_pin(text):
    return sha_bytes(text.encode("utf-8"))


def tex_output_check(path):
    """Inspect the actual bytes without converting, repairing or rewriting them."""
    payload = path.read_bytes()
    stats = {"bytes": len(payload), "sha256": sha_bytes(payload), "lf": payload.count(b"\n"),
             "crlf": payload.count(b"\r\n"), "cr": payload.count(b"\r"), "final_lf": payload.endswith(b"\n")}
    if stats["cr"] or not stats["final_lf"]:
        raise ValueError("Incorrect TeX line endings in " + path.name + ". " + repr(stats))
    return stats


class ReportRecords:
    """Read a selected tree by its original member names, including the original traversal order."""
    def __init__(self, root, index, name):
        self.root, self.index, self.name = root, index, name
        self.container = index[name]
        self.archive_sha256 = self.container["pin"]

    def __enter__(self):
        return self

    def __exit__(self, *unused):
        return False

    def child(self, name):
        safe_rel(name)
        return ReportRecords(self.root, self.index, self.name + "!/" + name)

    def namelist(self):
        return list(self.container["children"]) + list(self.container["leaves"])

    def open(self, name):
        safe_rel(name)
        path, pin = self.container["leaves"][name]
        file = self.root / safe_rel(path)
        if digest(file) != pin:
            raise ValueError("Staged record changed: " + self.name + "!/" + name)
        return file.open("rb")

    def read(self, name):
        with self.open(name) as stream:
            return stream.read()


def math_reporting(area, out, fresh=False):
    root = area / "view"
    data = out / "replay" if fresh else root
    sys.path.insert(0, str(root / "code"))
    for name, args in (("article_values", ["--results", data / "results", "--extra", data / "article/evidence",
                                          "--out", out / "article"]),
                       ("distributional_supplement", ["--tests", data / "proof-tests/distributional-results.json",
                                                       "--regimes", data / "results/initial-moment-regimes.json",
                                                       "--tables", data / "results", "--out", out / "supplement"])):
        program = root / "code" / (name + ".py")
        sys.argv = [str(program), *map(str, args)]
        runpy.run_path(str(program), run_name="__main__")
    if fresh:
        return {"source": "Fresh staged interval analysis, endpoint comparisons and distributional tests."}
    return {"source": "Staged saved study outputs and saved synthetic results. Upstream reruns remain open."}


def math_print_worker(area, out):
    functions = runpy.run_path(str(area / "number_check.py"), run_name="number_check")
    checked = {}
    for label, stem, _ in MATH_PRINTS:
        rel = Path("manuscript") / ("supplement" if label == "supplement" else "") / (stem + ".pdf")
        target = out / (label + "_numbers.csv")
        origins = out / label / "value-origins.csv"
        reviewed = area / "reviewed" / rel.name
        normal = area / "clean" / rel
        tagged = area / "tagged" / rel
        report = functions["manifest"](reviewed, normal, tagged, origins, target, document=label)
        if report["failed_rows"] or report["unlocated_generated_origins"]:
            raise ValueError("Numeral or missing value origin in " + stem + ": " + repr(report)[:400])
        second = functions["check"](normal, target, origins)
        if second["failed_rows"] or second["numeric_occurrences"] != report["numeric_occurrences"]:
            raise ValueError("Independent printed-number verification differs in " + stem)
        checked[label] = report
    root = area / "edition"
    checker = runpy.run_path(str(root / "audit/verify_citations_and_abstract.py"), run_name="_publication_checks")
    try:
        review = checker["verify_publication"](root, out / "article/value-origins.csv",
             area / "clean/manuscript/rewind_article.pdf",
             area / "clean/manuscript/supplement/rewind_supplement.pdf",
             area / "reviewed/rewind_article.pdf")
    except ValueError as exc:
        write_json(out / "edition_result.json", dict(status="FAIL", reason=str(exc)))
        raise
    write_json(out / "edition_result.json", review)
    return checked


@contextlib.contextmanager
def math_text_outputs(out):
    """Use the original LF policy only for newly computed outputs."""
    root = canonical(out)
    def redirect(original):
        @wraps(original)
        def opened(file, mode="r", buffering=-1, encoding=None, errors=None, newline=None, *args, **kwargs):
            if (newline is None and "b" not in mode and any(c in mode for c in "wax") and
                    isinstance(file, (str, bytes, os.PathLike)) and beneath(canonical(file), root)):
                newline = "\n"
            return original(file, mode, buffering, encoding, errors, newline, *args, **kwargs)
        return opened
    old = (builtins.open, io.open, Path.open)
    try:
        # Path.open dispatch differs across driver and captured interpreter
        # versions. Apply the same output policy at each public entry point.
        builtins.open, io.open, Path.open = (redirect(op) for op in old)
        yield
    finally:
        builtins.open, io.open, Path.open = old


def check_plot_runtime(area, mode):
    import importlib.metadata as metadata
    libs = area / "libs"
    import matplotlib
    import fontTools
    from fontTools import subset
    if (matplotlib.__version__ != "3.10.8" or fontTools.__version__ != "4.61.1" or
            subset.Options().name_IDs != list(range(7)) or
            any(not Path(m.__file__).resolve().is_relative_to(libs) for m in (matplotlib, fontTools, subset))):
        raise ValueError("The plotting or font subsetting dependency changed.")
    # On Windows use only Matplotlib's own font files. Do not index the
    # user's registered fonts or consume an existing font cache.
    import winreg
    original_key = winreg.OpenKey
    def local_fonts(key, sub_key, *args, **kwargs):
        if str(sub_key).lower().endswith("\\currentversion\\fonts"):
            raise FileNotFoundError("System font enumeration is outside this trial.")
        return original_key(key, sub_key, *args, **kwargs)
    try:
        winreg.OpenKey = local_fonts
        from matplotlib import font_manager
    finally:
        winreg.OpenKey = original_key
    font = Path(font_manager.findfont("DejaVu Sans", fallback_to_default=False)).resolve()
    if not font.is_relative_to(libs / "matplotlib/mpl-data/fonts"):
        raise ValueError("The bundled DejaVu Sans face was not selected.")
    return {"matplotlib": matplotlib.__version__, "fonttools": fontTools.__version__, "font_sha256": digest(font)}


def analysis_program(area, mode):
    if mode == "proof_native":
        return area / "view/proof-tests/code/synthetic_tests.py"
    if mode == "proof_reference":
        return area / "view/foundation/reference_fixture.py"
    if mode == "proof_values":
        return area / "view/proof-tests/code/render_values.py"
    folder = "proof-tests/code" if mode == "m_distributional" else "code"
    leaf = "verify_german_source_ages" if mode == "m_audit" else MATH_RUNS[mode][0]
    return area / "view" / folder / (leaf + ".py")


def execute_analysis_script(program):
    try:
        runpy.run_path(str(program), run_name="__main__")
    except SystemExit as exc:
        if exc.code is not None and exc.code != 0:
            raise RuntimeError(program.name + " returned an unsuccessful status " + str(exc.code)) from exc


def analysis_worker(area, out, mode):
    sys.modules["_trial_records"] = sys.modules[__name__]
    if mode == "fresh_values":
        with math_text_outputs(out):
            report = math_reporting(area, out, fresh=True)
        review = area / "view/audit/verify_saved_evidence.py"
        target = out / "saved_evidence_recheck.json"
        sys.argv = [str(review), "--output", str(target)]
        try:
            execute_analysis_script(review)
        except AssertionError as exc:
            write_json(out / "saved_check_failure.json", {"reason":"The original arithmetic checks disagreed."})
            raise
        if not target.is_file():
            raise RuntimeError("Missing arithmetic check receipt")
        return report
    program = analysis_program(area, mode)
    sys.path.insert(0, str(program.parent))
    record = {"script": program.relative_to(area).as_posix(), "script_sha256": digest(program)}
    if mode == "proof_values":
        sys.argv = [str(program), "--results", str(area / "view/proof-tests/results"),
                    "--tex", str(out / "foundation/theory-values.tex")]
        with math_text_outputs(out):
            execute_analysis_script(program)
        return record
    if mode in PROOF_MODES:
        source = analysis_program(area, "proof_native")
        target = out / "foundation" / mode
        sys.argv = [str(program), "--out" if mode == "proof_native" else str(source), str(target)]
        with math_text_outputs(out):
            execute_analysis_script(program)
        return record
    if mode == "m_distributional":
        sys.path.insert(1, str(area / "view/code"))
    def argument(s):
        if s == "@records":
            return str(area / "tree")
        return s if s.startswith("--") else str(out / "replay" / safe_rel(s))
    sys.argv = [str(program), *map(argument, MATH_RUNS[mode][1:])]
    with math_text_outputs(out):
        if mode in ("m_weight_theory", "m_exhibits", "m_effective_levels", "m_verify_review",
                    "m_study_box", "m_distributional"):
            record["renderer"] = check_plot_runtime(area, mode)
        execute_analysis_script(program)
    return record


def runtime_frames():
    """Keep call locations only. Never serialize arguments, locals or absolute paths."""
    frame = sys._getframe(2)
    names = []
    try:
        for _ in range(42):
            if frame is None:
                break
            module = frame.f_globals.get("__name__", "")
            if not isinstance(module, str) or not re.fullmatch(r"[A-Za-z0-9_.]{1,120}", module):
                module = "other"
            name = frame.f_code.co_name
            if not re.fullmatch(r"[A-Za-z0-9_<>]{1,100}", name):
                name = "other"
            if not module.startswith(("importlib._bootstrap", "_frozen_importlib")):
                names.append(f"{module}.{name}:{frame.f_lineno}")
            frame = frame.f_back
            if len(names) == 14:
                break
    finally:
        del frame
    return names


def windows_version_text(get_version):
    info = get_version()
    fields = getattr(info, "platform_version", None) or info[:3]
    if len(fields) != 3 or any(type(n) is not int or n < 0 for n in fields) or not fields[0]:
        raise ValueError("Invalid Windows version from the local interpreter.")
    return ".".join(str(n) for n in fields)


@contextlib.contextmanager
def in_process_windows_version(module, get_version, details):
    """Replace only platform's shell-based version lookup inside this worker.

    CPython can try three shell commands when a dependency asks for machine
    information. Supply the OS build from the same native Windows data used
    by its fallback. No process is started or granted an exception.
    """
    original = getattr(module, "_syscmd_ver", None)
    details["shell_version_helper_present"] = callable(original)
    if not callable(original):
        yield
        return

    @wraps(original)
    def lookup(system="", release="", version="", supported_platforms=("win32", "win16", "dos")):
        if "win32" not in supported_platforms:
            return system, release, version
        numeric = windows_version_text(get_version)
        details["version_queries"].append({"method": "sys.getwindowsversion", "callers": runtime_frames()})
        return system, release, numeric

    module._syscmd_ver = lookup
    try:
        yield
    finally:
        module._syscmd_ver = original


def reject_worker_operation(event, blocked, details):
    blocked.append(event)
    frames = runtime_frames()
    details["denied_operations"].append({"event": event, "callers": frames})
    raise PermissionError("The reporting trial blocked " + event + " in " + " > ".join(frames[:6]))


def reporting_worker(mode):
    # Executed only by the captured interpreter inside a new temporary area.
    # No source tree, alternate interpreter or user site on its search path.
    area = Path(__file__).resolve().parent
    out = area / "out"
    if (Path.cwd().resolve() != area or not (area / "tree").is_dir() or
            sys.version_info[:2] != (3, 12) or sys.flags.optimize or not sys.flags.isolated or
            not sys.flags.no_site or Path(sys.executable).resolve() != area / "py/python.exe"):
        raise ValueError("Reporting worker needs the isolated, unoptimized, staged Python 3.12.")
    sys.path[:] = [s for s in sys.path if s and beneath(canonical(s), canonical(area / "py"))]
    scientific = area / "libs"
    sys.path.append(str(scientific))
    fresh_math = mode in MATH_RUNS or mode == "fresh_values" or mode in PROOF_MODES
    if fresh_math:
        allowed_records = {("tree/" + leaf[0]).casefold() for node in read_json(area / "records.json").values()
                           for leaf in node["leaves"].values()}
        if len(allowed_records) != 464:
            raise ValueError("The Mathematics worker needs 464 distinct archived input paths.")
        allowed_records.add("tree/archived_outputs/checksums.csv")
    root = canonical(area)
    writable = [canonical(p) for p in (out, area / "tmp", area / "plot-cache")]
    excluded = canonical(os.devnull)
    events = Counter()
    blocked = []
    details = {"version_queries": [], "denied_operations": [], "mode": mode}
    def guard(event, args):
        if event in ("socket.connect", "socket.getaddrinfo", "socket.sendto", "socket.bind",
                     "subprocess.Popen", "os.system", "os.startfile", "os.exec", "os.spawn",
                     "_winapi.CreateProcess", "os.posix_spawn"):
            reject_worker_operation(event, blocked, details)
        if event != "open" or not args or isinstance(args[0], int):
            return
        path = canonical(args[0])
        if path == excluded:
            return
        op = open_mode(args[1] if args[1] is not None else args[2])
        if not beneath(path, root):
            blocked.append("external file " + text_pin(path)[:16])
            raise PermissionError("The reporting trial blocked a file outside its temporary area.")
        relative = os.path.relpath(path, root).replace("\\", "/")
        if (op == "read" and relative.startswith("tree/") and
                (not fresh_math or relative not in allowed_records or mode in PROOF_MODES)):
            blocked.append("unexpected reference read " + relative)
            raise PermissionError("The analysis tried to read an unstated reference: " + relative)
        if op != "read" and not any(beneath(path, p) for p in writable):
            blocked.append("write " + relative)
            raise PermissionError("Unexpected write in reporting trial: " + relative)
        events[op, relative] += 1
    sys.addaudithook(guard)
    runtime = contextlib.ExitStack()
    try:
        if fresh_math:
            import platform
            if not Path(platform.__file__).resolve().is_relative_to(area / "py"):
                raise ValueError("The platform helper came from outside the isolated Python runtime.")
            runtime.enter_context(in_process_windows_version(platform, sys.getwindowsversion, details))
        import numpy as np
        import pandas as pd
        modules = [np, pd]
        if mode in ("mathematics", "printed"):
            import pymupdf
            modules.append(pymupdf)
        expected = ("2.3.5", "2.2.3")
        if ((np.__version__, pd.__version__) != expected or
                any(not beneath(canonical(m.__file__), canonical(scientific)) for m in modules)):
            raise ValueError("Reporting libraries differ from the study runtime.")
        if mode in ("mathematics", "printed") and pymupdf.VersionBind != "1.26.6":
            raise ValueError("Mathematics PDF library version changed.")
        if fresh_math:
            result = analysis_worker(area, out, mode)
        else:
            worker = {"mathematics": math_reporting, "printed": math_print_worker}[mode]
            result = worker(area, out)
        files = ()
        if mode in ("mathematics", "fresh_values"):
            files = ("article/results.tex", "supplement/results.tex", "supplement/derived-tables.tex")
        elif mode == "m_exhibits":
            files = ("replay/report/numbers.tex",)
        elif mode == "proof_values":
            files = ("foundation/theory-values.tex",)
        if files:
            result["tex_outputs"] = {rel: tex_output_check(out / rel) for rel in files}
        if blocked:
            first = details["denied_operations"][:1]
            caller = " > ".join(first[0]["callers"][:6]) if first else "file guard"
            raise PermissionError(f"{len(blocked)} blocked attempts. First event {blocked[0]} in {caller}. "
                                  f"See {mode}_runtime.json and {mode}_blocked.json.")
        if fresh_math:
            result["native_version_queries"] = len(details["version_queries"])
        result["numpy_pandas"] = list(expected)
        result["output_policy"] = ("Original LF policy for new Mathematics outputs. Explicit CSV settings preserved."
                                   if fresh_math else "Explicit LF in TeX writers. Original settings for CSV and JSON.")
        write_json(out / (mode + ".json"), result)
    finally:
        runtime.close()
        csv_rows(out / (mode + "_opens.csv"), ("mode", "file", "count"),
                 ((op, name, count) for (op, name), count in sorted(events.items())))
        write_json(out / (mode + "_runtime.json"), details)
        write_json(out / (mode + "_blocked.json"), blocked)


def analysis_bytes(path):
    # Same comparison as numerical_record in the reviewed source workflow.
    if path.suffix == ".gz":
        with gzip.open(path, "rb") as f:
            return stream_digest(f)
    return digest(path), path.stat().st_size


def analysis_comparisons(directory, targets, report):
    actual = {p.relative_to(directory).as_posix(): p for p in plain_files(directory)}
    rows, differences = [], []
    for name in sorted(set(actual) | set(targets)):
        expected = analysis_bytes(targets[name]) if name in targets else ("", "")
        current = analysis_bytes(actual[name]) if name in actual else ("", "")
        state = ("unexpected" if name not in targets else "missing" if name not in actual else
                 "matched" if expected == current else "different")
        if state != "matched":
            differences.append(name)
        rows.append((name, "gzip payload" if name.endswith(".gz") else "file bytes",
                     expected[0], expected[1], current[0], current[1], state))
    csv_rows(report, ("output", "basis", "expected_sha256", "expected_bytes",
                      "fresh_sha256", "fresh_bytes", "comparison"), rows)
    if differences or not targets:
        raise ValueError("Analysis output discrepancies in " + report.name + ": " + ", ".join(differences))
    return len(rows)


def proof_route(expected, native, pair):
    if not expected or set(native) != set(expected):
        raise ValueError("The synthetic suite produced an incomplete or unexpected result set.")
    differences = {name: (expected[name], native[name]) for name in expected if expected[name] != native[name]}
    if not differences:
        return "native"
    if differences == pair and set(pair) == {"near-threshold-cases.csv", "threshold-roundoff.csv"}:
        return "reference-roundoff-fixture"
    raise ValueError("Unrecognized native proof discrepancy: " + ", ".join(sorted(differences)))


def validate_proof_statements(rows):
    names = [row.get("test", "") for row in rows]
    if (len(names) != 17 or len(set(names)) != 17 or
            any(not re.fullmatch(r"test_R[1-7]_\w+", n or "") for n in names)
            or {n.split("_")[1] for n in names} != {"R" + str(n) for n in range(1, 8)}
            or any(row.get("status") != "PASS" or row.get("detail") != "" for row in rows)):
        raise ValueError("The matched proof report must contain all 17 passing synthetic tests for R1 through R7.")
    return len(names)



def stage_file(source, target, expected):
    target.parent.mkdir(parents=True, exist_ok=True)
    with source.open("rb") as f, target.open("xb") as g:
        h, length = stream_digest(f, g)
    need(h == expected == digest(target) and target.stat().st_size == length, "Unexpected input " + target.name)


def verify_payload(tree):
    records = list(load_csv(tree / "FILE_MANIFEST.csv"))
    listed = {r["path"]: r["sha256"] for r in records}
    actual = {f.relative_to(tree).as_posix(): digest(f) for f in plain_files(tree)
              if f != tree / "FILE_MANIFEST.csv"}
    need(len(records) == len(listed) and actual == listed, "Trial payload differs from its manifest")
    for scope in ("archived_outputs", "reference_results"):
        register = scope + "/checksums.csv"
        required = {p: h for p, h in actual.items() if p.startswith(scope + "/") and p != register}
        entries = list(load_csv(tree / register))
        need(len(required) == len(entries) and required == {r["path"]: r["sha256"] for r in entries}
             and all((tree / safe_rel(r["path"])).stat().st_size == int(r["bytes"]) for r in entries),
             "Incomplete scoped checksum register " + scope)
    return listed


def install_views(tree, area, config, payload):
    view = area / "view"
    for leaf, path in config["views"].items():
        need(not path.startswith(("reference_results/", "archived_outputs/")), "Reference exposed to a calculation")
        stage_file(tree / safe_rel(path), view / safe_rel(leaf), payload[path])
    source_rows = list(load_csv(tree / config["theory_sources"]))
    need(len({r["module"] for r in source_rows}) == len(source_rows) == 8, "Wrong theory source count")
    pins = []
    for r in source_rows:
        key = "proof-tests/original/" + r["module"]
        h = digest(view / safe_rel(key))
        need(r["path"] == config["views"][key] and h == r["sha256"] == payload[r["path"]],
             "Theory implementation changed " + key)
        pins.append((r["module"], h))
    # This is generated from the eight actual temporary inputs. It contains
    # neither archive locations nor references to absent implementation files.
    csv_rows(view / "proof-tests/original/sources.csv", ("file", "sha256"), pins)
    register = "input_data/protocol/study_records.json"
    stage_file(tree / register, area / "records.json", payload[register])


def launch(area, mode):
    out = area / "out"
    print("CPU worker", mode, flush=True)
    cmd = [sys.executable, "-I", "-B", "-S", "-X", "utf8", str(area / "calculation_worker.py"), "--reporting-worker", mode]
    with (area / "logs" / (mode + "_worker.log")).open("wb") as stream:
        rc = subprocess.run(cmd, cwd=area, executable=sys.executable, stdin=subprocess.DEVNULL, stdout=stream, stderr=subprocess.STDOUT,
                            timeout=7200 if mode in MATH_RUNS else 1800).returncode
    if rc:
        raise RuntimeError(mode + " returned " + str(rc) + ". See the worker diagnostics.")
    detail = read_json(out / (mode + "_runtime.json"))
    need(detail["mode"] == mode and not detail["denied_operations"] and
         not read_json(out / (mode + "_blocked.json")), "Blocked operation in " + mode)
    reads = {r["file"] for r in load_csv(out / (mode + "_opens.csv")) if r["mode"] == "read"}
    need(reads and any(p.startswith("view/") for p in reads), "Missing worker trace " + mode)
    required = set()
    if mode == "fresh_values":
        required.update(("view/reference/benchmark.py", "view/reference/source_data.py", "view/qa/review-checks.json",
                         "out/replay/results/study-summary.json", "out/replay/article/evidence/score-summary.csv",
                         "out/replay/proof-tests/distributional-results.json", "out/replay/results/initial-moment-regimes.json"))
    else:
        required.add(analysis_program(area, mode).relative_to(area).as_posix().casefold())
    if mode in ("proof_reference", "proof_native"):
        required.update(("view/proof-tests/code/synthetic_tests.py", "view/proof-tests/code/fixtures.py",
                         "view/proof-tests/original/sources.csv"))
        if mode == "proof_reference":
            required.update(("view/foundation/reference_power.py", "view/foundation/svml-power-table.bin"))
    elif mode == "proof_values":
        required.update("view/proof-tests/results/" + n for n in
                        ("test-results.csv", "test-details.json", "fixed-seed-initialization.csv",
                         "initialization-law.csv", "threshold-roundoff.csv"))
    elif mode == "m_distributional":
        required.add("view/code/gaussian_tail.py")
    elif mode in MATH_RUNS and "--inputs" in MATH_RUNS[mode]:
        required.update(("records.json", "tree/archived_outputs/checksums.csv"))
    need(not (required - reads), "Missing worker reads " + mode + " " + repr(sorted(required - reads)))
    return reads


def proofs(tree, area, config, payload):
    base = area / "out/foundation"
    base.mkdir()
    runner = area / "view/foundation/foundation_runner.py"
    tree_ast = ast.parse(runner.read_text(encoding="utf-8"))
    pair, = [ast.literal_eval(a.value) for a in tree_ast.body if isinstance(a, ast.Assign) and
             any(isinstance(t, ast.Name) and t.id == "MEASURED_PAIR" for t in a.targets)]
    targets = {name: tree / safe_rel(dest) for name, dest in config["proof_results"].items()}
    expected = {name: digest(p) for name, p in targets.items()}
    need(len(expected) == 8 and all(expected[k] == hashes[0] for k, hashes in pair.items()),
         "Wrong proof comparison controls")
    launch(area, "proof_native")
    native = {p.relative_to(base / "proof_native").as_posix(): digest(p) for p in plain_files(base / "proof_native")}
    csv_rows(area / "out/native_proof_hashes.csv", ("name", "expected", "observed"),
             ((k, expected.get(k, ""), native.get(k, "")) for k in sorted(set(expected) | set(native))))
    try:
        route = proof_route(expected, native, pair)
        validate_proof_statements(list(load_csv(base / "proof_native/test-results.csv")))
    except ValueError as exc:
        raise Mismatch(str(exc)) from exc
    # Always run the separate reference computation. Never fill a missing
    # output from a saved result, even if the native run agrees exactly.
    launch(area, "proof_reference")
    output = base / "proof_reference"
    trace_path = base / "reference-weights.json"
    trace = read_json(trace_path)
    need(trace["fixtures"] == len(trace["power_calls"]) == 12 and
         set(trace["power_calls"]) == set(trace["geometric_weight_sha256"]) and
         all(i == 2 for i in trace["power_calls"].values()) and digest(trace_path) == config["reference_trace"],
         "Changed reference power trace")
    try:
        matched = analysis_comparisons(output, targets, area / "out/proof_comparisons.csv")
        statements = validate_proof_statements(list(load_csv(output / "test-results.csv")))
    except ValueError as exc:
        raise Mismatch(str(exc)) from exc
    for leaf, name in config["supply"].items():
        stage_file(output / name, area / "view" / safe_rel(leaf), expected[name])
    launch(area, "proof_values")
    need(digest(base / "theory-values.tex") == payload[config["theory_values"]], "Proof value TeX changed")
    return dict(native_rule=route, statement_count=statements, matched_files=matched,
                fixtures=trace["fixtures"], regenerated_theory_values=True)


def calculations(tree, area, config, payload):
    out = area / "out"
    replay = out / "replay"
    for name in ("results", "report", "qa", "proof-tests"):
        (replay / name).mkdir(parents=True)
    expected = {k: set(v) for k, v in config["consumers"].items()}
    observed = defaultdict(set)
    for mode in MATH_RUNS:
        for path in launch(area, mode):
            if path.startswith("tree/") and path != "tree/archived_outputs/checksums.csv":
                observed[path[5:]].add(MATH_RUNS[mode][0])
    csv_rows(out / "input_readers.csv", ("path", "expected", "observed", "matched"),
             ((name, " | ".join(sorted(expected.get(name, ()))), " | ".join(sorted(observed.get(name, ()))),
               expected.get(name) == observed.get(name)) for name in sorted(set(expected) | set(observed))))
    need(len(observed) == 464 and expected == observed, "Archived input readers differ from the reviewed analysis")
    controls = {n: tree / safe_rel(p) for n, p in config["references"].items()}
    try:
        count = analysis_comparisons(replay, controls, out / "calculation_comparisons.csv")
    except ValueError as exc:
        raise Mismatch(str(exc)) from exc
    need(count == 47, "Incomplete analysis result set")
    shift = "qa/review-checks.json"
    stage_file(replay / shift, area / "view" / shift, payload[config["references"][shift]])
    launch(area, "fresh_values")
    if read_json(out / "saved_evidence_recheck.json") != read_json(tree / "reference_results/verification/saved_evidence_recheck.json"):
        raise Mismatch("Arithmetic recheck differs from its original reference")
    for name, pins in read_json(tree / "audit/figure_verification.json").items():
        if digest(replay / "report" / safe_rel(name)) != pins["regenerated_sha256"]:
            raise Mismatch("Different regenerated figure " + name)
    checks = []
    for name, path in config["publication"].items():
        observed_hash = digest(out / safe_rel(name))
        checks.append((name, payload[path], observed_hash, observed_hash == payload[path]))
    csv_rows(out / "generated_values.csv", ("file", "expected", "regenerated", "matched"), checks)
    need(len(checks) == 5 and all(r[3] for r in checks), "Published values or their origins changed")
    try:
        analysis_comparisons(replay, controls, out / "post_reporting_comparisons.csv")
    except ValueError as exc:
        raise Mismatch(str(exc)) from exc
    return dict(input_readers=len(observed), calculations=len(MATH_RUNS), outputs=count, publication_files=len(checks))


def run_cpu():
    parser = argparse.ArgumentParser(allow_abbrev=False)
    parser.add_argument("--level", choices=("A",), required=True)
    parser.add_argument("--check", action="store_true", required=True)
    parser.parse_args()
    tree = Path(__file__).resolve().parent
    area = tree.parent
    out = area / "out"
    if (Path.cwd().resolve() != area or tree.name != "tree" or
            Path(sys.executable).resolve() != area / "py/python.exe" or sys.version_info[:2] != (3, 12)
            or not sys.flags.no_site or not sys.flags.isolated or not sys.flags.dont_write_bytecode):
        raise RuntimeError("This CPU trial must use its isolated runtime")
    root = canonical(area)
    opens = Counter()
    blocked = []
    def guard(event, args):
        if event in ("socket.connect", "socket.getaddrinfo", "socket.sendto", "socket.bind",
                     "os.system", "os.startfile", "os.exec", "os.spawn", "os.posix_spawn"):
            blocked.append(event)
            raise PermissionError(event)
        if event == "subprocess.Popen":
            if (canonical(args[0]) != canonical(sys.executable) or not args[2] or canonical(args[2]) != root
                    or "--reporting-worker" not in str(args[1])):
                blocked.append("unexpected child")
                raise PermissionError("Unexpected child process")
        if event != "open" or not args or isinstance(args[0], int):
            return
        p = canonical(args[0])
        if p == canonical(os.devnull):
            return
        if not beneath(p, root):
            blocked.append("external file " + text_pin(p)[:16])
            raise PermissionError("Controller attempted an external open")
        op = open_mode(args[1] if args[1] is not None else args[2])
        if op != "read" and not any(beneath(p, canonical(area / d)) for d in ("out", "view", "logs", "tmp")):
            if p != canonical(area / "records.json"):
                blocked.append("write outside output directories")
                raise PermissionError("Unexpected write during trial")
        opens[op, os.path.relpath(p, root).replace("\\", "/")] += 1
    sys.addaudithook(guard)
    try:
        payload = verify_payload(tree)
        need(digest(area / "calculation_worker.py") == payload["run_all.py"], "Worker identity mismatch")
        config = read_json(tree / "input_data/protocol/calculation_routes.json")
        install_views(tree, area, config, payload)
        proof = proofs(tree, area, config, payload)
        scores = calculations(tree, area, config, payload)
        need(payload == verify_payload(tree) and not blocked, "Unexpected payload change or blocked access")
        write_json(out / "cpu_result.json", dict(status="PASS", proof=proof, analyses=scores))
    except Mismatch as exc:
        write_json(out / "cpu_result.json", dict(status="FAIL", kind="verdict", message=str(exc)))
        raise
    except Exception as exc:
        write_json(out / "cpu_result.json", dict(status="FAIL", kind="tooling", message=str(exc)))
        raise
    finally:
        csv_rows(out / "controller_opens.csv", ("mode", "file", "count"),
                 ((op, label, n) for (op, label), n in sorted(opens.items())))
        write_json(out / "controller_blocked.json", blocked)


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--reporting-worker":
        if sys.argv[2] not in set(MATH_RUNS) | set(PROOF_MODES) | {"fresh_values", "printed"}:
            raise RuntimeError("Unknown isolated worker")
        reporting_worker(sys.argv[2])
    elif sys.argv[1:] == ["--list"]:
        print("--level A --check                              Archived calculations and publication inputs")
        print("--level B --check --stage verify-german-inputs Public German inputs and issue clocks")
        print("--level B --check --stage prepare-data         Enrolled Aalborg customer-day")
        print("--level B --check --smoke                      Local one-day CUDA trial")
    elif sys.argv[1:3] == ["--level", "B"]:
        base = Path(__file__).resolve().parent
        entry = ("source_code/data_preparation/verify_german_inputs.py" if
                 sys.argv[-2:] == ["--stage", "verify-german-inputs"] else
                 "source_code/forecast_inference/verify_aalborg_day.py")
        runpy.run_path(str(base / entry), run_name="__main__")
    else:
        run_cpu()
