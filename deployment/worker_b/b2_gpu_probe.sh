set -u
date -u
nvidia-smi --query-gpu=index,pci.bus_id,name,memory.used,memory.total,utilization.gpu --format=csv 2>&1
isee --json me 2>&1 | head -c 6000
/mnt/conda/wangxiaoyu/rua/coder-env/bin/python - <<'PY'
import json,torch
print(json.dumps(dict(cuda_available=torch.cuda.is_available(),count=torch.cuda.device_count())))
PY
exit 0
