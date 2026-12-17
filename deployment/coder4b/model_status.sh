set -eu
tail -n 12 /home/wangxiaoyu/rua/logs/coder_model.log 2>/dev/null || true
curl -q -sS --max-time 3 http://127.0.0.1:18829/health || true
nvidia-smi --query-gpu=index,name,memory.used,memory.total,utilization.gpu --format=csv
