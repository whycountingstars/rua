set -u
RC_CODE=/home/wangxiaoyu/rua/robot_campaign_20261211
date --iso-8601=seconds
tmux list-sessions 2>/dev/null || true
python3 - <<'PY'
import json,pathlib
r=pathlib.Path('/home/wangxiaoyu/rua/robot_campaign_20261211/overnight_20261212')
for p in sorted(r.glob('**/results/episodes.jsonl')):
 rows=[json.loads(line) for line in p.read_text().splitlines() if line.strip()]
 print(str(p.relative_to(r)),json.dumps([{'seed':x['seed'],'success':x['success'],'class':x['failure_class'],'calls':x['primitive_calls'],'seconds':x['remote_wall_seconds']} for x in rows]))
for name in ['baseline_v1','resident_v1','projection_v1','fast_shared_v1']:
 p=r/name/'commands.json'
 if p.is_file():
  x=json.loads(p.read_text());print(name,'commands',len(x),'last',json.dumps(x[-1]))
for name in ['baseline_v1/resource_stop.json','resident_v1/resource_stop.json','resident_v1/finished.json','projection_v1/finished.json','fast4b_uploaded_verified.json','fast_service_failed.json']:
 p=r/name
 if p.is_file(): print(name,p.read_text())
for name in ['resident_v1.log','logiv_run_v1.log','projection_v1.log','fast_service_v1.log','fast_shared_v1.log']:
 p=r/name
 if p.is_file():print(name,'\n'.join(p.read_text(errors='replace').splitlines()[-3:]))
for p in sorted(r.glob('*.exit')):print(p.name,p.read_text().strip())
PY
