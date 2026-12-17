set -eu
python3 - <<'PY'
import os,signal,time
from pathlib import Path
needles={b'/home/wangxiaoyu/rua/logs/B2_coder_ablation_20261203/output'}
owned=[]
for p in Path('/proc').iterdir():
 if not p.name.isdigit():continue
 try:
  if p.stat().st_uid!=os.getuid():continue
  argv=(p/'cmdline').read_bytes().split(b'\0')
 except (FileNotFoundError,PermissionError):continue
 if b'/home/wangxiaoyu/rua/worker_b2/b2_ablation.py' in argv and needles.intersection(argv):
  if b'python' in argv[0]:
   owned.append(int(p.name));os.kill(int(p.name),signal.SIGTERM)
print('B2_STALE_WAITER_SIGTERM',owned)
time.sleep(1)
for p in owned:
 if Path(f'/proc/{p}').exists():os.kill(p,signal.SIGKILL)
PY
