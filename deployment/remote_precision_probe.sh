set -eu
python3 - <<'PY'
import subprocess
query=subprocess.check_output(['nvidia-smi','--query-gpu=memory.used','--format=csv,noheader,nounits'],text=True)
if not query.splitlines() or int(query.splitlines()[0])>=512:
    raise SystemExit('GPU_0_NOT_IDLE')
PY
CUDA_VISIBLE_DEVICES=0 OMP_NUM_THREADS=4 /mnt/conda/wangxiaoyu/rua/env/bin/python - <<'PY'
import json,torch
from pathlib import Path
result={'name':torch.cuda.get_device_name(0),'bf16_supported':torch.cuda.is_bf16_supported()}
for dtype in [torch.bfloat16,torch.float16]:
    try:
        x=torch.ones((32,32),device='cuda',dtype=dtype)
        y=x@x
        torch.cuda.synchronize()
        result[str(dtype)]={'passed':bool(torch.isfinite(y).all()),'value':float(y[0,0])}
    except Exception as exc:
        result[str(dtype)]={'passed':False,'error_type':type(exc).__name__,'error':str(exc)}
Path('/home/wangxiaoyu/rua/logs/precision_probe.json').write_text(json.dumps(result,indent=2))
print(json.dumps(result,indent=2))
PY
