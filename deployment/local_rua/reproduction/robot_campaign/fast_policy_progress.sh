python3 - <<'PY'
import json,pathlib,time
r=pathlib.Path('/home/wangxiaoyu/rua/robot_campaign_20261211/overnight_20261212')
out={'time':time.strftime('%Y-%m-%d %H:%M:%S'),'branches':{}}
for branch in ['fast_original_policy_v3','fast_shared_v3']:
 p=r/branch
 entry={'files':[str(x.relative_to(p)) for x in p.rglob('*') if x.is_file() and x.suffix in {'.json','.jsonl','.log'}][-35:]}
 for f in p.glob('*.log'):entry[f.name]=f.read_text(errors='replace')[-2200:]
 entry['results']={str(f.relative_to(p)):json.loads(f.read_bytes()) for f in p.rglob('result.json')}
 out['branches'][branch]=entry
service=r/'fast_service_v2'
receipts=[]
for f in sorted(service.glob('request_*.receipt.json')):
 x=json.loads(f.read_bytes());receipts.append({'name':f.name,**x})
out['receipts']=receipts
out['raw_responses']={f.name:f.read_text(errors='replace')[-3500:] for f in sorted(service.glob('request_*.raw.txt'))[-3:]}
out['request_files']=len(list(service.glob('request_*.request.json')))
for name in ['fast_original_queue_v3','fast_shared_queue_v3','fast_service_v2']:
 for suffix in ['.log','.exit']:
  p=r/(name+suffix)
  if p.is_file():out[name+suffix]=p.read_text(errors='replace')[-1800:]
print(json.dumps(out))
PY
