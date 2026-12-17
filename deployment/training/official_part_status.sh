set -eu
timeout 20 python3 -u - <<'PY'
import json,pathlib,subprocess
root=pathlib.Path('/mnt/conda/wangxiaoyu/rua/official_parts_20261209')
for name in ['transformers_compat.log']:
 path=root/name
 if path.exists():print(name,path.read_text()[-3000:],flush=True)
base=pathlib.Path('/home/wangxiaoyu/rua/part_a_20261209/official')
paths=sorted(base.glob('*run.log'),key=lambda p:p.stat().st_mtime,reverse=True)[:1]
for path in paths:
 with path.open('rb') as handle:
  handle.seek(max(0,path.stat().st_size-6500))
  print(str(path),handle.read().decode(errors='replace'),flush=True)
for path in base.glob('*/summary.json'):
 print(str(path),path.read_text(),flush=True)
print(subprocess.run(['tmux','list-sessions'],capture_output=True,text=True,timeout=5).stdout)
print(subprocess.run(['nvidia-smi','--query-gpu=uuid,memory.used,utilization.gpu','--format=csv'],capture_output=True,text=True,timeout=5).stdout)
PY
