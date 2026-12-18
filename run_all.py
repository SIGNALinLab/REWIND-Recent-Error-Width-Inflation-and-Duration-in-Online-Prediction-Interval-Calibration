"""REWIND reproduction commands. Python 3.10 or newer."""
from __future__ import annotations
import argparse
import contextlib
import csv
import hashlib
import io
import json
import os
from pathlib import Path, PureWindowsPath
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import time
import zipfile
from collections import Counter, defaultdict

ROOT = Path(__file__).resolve().parent
INDEX = "FILE_MANIFEST.csv"
RESULTS = "regenerated_results"
REGISTER = "environment/computation.csv"
SOFTWARE = "REWIND_software"
VENDOR_LICENSE = "cfc7749b96f63bd31c3c42b5c471bf756814053e847c10f3eb003417bc523d30"
TREE = []
BOUNDARY = "b7b301d87bdf499c5481cda95711fb1bef4f0a8cbd43890e19d6a98caac11570"
FILES = 619
INDEX_FIELDS = ("path","sha256","purpose")
CHECKSUM_RULE = "SHA-256 of canonical CSV with the manifest digest cell empty"
EVENTS = []
REPORTS = {}
SUMMARY = {}
START = time.monotonic()


class Difference(Exception):
    pass


def need(ok, message):
    if not ok:
        raise Difference(message)


def note(action, result):
    EVENTS.append((round(time.monotonic()-START,3), action, str(result)))
    print(action, result, flush=True)


def relative(name):
    win = PureWindowsPath(name)
    need(name and not win.drive and not win.root and not any(s in ("", ".", "..") or ":" in s
         or s.endswith((".", " ")) for s in name.split("/")) and "\\" not in name and "\x00" not in name,
         "Unsafe relative name")
    return Path(*name.split("/"))


def check_node(path):
    s = path.lstat()
    need(not (stat.S_ISLNK(s.st_mode) or getattr(s,"st_file_attributes",0) & 0x400)
         and (stat.S_ISDIR(s.st_mode) or stat.S_ISREG(s.st_mode)), "Linked or non-regular item " + path.name)
    return s


def entries(base, ignore_results=False):
    check_node(base)
    def failed(e):
        raise e
    for here,dirs,names in os.walk(base, onerror=failed):
        parent = Path(here)
        for d in sorted(dirs):
            check_node(parent/d)
        if parent == base and ".git" in dirs:
            dirs.remove(".git")
        if ignore_results and parent == base:
            for d in (RESULTS, SOFTWARE):
                if d in dirs:
                    dirs.remove(d)
        if ignore_results and parent == base/"source_code"/"forecast_inference" and "vendor" in dirs:
            dirs.remove("vendor")
        dirs.sort()
        for leaf in sorted(names):
            file = parent / leaf
            check_node(file)
            yield file.relative_to(base).as_posix(), file


def sha_bytes(raw):
    return hashlib.sha256(raw).hexdigest()


def digest(path):
    check_node(path)
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda:f.read(2097152), b""):
            h.update(chunk)
    return h.hexdigest()


def csv_blob(header, items):
    buf = io.StringIO(newline="")
    w = csv.writer(buf, lineterminator="\r\n")
    w.writerow(header)
    w.writerows(items)
    return buf.getvalue().encode("utf-8")


def load(path):
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f, strict=True)
        fields = reader.fieldnames
        need(fields and all(fields) and len(set(fields)) == len(fields), "Malformed table " + path.name)
        records = list(reader)
    need(all(None not in x and None not in x.values() for x in records), "Incomplete row in " + path.name)
    return records


def read(path):
    return json.loads(path.read_bytes())


def serialize(data):
    return (json.dumps(data, ensure_ascii=True, sort_keys=True, indent=2, allow_nan=False)+"\n").encode()


def put(path, raw):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as fp:
        tmp = Path(fp.name)
        fp.write(raw)
    try:
        os.replace(tmp,path)
    finally:
        tmp.unlink(missing_ok=True)


