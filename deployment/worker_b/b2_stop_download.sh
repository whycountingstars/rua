set -eu
python3 - <<'PY'
import os,signal,time
from pathlib import Path
owned=[]
for p in Path('/proc').iterdir():
 if not p.name.isdigit():continue
 try:
  if p.stat().st_uid!=os.getuid():continue
  argv=(p/'cmdline').read_bytes().split(b'\0')
 except (FileNotFoundError,PermissionError):continue
 if b'/home/wangxiaoyu/rua/worker_b2/b2_download.py' in argv and b'python' in argv[0]:
  owned.append(int(p.name))
 if argv[0].endswith(b'curl') and any(a.startswith(b'/mnt/conda/wangxiaoyu/rua/cache/B2_qwen35_parts/') for a in argv):
  owned.append(int(p.name))
for pid in owned:
 try:os.kill(pid,signal.SIGTERM)
 except ProcessLookupError:pass
time.sleep(2)
for pid in owned:
 if Path(f'/proc/{pid}').exists():
  try:os.kill(pid,signal.SIGKILL)
  except ProcessLookupError:pass
print('STOPPED_EXACT_B2_DOWNLOAD_OWNER_CHILDREN',owned)
PY
