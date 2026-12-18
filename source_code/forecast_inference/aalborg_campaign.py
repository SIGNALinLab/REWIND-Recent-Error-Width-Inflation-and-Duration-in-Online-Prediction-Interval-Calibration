import gc
import importlib.metadata
import subprocess
import time
from datetime import datetime, timezone
from zipfile import BadZipFile
import numpy as np
from result_storage import WORK, dump, check_pause, plan, npz
from aalborg_scores import ENGINES

def utc():
    return datetime.now(timezone.utc).isoformat()

def log_status(stage,**kwargs):
    dump(WORK/'status.json',dict(stage=stage,updated=utc(),**kwargs))

def telemetry(policy):
    result=subprocess.run(['nvidia-smi','-i','0','--query-gpu=temperature.gpu','--format=csv,noheader,nounits'],
                          capture_output=True,text=True,timeout=10,check=True)
    temp=int(result.stdout.strip())
    if temp>=policy['pause_temp']:
        raise InterruptedError(f'GPU temperature {temp} C passed the run pause threshold. Check the PC before resuming.')
    return temp

def pinned_env():
    required={'torch':'2.7.1','numpy':'2.1.3','pandas':'2.3.3','chronos-forecasting':'2.2.2','transformers':'4.57.6','safetensors':'0.8.0','huggingface-hub':'0.36.2'}
    actual={k:importlib.metadata.version(k) for k in required}
    for k,v in required.items():
        if actual[k].split('+')[0]!=v:raise RuntimeError(f'Use your original E21 Python. Expected {k} {v}, found {actual[k]}.')
    return actual

def valid_chunk(path,t):
    if not path.exists():return False
    try:
        with np.load(path,allow_pickle=False) as d:
            return (np.array_equal(d['t'],t) and d['q'].shape==(len(t),3)
                    and d['q'].dtype==np.float32 and np.isfinite(d['q']).all())
    except (OSError,ValueError,EOFError,KeyError, BadZipFile):return False

def forecasts(dest,ids,cache,policy):
    from foundation_gpu import configure_cuda,load_model,predict
    import torch
    ceiling=configure_cuda(dest)
    _,total_bytes=torch.cuda.mem_get_info()
    ceiling=min(ceiling,6*1024**3)
    torch.cuda.set_per_process_memory_fraction(ceiling/total_bytes)
    dump(dest/'gpu_settings.json',dict(**policy,gpu_allocator_ceiling_bytes=int(ceiling)))
    # Keep all pending counts and ETA independent of the observed external errors.
    for engine in ENGINES:
        jobs=[];total=0
        for meter in ids:
            with np.load(dest/'inputs'/(meter+'.npz'),allow_pickle=False) as f:t=f['t']
            for i in range(0,len(t),32):
                path=dest/'gpu'/engine/meter/f'{i:06d}.npz'
                if not valid_chunk(path,t[i:i+32]):jobs.append((meter,i,path));total+=len(t[i:i+32])
        if not jobs:plan('[completed] Verified cached forecasts for '+engine);continue
        temp=telemetry(policy)
        model=load_model(engine,cache[engine])
        # Engineering check on artificial contexts only; no external outcome is used.
        grid=np.arange(12,dtype=np.float32)
        proof=np.stack([np.column_stack((4+grid/5,.7+grid/100,60+grid/20,35+grid/30)),
                        np.column_stack((9-grid/5,.4+grid/80,65-grid/20,32+grid/10))])
        solo=predict(model,engine,proof[:1],12)[0]
        together=predict(model,engine,proof,12)[0] if policy['batch']>=2 else predict(model,engine,proof[:1],12)[0]
        rt,at=(2e-5,.005) if engine=='chronos2' else (5e-4,5e-4)
        np.testing.assert_allclose(solo,together,rtol=rt,atol=at)
        dump(dest/(engine+'_qualification.json'),dict(passed=True,requested_batch=policy['batch'],
             max_difference=float(np.abs(solo-together).max())))
        started=time.monotonic();done=0;loaded=None;batch=policy['batch'];checked=0
        for meter,i,path in jobs:
            check_pause()
            if meter!=loaded:
                with np.load(dest/'inputs'/(meter+'.npz'),allow_pickle=False) as f:t=f['t'];x=f['x']
                loaded=meter
            stop=min(i+32,len(t));q=[];k=i
            while k<stop:
                check_pause()
                if time.monotonic()-checked>5:
                    temp=telemetry(policy);checked=time.monotonic()
                j=min(k+batch,stop)
                try: pred=predict(model,engine,x[k:j],12);torch.cuda.synchronize()
                except torch.cuda.OutOfMemoryError:
                    if batch==1:raise
                    batch=max(1,batch//2);gc.collect();torch.cuda.empty_cache();continue
                q.append(pred[:,0,:].copy());k=j
                time.sleep(policy['rest_seconds'])
            npz(path,t=t[i:stop],q=np.concatenate(q));done+=stop-i
            rate=done/max(.001,time.monotonic()-started)
            log_status('gpu',engine=engine,done_this_launch=done,remaining_this_engine=total-done,
                       this_engine_eta_minutes=round((total-done)/rate/60,1),gpu_c=temp)
            if i==0 or done==total:print(f'{engine}: {done}/{total} pending origins processed this launch.',flush=True)
        del model;gc.collect();torch.cuda.empty_cache()
        plan('[completed] '+engine+' external forecasts. [pending] Matched scoring and verification.')
