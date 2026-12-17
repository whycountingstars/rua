import hashlib
import importlib.metadata
import importlib.util
import json
import subprocess
from pathlib import Path

import torch

versions={}
for name in ['torch','transformers','peft','accelerate','safetensors','bitsandbytes']:
    try:
        versions[name]=importlib.metadata.version(name)
    except importlib.metadata.PackageNotFoundError:
        versions[name]=None
modules={}
for name in ['peft','bitsandbytes']:
    spec=importlib.util.find_spec(name)
    modules[name]=None if spec is None else spec.origin
report=dict(versions=versions,modules=modules,torch_cuda=torch.version.cuda,
            cuda_initialized=torch.cuda.is_initialized())
base=Path('/home/wangxiaoyu/rua/checkpoints/coder4b')
index=base/'model.safetensors.index.json'
weights=json.loads(index.read_text())['weight_map']
report['index_sha256']=hashlib.sha256(index.read_bytes()).hexdigest()
report['language_projection_keys']=[k for k in weights if
    k.startswith('model.language_model.layers.0.') and k.endswith('.weight')]
print(json.dumps(report,indent=2),flush=True)
for argv in [
    ['nvidia-smi','--query-gpu=index,pci.bus_id,name,memory.used,memory.total','--format=csv'],
    ['nvidia-smi','--query-compute-apps=pid,process_name,used_gpu_memory','--format=csv'],
    ['tmux','list-sessions','-F','#{session_name}'],
]:
    result=subprocess.run(argv,capture_output=True,text=True,timeout=15)
    print(json.dumps(dict(argv=argv,exit=result.returncode,output=result.stdout,
                          error=result.stderr)),flush=True)
