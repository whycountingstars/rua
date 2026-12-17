set -eu
python3 - <<'PY'
import os, signal, time
from pathlib import Path
needle='/home/wangxiaoyu/rua/serve_coder.py'
owned=[]
for p in Path('/proc').iterdir():
 if not p.name.isdigit(): continue
 try:
  if p.stat().st_uid != os.getuid(): continue
  argv=(p/'cmdline').read_bytes().split(b'\0')
 except (FileNotFoundError, PermissionError): continue
 if needle.encode() in argv and b'python' in argv[0]:
  owned.append(int(p.name)); os.kill(int(p.name),signal.SIGTERM)
for _ in range(40):
 if all(not Path(f'/proc/{pid}').exists() for pid in owned): break
 time.sleep(.25)
for pid in owned:
 if Path(f'/proc/{pid}').exists(): os.kill(pid,signal.SIGKILL)
print('STOPPED_TASK_CODER_PIDS',owned)
PY
if tmux has-session -t rua-coder-model 2>/dev/null; then tmux kill-session -t rua-coder-model; fi
nvidia-smi --query-gpu=index,memory.used,utilization.gpu --format=csv