def copy(src, dst, pin):
    check_node(src)
    dst.parent.mkdir(parents=True, exist_ok=True)
    with src.open("rb") as f, dst.open("xb") as g:
        shutil.copyfileobj(f,g,2097152)
    need(digest(dst) == pin, "File copy differs " + dst.name)


def index_bytes(hashes, purposes):
    need(set(purposes) == set(hashes) and INDEX not in hashes and all(x.strip() for x in purposes.values()),
         "File descriptions and repository files differ")
    records = [(p,hashes[p],purposes[p]) for p in sorted(hashes)]
    raw = csv_blob(INDEX_FIELDS, [(INDEX,"",CHECKSUM_RULE), *records])
    return csv_blob(INDEX_FIELDS, [(INDEX,sha_bytes(raw),CHECKSUM_RULE), *records])


def verify(root):
    items = load(root/INDEX)
    need(tuple(items[0]) == INDEX_FIELDS and items[0]["path"] == INDEX and len(items) > 1,
         "Missing or invalid file manifest")
    pins = {r["path"]:r["sha256"] for r in items[1:]}
    titles = {r["path"]:r["purpose"] for r in items[1:]}
    need(len(set(n.casefold() for n in pins)) == len(items)-1 and
         index_bytes(pins,titles) == (root/INDEX).read_bytes(), "Manifest self-check failed")
    actual = {}
    for name, file in entries(root,True):
        need(not re.search(r"\s",name) and len(str(file).encode("utf-16-le"))//2 < 200,
             "Long path or space in a file name " + name)
        need(not any(x.casefold() in {"__pycache__","misc","temp","new","final","s1","s2","evidence","v2"}
                     for x in relative(name).parts) and
             not name.lower().endswith((".pyc",".ckpt",".pt",".onnx",".safetensors",".pyo")),
             "Prohibited repository item " + name)
        if name != INDEX:
            actual[name] = digest(file)
    need(pins == actual, "Missing, changed or unregistered file " +
         str([p for p in sorted(set(pins)|set(actual)) if pins.get(p) != actual.get(p)][:4]))
    return pins


def project(root, area, pins, vendor=False):
    rows = load(root / REGISTER)
    tree = area / "tree"
    tree.mkdir()
    manifest, used = [], set()
    for row in rows:
        name, file, h = row["runtime"], row["installed"], row["sha256"]
        need(file not in used and pins[file] == h and (file == name or
             (name == "run_all.py" and file == "source_code/reporting/study_workflow.py")), "Ambiguous runtime input")
        used.add(file)
        copy(root / relative(file), tree / relative(name), h)
        manifest.append((name,h,row["purpose"]))
    raw = csv_blob(INDEX_FIELDS,manifest)
    need(len(used) == FILES and sha_bytes(raw) == BOUNDARY, "The approved computation has changed")
    if vendor:
        source = read(root/"environment/timesfm_source.json")
        extra = {k:v["sha256"] for k,v in source["files"].items()}
        extra[source["evaluator_license"]] = VENDOR_LICENSE
        for name,h in sorted(extra.items()):
            need((root/relative(name)).is_file(), "TimesFM code is missing. Run fetch_timesfm_code.py first")
            copy(root/relative(name), tree/relative(name), h)
            manifest.append((name,h,"TimesFM inference code obtained from its publisher."))
        raw = csv_blob(INDEX_FIELDS,manifest)
    TREE.append(sha_bytes(raw))
    put(tree/INDEX,raw)
    note("Verified computational files including their manifest",len(used)+1)
    return tree


def read_software(base):
    descriptor = read(ROOT / "environment/software.json")
    check_node(base)
    index = base / "files.csv"
    need(digest(index) == descriptor["index_sha256"], "Different external software inventory")
    records = load(index)
    pins = {r["path"]:r["sha256"] for r in records}
    need(len(pins) == descriptor["files"] == len(records) and
         {"py/python.exe","py/python312.dll","r/bin/windows/pdflatex.exe","r/bin/windows/pdftex.exe"} <= set(pins),
         "Incomplete software folder")
    for path in pins:
        p = relative(path)
        need(p.parts[0] in {"py","r","wheels"}, "Unexpected software family")
    return pins


