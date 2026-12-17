set -u
date -u
nvidia-smi --query-gpu=index,pci.bus_id,uuid,name,memory.used,memory.total --format=csv
nvidia-smi --query-compute-apps=pid,process_name,used_gpu_memory --format=csv
tmux list-sessions 2>&1 || true
/mnt/conda/wangxiaoyu/rua/env/bin/python - <<'PY'
import json,importlib.metadata
from pathlib import Path
print(json.dumps({k:importlib.metadata.version(k) for k in ['torch','transformers','rpent','rpent-openpi','rpent-rlinf']}))
for name in ['logs/download_complete.json','checkpoints/pi05_libero_130/model.safetensors','RPent/rpent/robots/components/pi05_vla_server.py']:
 p=Path('/home/wangxiaoyu/rua')/name
 print('PATH',name,p.exists(),p.stat().st_size if p.exists() else None)
PY
