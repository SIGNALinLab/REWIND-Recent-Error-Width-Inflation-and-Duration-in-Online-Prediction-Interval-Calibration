"""Run the Step 2 checks on synthetic inputs and compare against the supplied outputs."""
import argparse
import difflib
import hashlib
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT=Path(__file__).resolve().parent

def compare(path,expected):
    if not path.is_file() or not expected.is_file():
        print("File present only on one side:",path,expected)
        return False
    actual=path.read_bytes();saved=expected.read_bytes()
    if actual==saved:return True
    print("Different result:",expected.name)
    print("Supplied SHA-256  ",hashlib.sha256(saved).hexdigest())
    print("Recomputed SHA-256",hashlib.sha256(actual).hexdigest())
    example=difflib.unified_diff(saved.decode("utf-8").splitlines(),actual.decode("utf-8").splitlines(),
                                 fromfile="supplied",tofile="recomputed",n=1,lineterm="")
    for i,line in enumerate(example):
        if i==12:break
        print(line)
    return False

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-parent",type=Path,help="Keep a fresh results folder inside this directory.")
    args=parser.parse_args()
    if args.output_parent:args.output_parent.mkdir(parents=True,exist_ok=True)
    work=Path(tempfile.mkdtemp(prefix="math-step2-",dir=args.output_parent))
    print("Clean output folder:",work,flush=True)
    out=work/"results"
    run=subprocess.run([sys.executable,"-B",str(ROOT/"code/synthetic_tests.py"),"--out",str(out)])
    if run.returncode:
        print("The synthetic checks stopped. Outputs remain in",work)
        return run.returncode
    reference=ROOT/"results"
    generated={p.name for p in out.iterdir() if p.is_file()}
    supplied={p.name for p in reference.iterdir() if p.is_file()}
    same=True
    for name in sorted(generated|supplied):
        match=compare(out/name,reference/name)
        print("MATCH" if match else "DIFFERENCE",name)
        same=match and same
    if not same:
        print("Full outputs for comparison:",work)
        return 1
    values=work/"step2-values.tex"
    subprocess.run([sys.executable,"-B",str(ROOT/"code/render_values.py"),"--results",str(out),"--tex",str(values)],
                   check=True)
    if not compare(values,ROOT/"proofs/step2-values.tex"):
        print("Full outputs for comparison:",work);return 1
    print("MATCH step2-values.tex")
    print("The supplied results and numerical LaTeX inputs were reproduced byte for byte.")
    if not args.output_parent:shutil.rmtree(work)
    return 0

if __name__=="__main__":raise SystemExit(main())