def wheel_extract(file, target):
    with zipfile.ZipFile(file) as z:
        for info in z.infolist():
            if info.is_dir() or info.filename.lower().endswith((".pyc",".pyo")):
                continue
            path = re.sub(r"^[^/]+\.data/(?:purelib|platlib)/","",info.filename)
            need(not info.flag_bits & 1 and not stat.S_ISLNK(info.external_attr >> 16), "Unsafe wheel member")
            dest = target / relative(path)
            dest.parent.mkdir(parents=True, exist_ok=True)
            with z.open(info) as f, dest.open("xb") as g:
                shutil.copyfileobj(f,g,1048576)
            need(dest.stat().st_size == info.file_size,"Incomplete wheel file")


def restore(base, area):
    pins = read_software(base)
    locked = read(ROOT/"environment/requirements.lock")["level_a"]["libraries"]
    wheels = {r["wheel_sha256"]:k for k,r in locked.items()}
    need(len(locked) == len(wheels) == 14 and {h for p,h in pins.items() if p.startswith("wheels/")} == set(wheels),
         "Unexpected wheel hashes in the runtime")
    for rel,pin in pins.items():
        if rel.startswith("r/"):
            continue
        src = base/relative(rel)
        if rel.startswith("wheels/"):
            copy(src,area/rel,pin)
            wheel_extract(area/rel,area/"libs")
        else:
            copy(src,area/rel,pin)
    note("Restored fresh Python environment from locked wheels",len(wheels))
    return area/"py/python.exe"


def environment(area, gpu=False):
    temp = area / "tmp"
    temp.mkdir()
    env = {k:v for k,v in os.environ.items() if not k.upper().startswith(("PYTHON","PIP_","HF_","TEX","MIKTEX",
           "VARTEX","KPSE","MKTEX","T1FONTS","TFMFONTS","VFFONTS","ENCFONTS","GMAIL_","GOOGLE_APP_"))
           and k.upper() not in {"VIRTUAL_ENV","__PYVENV_LAUNCHER__","HUGGING_FACE_HUB_TOKEN","TRANSFORMERS_CACHE"}}
    env.update(PYTHONDONTWRITEBYTECODE="1",PYTHONNOUSERSITE="1",PYTHONUTF8="1",PIP_NO_INDEX="1",
               PIP_DISABLE_PIP_VERSION_CHECK="1",PIP_CONFIG_FILE=os.devnull,TEMP=str(temp),TMP=str(temp),
               MPLBACKEND="Agg",MPLCONFIGDIR=str(area/"plot-cache"),OPENBLAS_NUM_THREADS="1",
               TRANSFORMERS_OFFLINE="1",HF_HUB_OFFLINE="1",CUDA_VISIBLE_DEVICES="0" if gpu else "-1",
               HF_HOME=str(area/"hf"),TORCH_HOME=str(area/"torch"),CUDA_CACHE_PATH=str(area/"cuda"))
    env.pop("MATPLOTLIBRC",None)
    return env


def invoke(args, cwd, env, log, timeout=7200):
    log.parent.mkdir(exist_ok=True,parents=True)
    note("Starting",log.stem)
    with log.open("wb") as fp:
        rc = subprocess.run([str(x) for x in args], cwd=cwd, env=env, stdin=subprocess.DEVNULL,
                            stdout=fp,stderr=subprocess.STDOUT,timeout=timeout).returncode
    if rc:
        raise RuntimeError(log.stem+" exited "+str(rc))
    note("Finished",log.stem)


