set -u
date -u
hostname
isee --help 2>&1 | head -n 65
isee --json resources 2>&1 | head -c 12000
nvidia-smi -L 2>&1
cat /proc/driver/nvidia/version 2>/dev/null
ls -d /proc/driver/nvidia/gpus/* 2>/dev/null
/mnt/conda/wangxiaoyu/rua/coder-env/bin/python - <<'PY'
import json, torch, transformers
print(json.dumps(dict(torch=torch.__version__,transformers=transformers.__version__,cuda_available=torch.cuda.is_available(),device_count=torch.cuda.device_count())))
PY
curl -q --noproxy '*' -sS --max-time 3 http://127.0.0.1:18829/health 2>&1 || true
tmux list-sessions 2>&1 || true
exit 0
