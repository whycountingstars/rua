python3 - <<'PY'
import json,pathlib,time
r=pathlib.Path('/home/wangxiaoyu/rua/robot_campaign_20261211/overnight_20261212')
for branch in ['fast_original_policy_v4','fast_shared_v4']:
 p=r/branch; print(branch,'exists',p.exists())
 if p.exists():
  print('commands',json.loads((p/'commands.json').read_bytes()) if (p/'commands.json').exists() else None)
  for f in p.rglob('result.json'):
   print('RESULT',f.relative_to(p),json.dumps(json.loads(f.read_bytes())))
  for f in p.glob('*.log'):
   print('LOG',f.name,f.read_text(errors='replace')[-2500:])
s=r/'fast_service_v3'; print('service_receipts',len(list(s.glob('request_*.receipt.json'))))
print('time',time.strftime('%Y-%m-%d %H:%M:%S'))
PY
