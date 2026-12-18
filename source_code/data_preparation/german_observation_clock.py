import csv
import hashlib
import io
import json
import os
from pathlib import Path
import tempfile
import zipfile
import numpy as np
import pandas as pd










STEP=600_000_000_000
FIELDS=('timestamp','p_net_meter_heat_power','p_net_meter_flow','p_net_supply_temperature','p_net_return_temperature')


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def file_sha(path):
    with path.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()


def atomic(path,data):
    path.parent.mkdir(exist_ok=True,parents=True)
    with tempfile.NamedTemporaryFile(dir=path.parent,delete=False) as f:
        tmp=Path(f.name)
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    try:tmp.replace(path)
    finally:tmp.unlink(missing_ok=True)


def save(path,value):
    atomic(path,(json.dumps(value,indent=2,allow_nan=False)+'\n').encode())

































def member_bytes(src,spec,active_split):
    if spec['split']!=active_split or active_split not in ('validation','test'):raise ValueError('Entry outside active split')
    name=spec['member']
    if src.is_dir():raw=(src/name).read_bytes()
    else:
        with zipfile.ZipFile(src) as z:
            matches=[i for i in z.infolist() if i.filename==name or i.filename.endswith('/'+name)]
            if len(matches)!=1:raise ValueError('Validation CSV member missing or ambiguous: '+name)
            raw=z.read(matches[0])
    if sha(raw)!=spec['source_sha256']:raise ValueError('Validation station hash changed: '+name)
    return raw


def measurements(raw,spec):
    string=raw.decode(spec['encoding'])
    lines=io.StringIO(string)
    sample=''.join(lines.readline() for _ in range(40))
    try:delimiter=csv.Sniffer().sniff(sample,delimiters=',;\t').delimiter
    except csv.Error:delimiter=max(',;\t',key=string.partition('\n')[0].count)
    header=next(csv.reader(io.StringIO(string),delimiter=delimiter))
    if header!=spec['header'] or any(header.count(k)!=1 for k in FIELDS):raise ValueError('Positional schema mismatch')
    # Unrelated columns can have duplicate names. Read only the pinned timestamp and four channels.
    names=['p'+str(i) for i in range(len(header))]
    use=[names[header.index(k)] for k in FIELDS]
    df=pd.read_csv(io.StringIO(string),sep=delimiter,header=0,names=names,usecols=use,
                   low_memory=False,skip_blank_lines=False,index_col=False)
    if len(df)!=spec['rows']:raise ValueError('Source row count mismatch')
    stamp=pd.to_datetime(df[use[0]].astype(str),format='ISO8601',utc=True,errors='raise')
    if stamp.isna().any():raise ValueError('Missing source timestamp')
    t=stamp.to_numpy(dtype='datetime64[ns]').astype(np.int64)
    values = np.column_stack([pd.to_numeric(df[c],errors='coerce').to_numpy(dtype=np.float64,na_value=np.nan) for c in use[1:]])
    return t,values


def masks(t,finite):
    if not len(t) or len(finite)!=len(t) or np.any(t[1:]<=t[:-1]):
        raise ValueError('Timestamps must be unique and strictly increasing. Check the source schema.')
    n=len(t)
    history=np.zeros(n,bool)
    if n>=12:
        complete=np.r_[0,np.cumsum(finite.all(axis=1))]
        links=np.r_[0,np.cumsum(np.diff(t)!=STEP)]
        history[11:]=(complete[12:]-complete[:-12]==12)&(links[11:]-links[:-11]==0)
    good_power=history.copy()
    good_bundle=history.copy()
    for h in (3,6):
        target=t+h*STEP
        idx=np.searchsorted(t,target)
        idx=np.minimum(idx,n-1)
        present=t[idx]==target
        good_power&=present&finite[idx,0]
        good_bundle&=present&finite[idx].all(1)
    return history,good_power,good_bundle


def ns(v):
    return pd.Timestamp(v).value
