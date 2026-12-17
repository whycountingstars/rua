python3 - <<'PY'
import json,pathlib
r=pathlib.Path('/home/wangxiaoyu/rua/robot_campaign_20261211/overnight_20261212/fast_shared_v11')
rows=[]
for p in r.rglob('episodes.jsonl'):
 for line in p.read_text().splitlines():
  if line.strip(): rows.append(json.loads(line))
print('rows',len(rows),'success',sum(x.get('official_success') is True or x.get('success') is True for x in rows),'infra',sum(x.get('infra_failure') is True for x in rows))
from collections import Counter
print(Counter((x.get('task'),x.get('official_success',x.get('success')),x.get('failure_class',x.get('class'))) for x in rows))
print([(x.get('task'),x.get('seed'),x.get('official_success',x.get('success')),x.get('failure_class',x.get('class'))) for x in rows])
PY
