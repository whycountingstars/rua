python3 - <<'PY'
import json,pathlib,time
r=pathlib.Path('/home/wangxiaoyu/rua/robot_campaign_20261211/overnight_20261212')
out={'time':time.strftime('%Y-%m-%d %H:%M:%S')}
for branch in ['fast_original_policy_v4','fast_shared_v4','fast_service_v3']:
 p=r/branch
 item={'exists':p.exists(),'files':[str(x.relative_to(p)) for x in p.rglob('*') if x.is_file()][-30:]}
 if p.exists():
  for f in p.glob('*.log'): item[f.name]=f.read_text(errors='replace')[-1800:]
  item['results']={str(f.relative_to(p)):json.loads(f.read_bytes()) for f in p.rglob('result.json')}
  item['receipts']=[json.loads(f.read_bytes()) for f in sorted(p.glob('request_*.receipt.json'))]
 out[branch]=item
print(json.dumps(out))
PY