def cpu_trace(area, printed):
    out = area/"out"
    names = [p.name.removesuffix("_opens.csv") for p in out.glob("*_opens.csv")]
    need(len(names) == (18 if printed else 17) and "controller" in names and "fresh_values" in names and
         ("printed" in names) == printed,"Missing process trace")
    counts = []
    for name in sorted(names):
        need(read(out/(name+"_blocked.json")) == [],"Denied operation in "+name)
        if name != "controller":
            status = read(out/(name+"_runtime.json"))
            need(status["mode"] == name and not status["denied_operations"], "Incomplete worker record")
        trace = load(out/(name+"_opens.csv"))
        need(trace and all(relative(r["file"]) and int(r["count"])>0 for r in trace), "Unclassified read")
        counts.append((name,len(trace),sum(int(r["count"]) for r in trace)))
    REPORTS["access_counts.csv"] = csv_blob(("process","records","opens"),counts)
    return len(names)


def cpu_run(area,tree,pins,software,stage,resume):
    env = environment(area)
    out = area/"out"
    for name in ("out","logs","plot-cache"):
        (area/name).mkdir(exist_ok=True)
    python = restore(software,area)
    copy(tree/"run_all.py",area/"calculation_worker.py",digest(tree/"run_all.py"))
    cmd = [python,"-I","-B","-S","-X","utf8",tree/"run_all.py","--level","A","--check"]
    binding=sha_bytes(serialize([pins,digest(software/"files.csv"),BOUNDARY]))
    restored=resume and resume_step(area,ROOT/RESULTS,binding)
    SUMMARY["resumed_calculations"]=bool(restored)
    try:
        if not restored:
            invoke(cmd,area,env,area/"logs/level_a.log")
    except RuntimeError as exc:
        if (out/"cpu_result.json").is_file() and read(out/"cpu_result.json").get("kind") == "verdict":
            raise Difference("The archived calculations disagree with their controls") from exc
        raise
    result = read(out/"cpu_result.json")
    need(result["status"] == "PASS" and result["analyses"] ==
         dict(calculations=12,input_readers=464,outputs=47,publication_files=5) and
         result["proof"]["statement_count"] == 17 and result["proof"]["matched_files"] == 8 and
         result["proof"]["regenerated_theory_values"],"Incomplete Level A receipt")
    for name in ("cpu_result.json","proof_comparisons.csv","calculation_comparisons.csv",
                 "post_reporting_comparisons.csv","input_readers.csv","generated_values.csv"):
        REPORTS[name] = (out/name).read_bytes()
    config = read(tree/"input_data/protocol/calculation_routes.json")
    need(len(config["references"]) == 47 and len(config["publication"]) == 5, "Invalid publication controls")
    need(read(out/"saved_evidence_recheck.json") ==
         read(tree/"reference_results/verification/saved_evidence_recheck.json"), "Arithmetic recheck failed")
    expected = read(tree/"audit/figure_verification.json")
    need(len(expected) == 6 and all(digest(out/"replay/report"/relative(k)) ==
         v["archive_sha256"] == v["regenerated_sha256"] for k,v in expected.items()),"Regenerated vectors differ")
    SUMMARY.update(cpu=result, vector_files=6, arithmetic_check="PASS")
    if resume and not restored:
        cpu_trace(area,False)
        save_step(area,ROOT/RESULTS,binding)
    SUMMARY["cpu_processes"] = cpu_trace(area,False)
    note("Matched Level A calculation outputs",47)
    return config


def publish_products(area,config,dest):
    # Regenerated files stay outside the file manifest.
    source = area/"out"
    for mapping,base in (("references",source/"replay"),("publication",source),("proof_results",source/"foundation/proof_reference")):
        for old,name in config[mapping].items():
            file = base / relative(old)
            prefix = name.removeprefix("reference_results/")
            copy(file,dest/relative(prefix),digest(file))
    proof = source/"foundation/theory-values.tex"
    copy(proof,dest/"reported_values/generated_theory_values.tex",digest(proof))
    put(dest/"verification/arithmetic.json",(source/"saved_evidence_recheck.json").read_bytes())


