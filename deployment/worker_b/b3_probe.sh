set -u
date -u
nvidia-smi --query-gpu=index,pci.bus_id,uuid,name,memory.used,memory.total,utilization.gpu --format=csv
nvidia-smi --query-compute-apps=pid,gpu_uuid,process_name,used_gpu_memory --format=csv
tmux list-sessions 2>&1 || true
python3 - <<'PY'
import os
from pathlib import Path
for p in Path('/proc').iterdir():
 if not p.name.isdigit():continue
 try:
  if p.stat().st_uid!=os.getuid():continue
  argv=(p/'cmdline').read_bytes().split(b'\0')
 except (FileNotFoundError,PermissionError):continue
 scripts=[x.decode() for x in argv if x.endswith(b'.py') and b'/home/wangxiaoyu/rua/' in x]
 if scripts:print('TASK_PROCESS',p.name,scripts)
PY
exit 0
