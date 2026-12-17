set -u
date -u
tmux list-sessions 2>&1 || true
nvidia-smi --query-gpu=index,pci.bus_id,name,memory.used,memory.total,utilization.gpu --format=csv
nvidia-smi --query-compute-apps=pid,process_name,used_gpu_memory --format=csv
python3 - <<'PY'
import os
from pathlib import Path
for p in Path('/proc').iterdir():
 if not p.name.isdigit():continue
 try:
  if p.stat().st_uid!=os.getuid():continue
  argv=(p/'cmdline').read_bytes().split(b'\0')
 except (FileNotFoundError,PermissionError):continue
 owned=[a.decode() for a in argv if a.startswith(b'/home/wangxiaoyu/rua/worker_b2/')]
 if owned:print('B2_PID',p.name,owned)
PY
exit 0
