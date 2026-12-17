import hashlib

import torch


def digest(tensor):
    return hashlib.sha256(tensor.detach().cpu().contiguous().view(torch.uint8).numpy()
                          .tobytes()).hexdigest()


def merged_weight(base,a,b,alpha):
    assert base.ndim==a.ndim==b.ndim==2
    assert a.shape[1]==base.shape[1] and b.shape==(base.shape[0],a.shape[0])
    assert all(torch.isfinite(t).all() for t in [base,a,b])
    delta=(b.float()@a.float())*(alpha/a.shape[0])
    combined=base.float()+delta
    merged=combined.to(base.dtype)
    assert torch.isfinite(merged).all()
    return merged,dict(original_sha256=digest(base),delta_sha256=digest(delta),
                       merged_sha256=digest(merged),shape=list(base.shape),dtype=str(base.dtype),
                       delta_abs_max=float(delta.abs().max()),
                       rounding_abs_max=float((merged.float()-combined).abs().max()),
                       changed_elements=int((merged!=base).sum()))
