import contextlib
import hashlib
import json
import os
import tempfile
from pathlib import Path
import numpy as np
WORK = Path.cwd() / 'out'

def sha(path, algorithm='sha256'):
    h=hashlib.new(algorithm)
    with open(path,'rb') as f:
        for block in iter(lambda:f.read(2**20),b''):
            h.update(block)
    return h.hexdigest()

@contextlib.contextmanager
def output(path):
    path.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent,delete=False) as handle:
        temp=Path(handle.name)
    try:
        yield temp
        with temp.open('rb+') as f: os.fsync(f.fileno())
        os.replace(temp,path)
    finally:
        temp.unlink(missing_ok=True)

def dump(path,obj):
    with output(path) as tmp: tmp.write_text(json.dumps(obj,indent=2,allow_nan=False),encoding='utf-8')

def load(path):
    return json.loads(path.read_text(encoding='utf-8'))

def npz(path,**arrays):
    with output(path) as tmp, tmp.open('wb') as f: np.savez_compressed(f,**arrays)

def check_pause():
    if (WORK/'PAUSE').exists(): raise InterruptedError('Paused at a checkpoint. Repeat the smoke command to resume.')

def plan(message):
    print('PLAN '+message,flush=True)
