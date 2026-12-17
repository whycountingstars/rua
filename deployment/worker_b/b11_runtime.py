import json
import subprocess
from pathlib import Path

base=Path('/home/wangxiaoyu/rua/worker_b11')
for run in sorted(base.glob('B11_*')):
    output=run/'output'
    row=dict(job=run.name)
    for name in ['training','predictions']:
        path=output/(name+'.jsonl')
        if path.exists():
            lines=path.read_text().splitlines()
            row[name+'_rows']=len(lines)
            if lines:
                last=json.loads(lines[-1])
                row[name+'_last']={k:last.get(k) for k in [
                    'step','loss','wall_s','peak_allocated_mib','sample_id','packet_id',
                    'condition','latency_s','error'] if k in last}
    for name in ['training_complete','complete','adapter_config']:
        path=output/(name+'.json')
        if path.exists():
            value=json.loads(path.read_text())
            if name=='adapter_config':
                value={k:value[k] for k in ['trainable_parameters','pci','load_s','last_layers']}
            row[name]=value
    print(json.dumps(row),flush=True)
print(subprocess.check_output(['nvidia-smi','--query-gpu=index,pci.bus_id,memory.used,utilization.gpu',
                               '--format=csv,noheader,nounits'],text=True),flush=True)
