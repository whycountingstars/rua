import json
import time
from pathlib import Path

base=Path('/home/wangxiaoyu/rua/worker_b9')
run=base/'B9_semantic_fla_20261204_r1/output'
path=run/'predictions.jsonl'
rows=[json.loads(s) for s in path.read_text().splitlines()]
print('REQUESTS',len(rows),flush=True)
for row in rows[:3]:
    print(json.dumps({k:row.get(k) for k in ['packet_id','condition','raw','latency_s',
        'first_token_s','decode_after_first_s','usage','generated_ids','output_limit_hit']}),flush=True)
cache=base/'triton_cache'
files=list(cache.rglob('*.json'))
print(json.dumps(dict(cache_metadata_files=len(files),
                      latest_write_age_s=min(time.time()-p.stat().st_mtime for p in files)
                      if files else None)),flush=True)
