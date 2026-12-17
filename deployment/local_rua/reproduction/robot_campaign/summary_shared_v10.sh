python3 - <<'PY'
import json,pathlib
r=pathlib.Path('/home/wangxiaoyu/rua/robot_campaign_20261211/overnight_20261212/fast_shared_v10')
print('exists',r.exists(),'finished',(r/'finished.json').is_file())
if (r/'commands.json').is_file():
 x=json.loads((r/'commands.json').read_bytes());print('commands',len(x),[(i.get('label'),i.get('returncode')) for i in x[-8:]])
for f in r.rglob('result.json'):
 print('result',f.relative_to(r),json.dumps(json.loads(f.read_bytes())))
for f in r.glob('*.log'):print('log',f.name,f.read_text(errors='replace')[-1000:])
PY
