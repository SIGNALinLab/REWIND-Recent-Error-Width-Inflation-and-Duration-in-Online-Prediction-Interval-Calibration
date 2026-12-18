import sys
import numpy as np
from timesfm_config import ROOT, PROTOCOL, Q

EXPECTED_CONFIG={
 'input_patch_len':32,'input_transform':'identity','linear_detrending_threshold':.5,
 'output_patch_len':64,'quantiles':Q,
 'residual_block_config':dict(activation='relu',dropout=0.,hidden_dims=1280,identity_skip=False,output_dims=1280,prenorm='none',use_bias=False),
 'transformer_config':dict(num_layers=20,transformer=dict(attention_norm='rms',causal_attention=True,debug_no_masking=False,
 deterministic=True,feedforward_norm='rms',ff_activation='relu',hidden_dims=1280,max_variates=32,model_dims=1280,num_heads=16,
 paired_token_skip_second=False,qk_norm='rms',training=True,use_bias=False,use_memory_efficient_attention=True,
 use_rope_seq=True,use_rope_var=False,use_sdpa=True,v_norm='none'),use_remat=True),
 'use_frozen_running_stats':False,'use_iterative_cpm_revin':True,'use_linear_detrending':True,
 'use_stitching':True,'use_variate_attention':True,'value_clip':1e20}

def make_inputs(x,method):
    a=np.asarray(x[:,-method['history']:,:],dtype=np.float32)
    if a.ndim!=3 or a.shape[2]!=4 or a.shape[1]!=method['history'] or not np.isfinite(a[:,-12:]).all():
        raise ValueError('Unexpected matched past context.')
    target=[np.array(row[:,0],copy=True) for row in a]
    past=[np.array(row[:,1:].T,copy=True) for row in a] if method['channels']==4 else None
    return target,past

def load_model(cache):
    import torch
    sys.path.insert(0,str(ROOT/'vendor'))
    from timesfm3 import TimesFM3Evaluator,ModelConfig
    model=TimesFM3Evaluator(ModelConfig(checkpoint_path=str(cache),device='cuda',per_core_batch_size=2,
        local_files_only=True,use_sdpa=True))
    from safetensors import safe_open
    state=model.model.state_dict()
    with safe_open(str(cache/'model.safetensors'),framework='pt',device='cpu') as saved:
        if set(saved.keys())!=set(state):raise RuntimeError('Checkpoint/model state keys do not match exactly.')
        for key,value in state.items():
            if tuple(saved.get_slice(key).get_shape())!=tuple(value.shape):raise RuntimeError('Checkpoint tensor shape mismatch: '+key)
    del state
    model.model.float().eval()
    if any(p.dtype!=torch.float32 or p.device.type!='cuda' for p in model.model.parameters()):
        raise RuntimeError('Model must run entirely in CUDA FP32.')
    return model

def predict(model,inputs,batch_size):
    target,past=inputs
    # Symmetric averaging doubles the internal query count.
    model.config.per_core_batch_size=2*batch_size
    out=list(model.predict_batch(contexts=target,past_only_covariates=past,past_future_covariates=None,
                                horizon=6,**PROTOCOL['predict_options']))
    if len(out)!=len(target):raise ValueError('Forecast count mismatch.')
    q=np.stack([o.quantiles for o in out]).astype(np.float32)
    if q.shape!=(len(target),6,9) or not np.isfinite(q).all():raise ValueError('Invalid model forecasts.')
    for o in out:np.testing.assert_array_equal(o.forecast,o.quantiles[:,4])
    return q
