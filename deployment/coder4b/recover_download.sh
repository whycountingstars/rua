set -eu
# Only stop the exact task downloader, and wait for all thread-owned curl work.
python3 - <<'PY'
import os,signal,time
from pathlib import Path
owned=[]
for p in Path('/proc').iterdir():
 if not p.name.isdigit(): continue
 try:
  if p.stat().st_uid != os.getuid(): continue
  argv=(p/'cmdline').read_bytes().split(b'\0')
 except (FileNotFoundError,PermissionError): continue
 task_python=b'/home/wangxiaoyu/rua/download_coder.py' in argv and b'python' in argv[0]
 task_curl=b'curl' in argv[0] and any(a.startswith(b'/mnt/conda/wangxiaoyu/rua/cache/coder4b_parts') for a in argv)
 if task_python or task_curl: owned.append(int(p.name))
for pid in owned: os.kill(pid,signal.SIGTERM)
for _ in range(40):
 if all(not Path(f'/proc/{pid}').exists() for pid in owned): break
 time.sleep(.25)
assert all(not Path(f'/proc/{pid}').exists() for pid in owned), 'Downloader still alive'
print('STOPPED_OLD_DOWNLOADERS',owned)
PY
if tmux has-session -t rua-coder-download 2>/dev/null; then tmux kill-session -t rua-coder-download; fi
