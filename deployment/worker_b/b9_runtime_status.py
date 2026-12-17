import json
import subprocess
from pathlib import Path

base=Path('/home/wangxiaoyu/rua/worker_b9')
for run in sorted(base.glob('B9_*')):
    predictions=run/'output/predictions.jsonl'
    if not predictions.exists():
        continue
    rows=[json.loads(s) for s in predictions.read_text().splitlines()]
    print(json.dumps(dict(job=run.name,requests=len(rows),last=rows[-1:])),flush=True)
    path=run/'output/load.json'
    if path.exists():
        print('LOAD',run.name,path.read_text(),flush=True)
print(subprocess.check_output(['nvidia-smi','--query-gpu=index,pci.bus_id,memory.used,utilization.gpu',
                               '--format=csv,noheader,nounits'],text=True),flush=True)
