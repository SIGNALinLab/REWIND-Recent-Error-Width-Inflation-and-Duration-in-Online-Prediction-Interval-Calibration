from pathlib import Path
from zipfile import ZipFile
import numpy as np
import pandas as pd
from result_storage import output, sha, dump, check_pause

SIZE=3271447137

MD5='e32a9216f2d3243e7cf9f6ca5ffad685'

MIN=60*10**9

DAY=1440*MIN

BEGIN=pd.Timestamp('2020-01-01',tz='UTC').value

END=BEGIN+28*DAY

POWER=['Effekt 1','Flow 1','Temperatur 1','Temperatur 2']

UNITS=['Enhed9','Enhed8','Enhed6','Enhed7']

COLS=['CustomerID','MeterID','Målertype','Aflæsningstidspunkt',*POWER,*UNITS]

LOCAL_START='2019-11-01'

LOCAL_END='2020-02-03'

def parse_time(series):
    # The publisher uses day-month-year, including dates ambiguous under US parsing.
    t=pd.to_datetime(series,format='%d-%m-%Y %H:%M:%S',errors='raise')
    return t

def read_member(job):
    archive,name,dest=job
    stats={'member':name,'scanned':0,'kept':0,'unit_mismatches':[0]*4}
    with output(dest) as tmp, ZipFile(archive) as z, z.open(name) as stream:
        import gzip
        with gzip.open(tmp,'wt',encoding='utf-8',newline='') as out:
            out.write('customer,meter,t,power,flow,supply,return_temp\n')
            for f in pd.read_csv(stream,usecols=COLS,dtype=str,encoding='utf-8-sig',chunksize=100000):
                check_pause(); stats['scanned']+=len(f)
                f=f[f['Målertype'].str.strip().str.upper().eq('MULTICAL 403')].copy()
                if f.empty: continue
                dates=parse_time(f['Aflæsningstidspunkt'])
                keep=(dates>=LOCAL_START)&(dates<LOCAL_END)
                f=f.loc[keep].copy()
                if f.empty: continue
                if f[['MeterID','CustomerID']].isna().any().any(): raise ValueError('Missing 403 identifier')
                f['t']=(dates[keep].astype('datetime64[ns]').astype('int64')-60*MIN)
                for k,(col,unit,allowed) in enumerate(zip(POWER,UNITS,[['kw'],['m3/h','m³/h'],['c','°c'],['c','°c']])):
                    ok=f[unit].str.strip().str.lower().isin(allowed)
                    stats['unit_mismatches'][k]+=int((~ok&f[col].notna()).sum())
                    f[col]=pd.to_numeric(f[col].where(ok),errors='coerce').replace([np.inf,-np.inf],np.nan)
                f[['CustomerID','MeterID','t',*POWER]].to_csv(out,header=False,index=False)
                stats['kept']+=len(f)
    stats['sha256']=sha(dest)
    dump(dest.with_suffix('.json'),stats)
    return name

def sample(frame):
    cols=['power','flow','supply','return_temp']
    frame=frame[['t',*cols]].drop_duplicates()
    clash=frame.t.duplicated(keep=False)
    frame.loc[clash,cols]=np.nan
    f=frame.drop_duplicates('t').sort_values('t')
    t=f.t.to_numpy(dtype=np.int64); x=f[cols].to_numpy(float)
    if len(t)<13:return None
    gaps=np.diff(t)
    windows=np.lib.stride_tricks.sliding_window_view(x,12,axis=0).transpose(0,2,1)
    regular=np.lib.stride_tricks.sliding_window_view((gaps>=45*MIN)&(gaps<=75*MIN),11).all(axis=1)
    idx=np.flatnonzero(np.isfinite(windows).all(axis=(1,2)) & regular)+11
    now=t[idx]; nxt=np.minimum(idx+1,len(t)-1); dt=t[nxt]-now
    y=np.where((dt>=55*MIN)&(dt<=65*MIN),x[nxt,0],np.nan)
    history=np.flatnonzero((now+65*MIN<BEGIN-DAY)&np.isfinite(y))
    online=np.flatnonzero((now>=BEGIN-DAY)&(now<END))
    count=int(((now>=BEGIN)&(now<END)&np.isfinite(y)).sum())
    info={'historical_usable':len(history),'test_usable':count,'conflicting_times':int(frame.loc[clash,'t'].nunique())}
    if len(history)<512 or count<168:return info,None
    take=np.r_[history[-512:],online]
    return info,dict(t=now[take],y=y[take],dt_min=dt[take]/MIN,x=windows[idx[take]-11].astype(np.float32))

def download(existing=None):
    """Only the verified local public archive is eligible for this offline trial."""
    if not existing:
        raise ValueError("Supply the verified Aalborg archive.")
    path = Path(existing)
    if not path.is_file() or path.stat().st_size != SIZE or sha(path, 'md5') != MD5:
        raise ValueError("The public data size or publisher checksum changed.")
    return path

import hashlib
from concurrent.futures import ProcessPoolExecutor
from result_storage import load, npz, plan

def enroll(archive,workers,dest):
    stage=dest/'source_chunks';stage.mkdir(exist_ok=True)
    with ZipFile(archive) as z:
        names=sorted(n for n in z.namelist() if n.startswith('01_Data/01_anonymised_raw_data/') and n.endswith('.csv'))
    if len(names)!=25:raise ValueError('Raw archive member count mismatch')
    chunks=[stage/(Path(n).stem+'.csv.gz') for n in names]
    todo=[]
    for n,c in zip(names,chunks):
        rec=c.with_suffix('.json')
        if not (c.exists() and rec.exists() and sha(c)==load(rec)['sha256']):todo.append((archive,n,c))
    if todo:
        with ProcessPoolExecutor(max_workers=workers) as pool:
            for name in pool.map(read_member,todo):plan('[completed] Source slice '+Path(name).name)
    dump(dest/'source_inventory.json',[load(c.with_suffix('.json')) for c in chunks])
    # Only the three winter months of one meter type are staged; parse groups across all source files.
    pieces=[pd.read_csv(c,dtype={'customer':str,'meter':str}) for c in chunks
            if load(c.with_suffix('.json'))['kept']]
    f=pd.concat(pieces,ignore_index=True) if pieces else pd.DataFrame(columns=['customer','meter'])
    multi=set(f.groupby('meter').customer.nunique().loc[lambda s:s>1].index)
    grouped=f.groupby(['customer','meter'],sort=False)
    records=[];chosen=[];customers=set()
    key=lambda pair:hashlib.sha256(('E34-AAL-1|'+'|'.join(pair)).encode()).hexdigest()
    for pair in sorted(grouped.groups,key=key):
        check_pause(); customer,meter=pair; label=key(pair)
        record={'id':label}
        data=None
        if meter in multi: record['status']='ambiguous_meter_identity'
        else:
            result=sample(grouped.get_group(pair))
            if result is None:record['status']='fewer_than_13_reads'
            else:
                info,data=result;record.update(info)
                if data is None:record['status']='insufficient_history_or_scored_issues'
                elif customer in customers:record['status']='customer_already_selected'
                elif len(chosen)>=32:record['status']='eligible_beyond_cap'
                else:
                    customers.add(customer);chosen.append(label);record['status']='included'
                    npz(dest/'inputs'/(label+'.npz'),**data)
        records.append(record)
    dump(dest/'enrollment.json',dict(selected=chosen,meters=records,customers_selected=len(chosen)))
    return chosen

