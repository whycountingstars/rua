set -eu
timeout 20 python3 -u - <<'PY'
import json,pathlib,subprocess
base=pathlib.Path('/home/wangxiaoyu/rua/part_a_20261209')
for name in ['bbox40','seg40','bbox40_r2','seg40_r2']:
 result=base/name/'result.json'
 if result.exists():print(name,result.read_text(),flush=True)
 results=base/name/'training/results.csv'
 if results.exists():print(name,'CSV','\n'.join(results.read_text().splitlines()[-2:]),flush=True)
 log=base/(name+'.log')
 if log.exists():
  with log.open('rb') as handle:
   handle.seek(max(0,log.stat().st_size-3500))
   print(name,'LOG',handle.read().decode(errors='replace')[-2500:],flush=True)
print(subprocess.run(['tmux','list-sessions'],capture_output=True,text=True,timeout=5).stdout,flush=True)
print(subprocess.run(['nvidia-smi','--query-gpu=uuid,memory.used,utilization.gpu','--format=csv'],capture_output=True,text=True,timeout=12).stdout,flush=True)
PY
