import hashlib
import io
from pathlib import Path
from zipfile import ZipFile
import numpy as np
import pandas as pd
from german_matched_calibrators import MINUTE, replay_arrays


















FIELDS=['p_net_meter_heat_power','p_net_meter_flow','p_net_supply_temperature','p_net_return_temperature']








def require(ok,msg):
    if not ok:
        raise ValueError(msg)













def station_source(path, meta):
    member=meta['member']
    if path.is_dir():
        direct=path/member
        opts=[direct] if direct.is_file() else [p for p in path.rglob(Path(member).name) if p.as_posix().lower().endswith('/'+member.lower())]
        require(len(opts)==1,'Expected one station file in '+str(path)+' for '+member)
        buf=opts[0].read_bytes()
    else:
        with ZipFile(path) as z:
            names=[n for n in z.namelist() if ('/'+n.replace(chr(92),'/')).lower().endswith('/'+member.lower())]
            require(len(names)==1,'Expected one ZIP member for '+member)
            buf=z.read(names[0])
    require(hashlib.sha256(buf).hexdigest()==meta['source_sha256'],'PreDist source digest differs: '+member)
    header=buf.splitlines()[0].decode(meta['encoding'])
    sep=max((';',',','\t'),key=header.count)
    raw=pd.read_csv(io.BytesIO(buf),sep=sep,encoding=meta['encoding'],usecols=['timestamp',*FIELDS],dtype=str)
    for col in FIELDS:
        raw[col]=pd.to_numeric(raw[col].str.replace(',','.',regex=False),errors='coerce')
    times=pd.to_datetime(raw.pop('timestamp'),utc=True,format='mixed',errors='raise')
    raw.index=pd.DatetimeIndex(times).as_unit('ns').asi8
    # Identical duplicate records are interchangeable. Ambiguity requires review.
    if raw.index.has_duplicates:
        dup=raw.loc[raw.index.duplicated(keep=False)]
        require((dup.groupby(level=0).nunique(dropna=False)<=1).all().all(),'Conflicting duplicate source timestamps')
        raw=raw[~raw.index.duplicated()]
    return raw[FIELDS]
def contexts(raw,t,y):
    target=raw[FIELDS[0]]
    seen=np.column_stack([target.reindex(t+lead*MINUTE).to_numpy() for lead in (30,60)])
    valid=np.isfinite(y)
    require(np.isfinite(seen[valid]).all(),'Could not resolve historical meter targets on the E33 clock')
    factors=[v for v in (1.,.001,1000.) if np.allclose(seen[valid]*v,y[valid],rtol=2e-6,atol=1e-6)]
    require(bool(factors),'Raw power does not reproduce E33 labels, check units and time zone')
    times=t[:,None]-np.arange(11,-1,-1)[None,:]*10*MINUTE
    seq=raw.reindex(times.ravel()).to_numpy().reshape(len(t),12,4)
    require(np.isfinite(seq).all(),'Missing exact E33 context in original source')
    power=seq[:,:,0]*factors[0]
    spans=np.ptp(seq,axis=1)
    step=np.diff(power,axis=1)
    # Test equal ten-minute increments at the precision of the model input.
    ulp=np.spacing(np.maximum(1.,np.abs(power).max(axis=1)).astype('float32')).astype(float)
    affine=np.max(np.abs(step-step[:,[0]]),axis=1)<=4*ulp
    return power,spans[:,0]==0,(spans==0).all(axis=1),affine

def summarize_rows(rows):
    f=pd.concat(rows,ignore_index=True)
    w=f.upper_kw-f.lower_kw
    empty=f.lower_kw>f.upper_kw
    finite=np.isfinite(w)&~empty
    f['covered']=((f.observed_kw>=f.lower_kw)&(f.observed_kw<=f.upper_kw)).astype(float)
    f['score']=np.where(finite,(w+10*((f.lower_kw-f.observed_kw).clip(lower=0)+(f.observed_kw-f.upper_kw).clip(lower=0)))/f.historical_scale_kw,np.nan)
    f['width_kw']=np.where(finite,w,np.nan)
    f['nonfinite_or_empty']=(~finite).astype(int)
    metrics=['score','width_kw','covered','nonfinite_or_empty']
    origin=f.groupby(['lead_min','method','issue_ns','flat_power','flat_all','affine_power'])[metrics].mean().reset_index()
    # For any unbounded/empty output, retain coverage and flag that the mean score cannot be ranked.
    tables=[]
    for label,sub in [('all',origin),('exclude_flat_power',origin[~origin.flat_power]),('exclude_flat_all',origin[~origin.flat_all]),('exclude_affine_power',origin[~origin.affine_power])]:
        g=sub.groupby(['lead_min','method']).agg(score=('score','mean'),width_kw=('width_kw','mean'),covered=('covered','mean'),n=('issue_ns','size'),bad_fraction=('nonfinite_or_empty','mean')).reset_index()
        g.loc[g.bad_fraction>0,['score','width_kw']]=np.nan
        tables.append(g.assign(screen=label))
    return pd.concat(tables,ignore_index=True)
