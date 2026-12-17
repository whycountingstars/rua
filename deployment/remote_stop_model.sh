set -eu
if tmux has-session -t rua-pi05 2>/dev/null; then tmux send-keys -t rua-pi05 C-c; echo RUA_MODEL_STOP_REQUESTED; else echo RUA_MODEL_NOT_RUNNING; fi
for attempt in 1 2 3 4 5 6 7 8 9 10; do
  if ! tmux has-session -t rua-pi05 2>/dev/null; then break; fi
  sleep 1
done
python3 - <<'PY'
import os, signal, time
from pathlib import Path
expected=b'/home/wangxiaoyu/rua/serve_remote.py'
owned=[]
for entry in Path('/proc').iterdir():
    if not entry.name.isdigit(): continue
    try:
        if entry.stat().st_uid==os.getuid() and expected in (entry/'cmdline').read_bytes().split(b'\0'):
            os.kill(int(entry.name),signal.SIGTERM)
            owned.append(int(entry.name))
    except (FileNotFoundError,ProcessLookupError): pass
for _ in range(5):
    if not any(Path('/proc',str(pid)).exists() for pid in owned): break
    time.sleep(1)
for pid in owned:
    path=Path('/proc',str(pid))
    try:
        if expected in (path/'cmdline').read_bytes().split(b'\0'):
            os.kill(pid,signal.SIGKILL)
    except (FileNotFoundError,ProcessLookupError): pass
print('TASK_MODEL_PROCESSES_STOPPED',owned)
PY
nvidia-smi --query-gpu=index,uuid,memory.used,memory.total --format=csv
