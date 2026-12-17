set -euo pipefail
python3 - <<'PY'
import json,pathlib,subprocess
r=pathlib.Path('/home/wangxiaoyu/rua/robot_campaign_20261211/overnight_20261212')
for directory in ['/home/wangxiaoyu/rua/worker_b8','/home/wangxiaoyu/rua/wheels','/mnt/conda/wangxiaoyu/rua/env/lib/python3.11/site-packages']:
 p=pathlib.Path(directory)
 if p.exists():
  print('packages',directory,[str(x) for x in p.glob('**/robosuite*whl')])
  if 'site-packages' in directory:
   print('existing_mesh',str(p/'robosuite/models/assets/bases/meshes/rethink_mount/pedestal.stl'),(p/'robosuite/models/assets/bases/meshes/rethink_mount/pedestal.stl').exists())
for name in ['resident_v1.exit','logiv_run_v1.exit','projection_v1.exit']:
 p=r/name
 print(name,p.read_text() if p.exists() else 'not_finished')
for name in ['resident_v1.log','logiv_run_v1.log','projection_v1.log']:
 p=r/name
 if p.exists():print(name,'\n'.join(p.read_text(errors='replace').splitlines()[-4:]))
print(subprocess.run(['tmux','list-sessions'],capture_output=True,text=True).stdout)
print(subprocess.run(['nvidia-smi','--query-gpu=uuid,memory.used','--format=csv,noheader'],capture_output=True,text=True).stdout)
PY
