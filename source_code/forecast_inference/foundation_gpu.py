from pathlib import Path
import numpy as np
from runtime_checks import atomic_json, read_json, digest, GIB

CHRONOS_HASHES={'config.json':'ef1143bfdc9c0376d9a056eefca46cb4b1ec3d0ffacd541ff56feb40fb708031',
 'model.safetensors':'ddcda3c7508bf2528087723e98a20707cc04b7f370ae275a9fd88078ddba4f42'}

CQ=[.01,.025,.05,.1,.1587,.2,.25,.5,.75,.8,.8413,.9,.95,.975,.99]

def configure_cuda(run):
    import torch
    if not torch.cuda.is_available():raise RuntimeError('CUDA unavailable in E21 Python; no silent CPU fallback.')
    torch.set_num_threads(2);torch.set_num_interop_threads(1);torch.manual_seed(30)
    torch.backends.cuda.matmul.allow_tf32=False;torch.backends.cudnn.allow_tf32=False
    torch.backends.cudnn.benchmark=False
    torch.backends.cudnn.deterministic=True
    torch.backends.cuda.enable_flash_sdp(False);torch.backends.cuda.enable_mem_efficient_sdp(False);torch.backends.cuda.enable_math_sdp(True)
    free,total=torch.cuda.mem_get_info();budget=min(9*GIB,.9*total,free-1.25*GIB)
    if budget<4*GIB:raise RuntimeError('Insufficient free GPU memory. Let other GPU work finish and resume.')
    torch.cuda.set_per_process_memory_fraction(budget/total)
    info=dict(name=torch.cuda.get_device_name(0),capability=list(torch.cuda.get_device_capability(0)),
        total_gib=total/GIB,initial_free_gib=free/GIB,allocator_ceiling_gib=budget/GIB,
        dtype='float32',sdpa='math',torch_version=torch.__version__,tf32=False)
    old=Path(run)/'device_profile.json'
    if old.exists():
        prior=read_json(old)
        for key in ['name','capability','total_gib','dtype','sdpa','torch_version','tf32']:
            if prior[key]!=info[key]:raise RuntimeError('CUDA identity changed during resume: '+key)
    atomic_json(old,info);return budget

def model_caches(paths):
    from timesfm_config import REVISION,MODEL_SHA
    from timesfm_backend import EXPECTED_CONFIG
    chronos=Path(paths['chronos_cache'])
    for name,h in CHRONOS_HASHES.items():
        if not (chronos/name).is_file() or digest(chronos/name)!=h:raise RuntimeError('Missing/changed existing Chronos model: '+str(chronos/name))
    tf=Path(paths['timesfm_cache'])
    if not (tf/'model.safetensors').is_file() or digest(tf/'model.safetensors')!=MODEL_SHA or read_json(tf/'config.json')!=EXPECTED_CONFIG:
        raise RuntimeError('Existing pinned TimesFM cache not found/verified: '+str(tf)+'. Use --timesfm-cache PATH. No new installation or download was attempted.')
    return {'chronos2':chronos,'timesfm3':tf}

def load_model(backbone,cache):
    import torch
    if backbone=='timesfm3':
        from timesfm_backend import load_model as load
        return load(cache)
    from chronos import Chronos2Pipeline
    model=Chronos2Pipeline.from_pretrained(str(cache),device_map='cuda',torch_dtype=torch.float32,local_files_only=True)
    model.model.eval()
    if any(p.dtype!=torch.float32 or p.device.type!='cuda' for p in model.model.parameters()):raise RuntimeError('Chronos must use CUDA FP32.')
    return model

def predict(model,backbone,contexts,history_steps):
    import torch
    method=dict(history=history_steps,channels=4)
    with torch.inference_mode():
        if backbone=='timesfm3':
            from timesfm_backend import make_inputs,predict as tfpredict
            out=tfpredict(model,make_inputs(contexts,method),len(contexts))[:,:,[0,4,8]]
        else:
            inputs=[]
            for row in contexts:
                w=np.asarray(row[-history_steps:],np.float32)
                if not np.isfinite(w[-12:]).all():raise ValueError('Incomplete local context.')
                inputs.append({'target':w[:,0].copy(),'past_covariates':{k:w[:,j].copy() for j,k in enumerate(['flow','supply_temperature','return_temperature'],1)}})
            q,p=model.predict_quantiles(inputs=inputs,prediction_length=6,quantile_levels=CQ,
                batch_size=max(1,len(inputs)*4),context_length=history_steps,cross_learning=False,limit_prediction_length=False)
            convert=lambda z:np.asarray(z.detach().cpu().numpy() if hasattr(z,'detach') else z)
            q=np.stack([convert(z) for z in q]);p=np.stack([convert(z) for z in p])
            if q.shape!=(len(inputs),1,6,15) or p.shape!=(len(inputs),1,6):raise ValueError('Changed Chronos output signature.')
            np.testing.assert_array_equal(q[:,:,:,7],p);out=q[:,0][:,:,[3,7,11]]
    out=np.asarray(out,np.float32)
    if out.shape!=(len(contexts),6,3) or not np.isfinite(out).all():raise ValueError('Invalid foundation forecasts.')
    return out
