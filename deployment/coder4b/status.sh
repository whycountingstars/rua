set -eu
tmux list-sessions 2>/dev/null || true
tail -n 16 /home/wangxiaoyu/rua/logs/coder_setup.log
tail -n 20 /home/wangxiaoyu/rua/logs/coder_download.log
if test -f /home/wangxiaoyu/rua/checkpoints/coder4b/model.safetensors.index.json; then
python3 - <<'PY'
import json, collections
p='/home/wangxiaoyu/rua/checkpoints/coder4b/model.safetensors.index.json'
d=json.load(open(p))
print('SHARDS', collections.Counter(d['weight_map'].values()))
print('EXTRA_KEYS', [k for k,v in d['weight_map'].items() if 'extra' in v][:12])
PY
fi
nvidia-smi --query-gpu=index,name,memory.used,memory.total,utilization.gpu --format=csv
nvidia-smi --query-compute-apps=pid,process_name,used_gpu_memory --format=csv
