set -u
date -u
hostname
nvidia-smi --query-gpu=index,uuid,pci.bus_id,name,memory.used,memory.total,utilization.gpu --format=csv 2>&1
nvidia-smi --query-compute-apps=pid,gpu_uuid,process_name,used_gpu_memory --format=csv 2>&1
tmux list-sessions 2>&1
ps -u "$(id -u)" -o pid,args | grep -E 'training_a|worker_b|serve_coder|locator' | grep -v grep || true
df -h /home/wangxiaoyu /mnt/conda/wangxiaoyu
ls -d /home/wangxiaoyu/rua/checkpoints/* /mnt/conda/wangxiaoyu/rua/cache/* 2>/dev/null
/mnt/conda/wangxiaoyu/rua/coder-env/bin/python - <<'PY'
import json,torch
print(json.dumps(dict(cuda_available=torch.cuda.is_available(),count=torch.cuda.device_count())))
PY
exit 0
