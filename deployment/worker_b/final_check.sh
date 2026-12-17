set -u
date -u
tmux list-sessions 2>&1 || true
tail -n 8 /home/wangxiaoyu/rua/logs/B_original_console_20261203.log 2>/dev/null || true
python3 - <<'PY'
import os
from pathlib import Path
for p in Path('/proc').iterdir():
    if not p.name.isdigit(): continue
    try:
        if p.stat().st_uid != os.getuid(): continue
        argv=(p/'cmdline').read_bytes().split(b'\0')
    except (FileNotFoundError,PermissionError): continue
    if any(a in argv for a in [b'/home/wangxiaoyu/rua/worker_b/serve_coder.py',b'/home/wangxiaoyu/rua/worker_b/node_run.py',b'/home/wangxiaoyu/rua/worker_b/node_performance.py',b'/home/wangxiaoyu/rua/worker_b/node_original.py']):
        print('B_REMAINING_PID',p.name,argv)
PY
nvidia-smi --query-gpu=index,name,memory.used,utilization.gpu --format=csv
nvidia-smi --query-compute-apps=pid,process_name,used_gpu_memory --format=csv
curl -q --noproxy '*' -sS --max-time 3 http://127.0.0.1:18839/health 2>&1 || true
exit 0