def fetch(url, dest, pin):
    import urllib.parse
    import urllib.request
    # The local file must match the recorded SHA-256, including on resume.
    def secure(link):
        item = urllib.parse.urlsplit(link)
        need(item.scheme=="https" and item.hostname and item.username is None and item.password is None,
             "Use an HTTPS publisher URL without account information")
    class Redirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, req, fp, code, msg, headers, newurl):
            secure(newurl)
            return super().redirect_request(req,fp,code,msg,headers,newurl)
    secure(url)
    if dest.exists():
        need(digest(dest)==pin,"Existing external file differs. Choose a fresh input folder.")
        note("Verified existing external file",dest.name)
        return
    dest.parent.mkdir(exist_ok=True,parents=True)
    temp = dest.with_name(dest.name+".partial")
    if temp.exists():
        check_node(temp)
        if digest(temp) == pin:
            os.rename(temp,dest)
            return
    headers = {"User-Agent":"REWIND-reproduction/1.0","Accept-Encoding":"identity"}
    start = temp.stat().st_size if temp.exists() else 0
    if start:
        headers["Range"] = "bytes="+str(start)+"-"
    request = urllib.request.Request(url,headers=headers)
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), Redirect())
    try:
        with opener.open(request,timeout=120) as response:
            secure(response.geturl())
            status = response.getcode()
            need(status==200 or (status==206 and
                 response.headers.get("Content-Range","").startswith("bytes "+str(start)+"-")),
                 "Unexpected partial download")
            with temp.open("ab" if start and status==206 else "wb") as stream:
                shutil.copyfileobj(response,stream,1048576)
    except Exception as exc:
        raise RuntimeError("Download unavailable for "+dest.name+" ("+type(exc).__name__+")") from None
    if digest(temp) != pin:
        # Retain a distinct failed partial for investigation. Never accept it as an input.
        failed = temp.with_name(temp.name+".mismatch-"+str(time.time_ns()))
        os.rename(temp,failed)
        raise Difference("Download hash mismatch for "+dest.name)
    need(not dest.exists(),"Download target appeared during transfer")
    os.rename(temp,dest)
    note("Verified downloaded file",dest.name)


def downloads(opts):
    base = opts.inputs.resolve()
    need(base != ROOT and ROOT not in base.parents,"Store data and pretrained weights outside the repository")
    reg = read(ROOT/"input_data/aalborg_smoke.json")
    if opts.stage == "download-data":
        url = "https://zenodo.org/records/6563114/files/3_years_3021_smart_heat_meters_residential_denmark.zip"
        fetch(url,base/reg["raw"],reg["raw_sha256"])
        if opts.german_url:
            de = read(ROOT/"input_data/protocol/german_campaign.json")
            fetch(opts.german_url,base/relative(de["raw"]),de["raw_sha256"])
            SUMMARY["download_scope"] = "both public archives"
        else:
            SUMMARY["download_scope"] = "Aalborg only"
            note("Aalborg archive only.","Use --german-url with the PreDist v2 publisher link for that separate archive.")
    else:
        for key in ("chronos2","timesfm3"):
            url = "https://huggingface.co/"+reg["repositories"][key]+"/resolve/"+reg["revisions"][key]+"/model.safetensors"
            fetch(url,base/key/"model.safetensors",reg["weight_hashes"][key])
        SUMMARY["download_scope"] = "two verified pretrained weight files"


