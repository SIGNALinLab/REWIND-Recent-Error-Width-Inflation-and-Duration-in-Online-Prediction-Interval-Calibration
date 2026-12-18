from collections import deque
import numpy as np

def pace_intervals(t, lead, center, scale, y, hres, seed, pulse=lambda: None, emit=None):
    generator = np.random.default_rng(seed)
    size, cap, target = 30, 150, .8
    window = generator.integers(10,cap+1,size=size)
    decay = generator.uniform(.8,1.,size)
    factor = generator.uniform(.5,1.8,size)
    ages = np.arange(cap)
    count = np.minimum(window,len(hres))
    fitness = np.full(size,target)
    lineage = np.zeros(size, np.int32)
    weights = decay[:,None] ** ages
    eps = .001
    corr = 1.
    recent = deque(maxlen=80)
    member_at_issue = np.empty((len(t),size))
    lineage_at_issue = np.empty((len(t),size),np.int32)
    out = np.empty(len(t))
    ids = np.flatnonzero(np.isfinite(y))
    cut = np.searchsorted(t[ids]+lead,t,side='left')
    z = np.abs(y-center)/scale
    history = np.r_[hres, z[ids]]
    start, cursor = len(hres), 0
    for i, end in enumerate(cut):
        if i%256==0:
            pulse()
        while cursor < end:
            j = ids[cursor]
            survived = lineage_at_issue[j] == lineage
            hit = z[j] <= member_at_issue[j]
            fitness[survived] += .07*(hit[survived]-fitness[survived])
            count = np.minimum(count+1,window)
            recent.append(bool(z[j]<=out[j]))
            if len(recent)==recent.maxlen:
                cov = sum(recent)/len(recent)
                if cov < .78:
                    corr = min(1.25,corr*1.01)
                elif cov > .83:
                    corr = max(.85,corr/1.01)
            cursor += 1
            if cursor%15==0:
                order = np.argsort(np.abs(fitness-target),kind='stable')
                parents, kids = order[:10], order[-10:]
                window[kids] = np.rint(window[parents]+generator.normal(0,12,10)).clip(10,150).astype(int)
                decay[kids] = np.clip(decay[parents]+generator.normal(0,.02,10),.8,1.)
                factor[kids] = np.clip(factor[parents]+generator.normal(0,.12,10),.5,1.8)
                fitness[kids] = target+.9*(fitness[parents]-target)
                count[kids] = np.minimum(count[parents],window[kids])
                lineage[kids] += 1
                weights[kids] = decay[kids,None]**ages
        stop = start+cursor
        samples = history[max(0,stop-cap):stop][::-1]
        order = np.argsort(samples,kind='stable')
        ordered_weights = weights[:,order]*(order[None,:]<count[:,None])
        cumulative = np.cumsum(ordered_weights,axis=1)
        crossings = cumulative > target*cumulative[:,-1,None]
        member = factor*samples[order[np.argmax(crossings,axis=1)]]
        top = np.argsort(np.abs(fitness-target),kind='stable')[:5]
        mix = 1/(np.abs(fitness[top]-target)+eps)
        out[i] = corr*np.average(member[top],weights=mix)
        if emit is not None:
            selected_age = order[np.argmax(crossings[top],axis=1)]
            selected = stop - 1 - selected_age
            emit(i, selected, top, mix/mix.sum(), factor[top], corr, out[i])
        member_at_issue[i] = member
        lineage_at_issue[i] = lineage
    return np.stack((center-out*scale,center+out*scale),axis=-1)
