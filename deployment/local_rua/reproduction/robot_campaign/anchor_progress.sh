python3 - <<'PY'
import hashlib,json,pathlib,time
root=pathlib.Path('/home/wangxiaoyu/rua/robot_campaign_20261211')
run=root/'overnight_20261212/anchor_confirmation_v1'
names={'episodes.jsonl','episode.json','calls.jsonl','apparatus_evaluation_only.json','anchor_sensor_decisions.jsonl','scheduled_coverage.json','layout_coverage.json','commands.json','plan.json','finished.json'}
paths=[p for p in run.rglob('*') if p.is_file() and p.name in names and not {'official','runtime','scratch'}.intersection(p.relative_to(run).parts)]
paths+=list((root/'anchor_confirmation_delivery_v1').glob('*.py'))
paths+=[root/'anchor_confirmation_delivery_v1/manifest.json']
files=[]
for p in sorted(set(paths)):
 if p.is_file():
  data=p.read_bytes()
  files.append({'path':str(p.relative_to(root)),'sha256':hashlib.sha256(data).hexdigest(),'bytes':len(data),'utf8':data.decode('utf-8')})
print(json.dumps({'collected_at_remote':time.strftime('%Y-%m-%d %H:%M:%S'),'live_nontransactional_not_final':True,'files':files}))
PY