def gpu_check(area,tree,opts):
    env = environment(area,True)
    root = opts.inputs.resolve()
    need(root != ROOT and ROOT not in root.parents, "Public archives and weights must remain separate")
    job = area/"job"
    job.mkdir()
    directory = job/"inputs"
    exe = opts.gpu_python.resolve()
    if opts.stage == "verify-german-inputs":
        de = read(tree/"input_data/protocol/german_campaign.json")
        copy(root/relative(de["raw"]),directory/relative(de["raw"]),de["raw_sha256"])
        invoke([exe,"-I","-B","-u",tree/"run_all.py","--level","B","--check","--stage","verify-german-inputs"],
               job,env,area/"logs/german.log")
        checked = read(job/"german_checks.json")
        need(checked["source_sha256"]==de["raw_sha256"] and len(checked["cases"])==44 and not checked["failures"]
             and not checked["inference"] and sum(r["rows"] for r in checked["cases"])==582960,"German comparison failed")
        REPORTS["german_checks.json"]=serialize(checked)
        SUMMARY.update(german_cases=44,german_inference=False)
        return
    need(opts.smoke,"Use --smoke for the one-day check. The complete cohort is not rerun here.")
    reg = read(tree/"input_data/aalborg_smoke.json")
    copy(root/relative(reg["raw"]),directory/reg["raw"],reg["raw_sha256"])
    for engine in ("chronos2","timesfm3"):
        copy(root/engine/"model.safetensors",directory/engine/"model.safetensors",reg["weight_hashes"][engine])
        copy(tree/relative(reg["config_paths"][engine]),directory/engine/"config.json",reg["configs"][engine])
    for name,flags in (("preparation",["--stage","prepare-data"]),("smoke",["--smoke"])):
        invoke([exe,"-I","-B","-u",tree/"run_all.py","--level","B","--check",*flags],job,env,area/"logs"/(name+".log"))
    result=read(job/"comparison.json")
    models = result["models"]
    target = read(ROOT/"audit/smoke_controls.json")
    need(result["status"] == "matched" and result["fresh_inference"] and result["eligibility_matches_archive"]
         and result["synthetic_all_seed_equivalence"] and result["model_hashes"] == reg["weight_hashes"]
         and result["model_revisions"] == reg["revisions"] and result["policy"] == reg["policy"]
         and result["scored_utc_date"] == reg["day"] and result["customer_digest"] == reg["meter"]
         and result["forecast_contexts_per_engine"] == 548 and result["packages"]==reg["packages"]
         and len(models)==2 and {r["engine"] for r in models}=={"chronos2","timesfm3"},
         "Unexpected smoke membership, engine or execution policy")
    for r in models:
        need(r["exact_endpoint_fields"] and r["exact_scores"] and r["endpoint_rows"]==108 and
             r["invalid_rows"]==0 and r["seed"]==3201 and r["qualification"]["passed"] and
             r["selected_rows_sha256"]==target[r["engine"]],"Different one-day intervals or scores")
    SUMMARY.update(fresh_inference=True, matched_rows=216,score_tolerance=0)
    REPORTS["smoke.json"]=serialize({"date":reg["day"],"selected_rows":target,"seed":3201,"rows":216})


def self_test():
    with tempfile.TemporaryDirectory(prefix="rewind-check-") as d:
        base=Path(d)
        data=b"checked"
        put(base/"fixture.txt",data)
        raw=index_bytes({"fixture.txt":sha_bytes(data)},{"fixture.txt":"synthetic record"})
        put(base/INDEX,raw)
        need(verify(base)=={"fixture.txt":sha_bytes(data)},"Self-check rejected the synthetic manifest")
        for item in ("../outside","/local","drive:other","x\\wrong"):
            try:
                relative(item)
            except Difference:
                continue
            raise RuntimeError("Unsafe path accepted in self-test")
        put(base/"fixture.txt",b"changed")
        try:
            verify(base)
        except Difference:
            pass
        else:
            raise RuntimeError("Content change went unnoticed")


def written_products(area,config):
    with tempfile.TemporaryDirectory(prefix="products-",dir=ROOT/RESULTS) as d:
        dest=Path(d)/"products"
        publish_products(area,config,dest)
        names = {k:digest(f) for k,f in entries(dest)}
        need(len(names)>=61,"Incomplete regenerated result set")
        stamp = "level_a_"+str(time.time_ns())
        put(dest/"product_hashes.json",serialize(names))
        os.rename(dest,ROOT/RESULTS/stamp)
    note("Products written beneath regenerated_results",stamp)
    SUMMARY["products"]=stamp


