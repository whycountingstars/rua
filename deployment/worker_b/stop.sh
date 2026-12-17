set -eu
python3 - <<'PY'
import os,signal,time
from pathlib import Path
needle=b'/home/wangxiaoyu/rua/worker_b/serve_coder.py'
owned=[]
for p in Path('/proc').iterdir():
    if not p.name.isdigit(): continue
    try:
        if p.stat().st_uid != os.getuid(): continue
        argv=(p/'cmdline').read_bytes().split(b'\0')
    except (FileNotFoundError,PermissionError): continue
    if needle in argv and b'python' in argv[0]:
        owned.append(int(p.name)); os.kill(int(p.name),signal.SIGTERM)
for _ in range(40):
    if all(not Path(f'/proc/{p}').exists() for p in owned): break
    time.sleep(.25)
for p in owned:
    if Path(f'/proc/{p}').exists(): os.kill(p,signal.SIGKILL)
print('B_STOPPED_EXACT_ARGV_PIDS',owned)
PY
if tmux has-session -t rua-B-coder-20261203 2>/dev/null; then tmux kill-session -t rua-B-coder-20261203; fi
nvidia-smi --query-gpu=index,name,memory.used,utilization.gpu --format=csv | tee /home/wangxiaoyu/rua/logs/B_20261203_r3/gpu_final.csv
