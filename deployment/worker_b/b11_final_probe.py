import datetime
import hashlib
import json
import subprocess
from pathlib import Path

BASE=Path('/home/wangxiaoyu/rua/worker_b11')
print('UTC',datetime.datetime.now(datetime.timezone.utc).isoformat(),flush=True)
for argv in [
    ['nvidia-smi','--query-gpu=index,pci.bus_id,memory.used,utilization.gpu',
     '--format=csv,noheader,nounits'],
    ['nvidia-smi','--query-compute-apps=pid,process_name,used_gpu_memory','--format=csv'],
    ['tmux','list-sessions','-F','#{session_name}'],
]:
    value=subprocess.run(argv,capture_output=True,text=True,timeout=15)
    print(json.dumps(dict(argv=argv,stdout=value.stdout,stderr=value.stderr,
                          exit=value.returncode)),flush=True)
matches=[]
for path in Path('/proc').glob('[0-9]*/cmdline'):
    try:
        raw=path.read_bytes()
        if str(BASE).encode() in raw and b'python' in raw:
            matches.append(dict(pid=int(path.parent.name),argv=raw.split(bytes([0]))))
    except (OSError,ProcessLookupError):
        pass
print('B11_PROCESSES',json.dumps(matches,default=lambda b:b.decode(errors='replace')),flush=True)
for path in sorted(BASE.glob('B11_*/output/complete.json')):
    print(path.parent.parent.name,path.read_text(),flush=True)
print('TRAIN_DATA_FILES',json.dumps(sorted(p.name for p in (BASE/'data').iterdir())),flush=True)
files=[BASE/name for name in ['b11_train.py','b11_eval.py','b11_batch.py','b11_adapters.py',
                             'b11_merge.py','b11_merge_math.py',
                             'b3_latency.py','b4_cuda.py']]
controls=Path('/home/wangxiaoyu/rua/checkpoints/coder4b')
files.extend(controls/name for name in ['config.json','generation_config.json',
                                      'tokenizer.json','chat_template.jinja'])
print('SOURCE_CONTROLS_SHA',json.dumps({str(p):hashlib.sha256(p.read_bytes()).hexdigest()
                                     for p in files}),flush=True)