def collect_failure(area):
    # Report call locations and exception types without copying machine paths or study data.
    issues = []
    for log in sorted((area/"logs").rglob("*.log")):
        with log.open("rb") as fp:
            fp.seek(max(0,log.stat().st_size-24000))
            tail = fp.read().decode("utf-8","replace")
        calls = re.findall(r'File ".*?([^\\/"]+\.py)", line (\d+), in ([\w<>]+)',tail)
        kinds = re.findall(r"(?m)^([a-zA-Z]+(?:Error|Exception)|Mismatch):",tail)
        if calls or kinds or tail.lstrip().startswith("!"):
            issues.append(dict(log=log.name,frames=calls[-9:],errors=kinds[-4:]))
    REPORTS["diagnostic_locations.json"]=serialize(issues)
    for name in ("cpu_result.json","saved_check_failure.json"):
        path=area/"out"/name
        if path.is_file():
            rec=read(path)
            REPORTS["status_"+name]=serialize({k:rec[k] for k in ("kind","status") if k in rec})


def archive_result(dest):
    SUMMARY["seconds"]=round(time.monotonic()-START,2)
    REPORTS["actions.csv"]=csv_blob(("seconds","action","outcome"),EVENTS)
    REPORTS["summary.json"]=serialize(SUMMARY)
    buf=io.BytesIO()
    with zipfile.ZipFile(buf,"w",zipfile.ZIP_DEFLATED,compresslevel=7) as z:
        for name,raw in sorted(REPORTS.items()):
            need(name.endswith((".json",".csv",".txt")),"Invalid report format")
            z.writestr(name,raw)
    need(buf.tell()<20000000,"Oversized report")
    put(dest,buf.getvalue())


def save_step(area,base,binding):
    paths={p:digest(f) for p,f in entries(area/"out")}
    need("cpu_result.json" in paths and "controller_opens.csv" in paths, "Incomplete calculation checkpoint")
    with tempfile.TemporaryDirectory(prefix="store-",dir=base) as tmp:
        dest=Path(tmp)/"checkpoint"
        for path,pin in paths.items():
            copy(area/"out"/relative(path),dest/"out"/path,pin)
        put(dest/"receipt.json",serialize(dict(binding=binding,files=paths)))
        label="calculation_"+str(time.time_ns())
        os.rename(dest,base/label)
        put(base/"resume.json",serialize(dict(name=label,pin=digest(base/label/"receipt.json"))))
    note("Validated calculation checkpoint",label)


def resume_step(area,base,binding):
    pointer=base/"resume.json"
    if not pointer.is_file():
        return False
    info=read(pointer)
    need(re.fullmatch("calculation_[0-9]+",info["name"]),"Unknown checkpoint name")
    dest=base/info["name"]
    check_node(dest)
    need(digest(dest/"receipt.json")==info["pin"],"Modified resume record")
    old=read(dest/"receipt.json")
    if old["binding"]!=binding:
        note("Changed software or input hashes.","Starting Level A again.")
        return False
    need(old["files"] == {k:digest(f) for k,f in entries(dest/"out")},"Damaged CPU checkpoint")
    for name,pin in old["files"].items():
        copy(dest/"out"/relative(name),area/"out"/name,pin)
    REPORTS["restored.csv"]=csv_blob(("file","sha256"),sorted(old["files"].items()))
    note("Reused verified calculation products and traces",len(old["files"]))
    return True


def options():
    p=argparse.ArgumentParser(description=__doc__,allow_abbrev=False)
    p.add_argument("--level",choices=("A","B"),default="A")
    p.add_argument("--stage",choices=("all","verify-inputs","download-data","download-models",
                   "verify-german-inputs","analyses","tables-figures","generated-values","proof-tests"),default="all")
    p.add_argument("--check",action="store_true",help="Mandatory comparisons are always on")
    p.add_argument("--smoke",action="store_true")
    p.add_argument("--list",action="store_true")
    p.add_argument("--dry-run",action="store_true")
    p.add_argument("--resume",action="store_true",help="Reuse a matching Level A calculation checkpoint")
    p.add_argument("--software",type=Path,default=ROOT/SOFTWARE)
    p.add_argument("--inputs",type=Path,default=ROOT.parent/"REWIND_inputs")
    p.add_argument("--gpu-python",type=Path,default=Path(sys.executable))
    p.add_argument("--german-url")
    return p.parse_args()


