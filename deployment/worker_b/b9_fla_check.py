import importlib.metadata
import json
import sys

sys.path.insert(0,'/home/wangxiaoyu/rua/worker_b9/fla032_deps')
import torch
from transformers.utils.import_utils import is_flash_linear_attention_available

print('CUDA_AVAILABLE',torch.cuda.is_available(),
      'FLA_AVAILABLE',is_flash_linear_attention_available(),flush=True)
try:
    from fla.ops.gated_delta_rule import chunk_gated_delta_rule

    print('FLA_DIRECT_IMPORT',chunk_gated_delta_rule.__module__,flush=True)
except Exception as exc:
    print('FLA_DIRECT_ERROR',repr(exc),flush=True)
from transformers.models.qwen3_5 import modeling_qwen3_5 as implementation  # noqa: E402

names=['causal_conv1d_fn','causal_conv1d_update','chunk_gated_delta_rule',
       'fused_recurrent_gated_delta_rule','FusedRMSNormGated']
print(json.dumps(dict(versions={name:importlib.metadata.version(name) for name in [
    'flash-linear-attention','fla-core','einops']},
    functions={n:None if getattr(implementation,n) is None else
               getattr(implementation,n).__module__ for n in names})),flush=True)
