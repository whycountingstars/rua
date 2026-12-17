set -eu
python3 - <<'PY'
import os,signal,time
from pathlib import Path
active=[];curl=[]
for p in Path('/proc').iterdir():
 if not p.name.isdigit():continue
 try:
  if p.stat().st_uid!=os.getuid():continue
  argv=(p/'cmdline').read_bytes().split(b'\0')
 except (FileNotFoundError,PermissionError):continue
 if b'/home/wangxiaoyu/rua/worker_b2/b2_download.py' in argv and b'python' in argv[0]:
  active.append(int(p.name))
 if argv[0].endswith(b'curl') and any(a.startswith(b'/mnt/conda/wangxiaoyu/rua/cache/B2_qwen35_parts/') for a in argv):
  curl.append(int(p.name))
print('B2_DOWNLOAD_ACTIVE',active,'B2_RANGE_PIDS',curl)
if active:raise SystemExit('Download owner still active; no cleanup/resume allowed')
for pid in curl:os.kill(pid,signal.SIGTERM)
time.sleep(1)
for pid in curl:
 if Path(f'/proc/{pid}').exists():os.kill(pid,signal.SIGKILL)
print('B2_RANGE_CHILDREN_CONFIRMED_EXITED')
PY
