set -eu
isee --json news
nvidia-smi --query-gpu=index,uuid,name,memory.used,memory.total,utilization.gpu --format=csv
nvidia-smi --query-compute-apps=pid,gpu_uuid,process_name,used_gpu_memory --format=csv
/mnt/conda/wangxiaoyu/rua/coder-env/bin/python - <<'PY'
import json, torch, transformers
from pathlib import Path
print(json.dumps(dict(torch=torch.__version__,transformers=transformers.__version__,cuda_available=torch.cuda.is_available(),device_count=torch.cuda.device_count())))
root=Path('/home/wangxiaoyu/rua')
print((root/'logs/coder_download_complete.json').read_text())
print((root/'logs/coder_environment.json').read_text())
PY
