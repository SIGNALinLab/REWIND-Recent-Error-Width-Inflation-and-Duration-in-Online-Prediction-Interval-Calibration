"""Read the implementation constants from the exact archived sources."""
import ast
import csv
import hashlib
import re
from decimal import Decimal
from fractions import Fraction
from pathlib import Path

BASE = Path(__file__).resolve().parents[1]
ORIGINAL = BASE / "original"
def checked_sources():
    with (ORIGINAL/"sources.csv").open(newline="",encoding="utf-8") as f:
        for row in csv.DictReader(f):
            b=(ORIGINAL/row["file"]).read_bytes()
            if hashlib.sha256(b).hexdigest()!=row["sha256"]:
                raise ValueError("Different study implementation: "+row["file"])
checked_sources()
def source(name):
    return (ORIGINAL/name).read_text(encoding="utf-8")
def match(pat,s):
    found=re.findall(pat,s,re.M)
    if len(found)!=1:raise ValueError("Expected exactly one source expression: "+pat)
    return found[0]
DE=source("pace.py")
EW=source("replay.py")
RV=source("deep_review.py")
def D(s):return Decimal(str(s))
def F(s):return Fraction(str(s))
N,CAP,P=map(D,match(r'size, cap, target = (\d+), (\d+), ([.\d]+)',DE))
N,CAP=int(N),int(CAP)
WMIN=int(match(r'window = generator\.integers\((\d+),cap\+1',DE))
RLO,RHI=map(D,match(r'decay = generator.uniform\(([.\d]+),([.\d]+),size\)',DE))
ALO,AHI=map(D,match(r'factor = generator.uniform\(([.\d]+),([.\d]+),size\)',DE))
CLO=D(match(r'corr = max\(([.\d]+),corr/',DE))
CHI=D(match(r'corr = min\(([.\d]+),corr\*',DE))
TOP=int(match(r"top = np.argsort[^\n]*\[:(\d+)\]",DE))
SEEDS=ast.literal_eval(match(r"^SEEDS = (\(.*\))",DE))
A0=D(match(r'^    alpha=([.\d]+)$',EW))
GAMMA,ATARGET=map(D,match(r'alpha\+=([.\d]+)\*\(([.\d]+)-miss\)',EW))
BUFFER=int(match(r'scores=deque\(hres\[-\d+:\],maxlen=(\d+)\)',EW))
RETENTION,INNOVATION=map(D,match(r'var=([.\d]+)\*var\+([.\d]+)\*innovation\*\*2',EW))
EPS,BETA=map(D,match(r'floor=max\(([.\de-]+),([.\d]+)\*float',RV))
BETA_LARGE=D(match(r"'pace_add_10pct',max\(1e-8,([.\d]+)\*float",RV))
PENALTY=D(match(r"f\['score_kw'\]=hi-lo\+(\d+)\*",source("analysis.py")))
assert A0==ATARGET==1-P and RETENTION+INNOVATION==1 and PENALTY==2/ATARGET
