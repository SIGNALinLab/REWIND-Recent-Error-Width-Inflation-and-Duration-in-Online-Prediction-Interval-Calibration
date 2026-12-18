import io
import json
import time
from importlib.metadata import version
from pathlib import Path
import numpy as np
import pandas as pd
from runtime_checks import GIB
from german_observation_clock import atomic, file_sha, save, member_bytes, measurements, masks
from german_lead_grid import build_case, scores
from foundation_gpu import predict
RESULTS = Path.cwd() / 'out' / 'german'
class SafetyPause(RuntimeError):
    pass





















def read(path):
    return json.loads(path.read_bytes())


def checked(path, identity):
    pin = path.with_suffix(path.suffix+'.receipt')
    if not path.is_file() or not pin.is_file(): return False
    try:
        r = read(pin)
        return r['campaign']==identity and r['sha256']==file_sha(path)
    except (ValueError, KeyError, OSError):
        return False


def commit(path, data, identity):
    atomic(path, data)
    save(path.with_suffix(path.suffix+'.receipt'), dict(campaign=identity,sha256=file_sha(path)))


def npbytes(**arrays):
    buf = io.BytesIO()
    np.savez_compressed(buf, **arrays)
    return buf.getvalue()


def status(message, **fields):
    save(RESULTS/'status.json', dict(message=message, **fields))
    print('Plan | '+message, flush=True)



















































def configure():
    import torch
    if not torch.cuda.is_available(): raise RuntimeError('CUDA unavailable in E21 Python')
    torch.set_num_threads(2)
    torch.set_num_interop_threads(1)
    torch.backends.cuda.matmul.allow_tf32=False
    torch.backends.cudnn.allow_tf32=False
    torch.backends.cudnn.deterministic=True
    torch.backends.cudnn.benchmark=False
    torch.backends.cuda.enable_flash_sdp(False)
    torch.backends.cuda.enable_mem_efficient_sdp(False)
    torch.backends.cuda.enable_math_sdp(True)
    torch.manual_seed(33)
    free,total=torch.cuda.mem_get_info()
    budget=min(6*GIB,free-2*GIB)
    if budget<3*GIB:raise SafetyPause('Insufficient GPU memory for the recovery profile')
    torch.cuda.set_per_process_memory_fraction(budget/total)
    return dict(torch=str(torch.__version__),cuda=str(torch.version.cuda),gpu=torch.cuda.get_device_name(),
                allocator_ceiling_gib=budget/GIB,numpy=np.__version__,pandas=pd.__version__,
                packages={k:version(k) for k in ('chronos-forecasting','transformers','safetensors','huggingface-hub')})




































def forecast_case(engine, model, batch, path, x, t, identity, monitor, check, cid, split):
    import torch
    parts=[]
    for start in range(0,len(x),32):
        check()
        end=min(start+32,len(x))
        chunk=path/engine/f'{start:06}.npz'
        if not checked(chunk,identity):
            pieces=[]
            cursor=start
            while cursor<end:
                check()
                stop=min(end,cursor+batch)
                tic=time.perf_counter()
                try:
                    got=predict(model,engine,x[cursor:stop],12)
                    torch.cuda.synchronize()
                except torch.cuda.OutOfMemoryError:
                    if batch==1:raise SafetyPause('Single CUDA forecast exceeded the allocator budget')
                    batch=1
                    torch.cuda.empty_cache()
                    continue
                monitor.pace_gpu(time.perf_counter()-tic)
                pieces.append(got[:,[2,5],:])
                cursor=stop
            commit(chunk,npbytes(t=t[start:end],q=np.concatenate(pieces)),identity)
            status(f'{split} {engine} {cid} saved {end}/{len(x)} forecast origins')
        with np.load(chunk,allow_pickle=False) as data:
            np.testing.assert_array_equal(t[start:end],data['t'])
            parts.append(data['q'])
    return np.concatenate(parts)

def station_inputs(archive, split, station, spec):
    t, values = measurements(member_bytes(archive, spec, split), spec)
    values *= [1.,.001,1.,1.] if station.startswith('M1__') else [.001,.000001,1.,1.]
    return t, values, masks(t, np.isfinite(values))
