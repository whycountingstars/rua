set -u
date --iso-8601=seconds
python3 - <<'PY'
import pathlib,json
r=pathlib.Path('/home/wangxiaoyu/rua/robot_campaign_20261211')
for name in ['f_actual_v2','r_actual']:
 p=r/(name+'.exit'); log=r/'logs'/(name+'.log')
 print(json.dumps({'stage':name,'exit':p.read_text().strip() if p.exists() else None,'tail':log.read_text()[-3500:] if log.exists() else None}))
c=r/'F_pilot/campaign'
print('splits',[p.name for p in (c/'splits').glob('*.json')])
for name in ['logs','results','evidence']:
 for p in sorted((c/name).rglob('*')):
  if p.is_file() and p.suffix in {'.jsonl','.json','.log'}:
   print(str(p.relative_to(c)),p.stat().st_size,p.read_text()[-2200:])
PY
nvidia-smi --query-compute-apps=gpu_uuid,pid,process_name,used_gpu_memory --format=csv,noheader