def main():
    opts=options()
    result=ROOT/RESULTS/"run_report.zip"
    code=1
    try:
        self_test()
        note("Synthetic checks","PASS")
        if opts.list or opts.dry_run:
            print("Both levels   verify-inputs")
            print("B             download-data, download-models (explicit online commands)")
            print("B             verify-german-inputs (offline clock and target checks only)")
            print("B --smoke     one day of forecast inference, interval calibration and score comparison")
            print("A             analyses, tables-figures, generated-values and proof-tests run together")
            if opts.dry_run:
                print("Requested",opts.level,opts.stage,"smoke" if opts.smoke else "standard","No persistent writes.")
            return 0
        need(not sys.flags.optimize,"Python assertions must be enabled")
        need(not opts.smoke or (opts.level=="B" and opts.stage=="all"),"Use --level B --smoke")
        need(not opts.resume or (opts.level=="A" and opts.stage!="verify-inputs"), "Resume is for Level A calculations")
        pins=verify(ROOT)
        (ROOT/RESULTS).mkdir(exist_ok=True)
        manifest=digest(ROOT/INDEX)
        note("Verified repository files",len(pins)+1)
        SUMMARY.update(manifest_sha256=manifest,stage=opts.stage,level=opts.level,smoke=opts.smoke)
        if opts.stage=="verify-inputs":
            with tempfile.TemporaryDirectory(prefix="rew-") as d:
                project(ROOT,Path(d).resolve(),pins,opts.level=="B")
        elif opts.stage.startswith("download-"):
            need(opts.level=="B","Downloads require an explicit Level B request")
            downloads(opts)
        else:
            with tempfile.TemporaryDirectory(prefix="rew-") as d:
                area=Path(d).resolve()
                need(ROOT not in area.parents and area!=ROOT,"Select a temporary directory outside the repository")
                tree=project(ROOT,area,pins,opts.level=="B")
                try:
                    if opts.level=="A":
                        need(opts.stage!="verify-german-inputs","Public target checks require Level B")
                        config=cpu_run(area,tree,pins,opts.software.resolve(),opts.stage,opts.resume)
                        written_products(area,config)
                    else:
                        gpu_check(area,tree,opts)
                    need(digest(tree/INDEX)==TREE[-1] and
                         {k:digest(f) for k,f in entries(tree) if k!=INDEX}==
                         {r["path"]:r["sha256"] for r in load(tree/INDEX)}, "Computation altered a retained input")
                except BaseException:
                    collect_failure(area)
                    raise
        need(verify(ROOT)==pins and digest(ROOT/INDEX)==manifest,"Repository changed during the run")
        SUMMARY["status"]="PASS"
        code=0
    except (Exception,KeyboardInterrupt) as exc:
        reason = str(exc)[:290] if isinstance(exc,(Difference,RuntimeError)) else type(exc).__name__
        if any(v in reason for v in (":\\",":/","@","?","\\")):
            reason=type(exc).__name__
        SUMMARY.update(status="FAIL",category="verdict" if isinstance(exc,Difference) else "tooling",
                       error=type(exc).__name__,reason=reason)
        note("Stopped",reason)
    if not (opts.list or opts.dry_run):
        try:
            check_node(ROOT/RESULTS)
            archive_result(result)
            print("Result",result)
        except Exception as exc:
            print("Report error",type(exc).__name__)
            code=1
    return code


if __name__ == "__main__":
    rc=main()
    print("PASS" if rc==0 else "FAIL")
    raise SystemExit(rc)
