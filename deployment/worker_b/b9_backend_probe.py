import json
import subprocess

code='''import importlib.metadata as m,importlib.util,json,sys,hashlib
from pathlib import Path
import torch
packages=['torch','transformers','triton','flash-linear-attention','fla-core',
          'causal-conv1d','flash-attn','accelerate','safetensors','numpy']
versions={}
for name in packages:
 try: versions[name]=m.version(name)
 except m.PackageNotFoundError: versions[name]=None
modules={}
for name in ['fla','causal_conv1d','flash_attn','triton']:
 spec=importlib.util.find_spec(name)
 modules[name]=None if spec is None else spec.origin
import transformers
root=Path(transformers.__file__).parent
sources={}
for relative in ['models/qwen3_5/modeling_qwen3_5.py',
                 'models/qwen3_5/configuration_qwen3_5.py']:
 path=root/relative
 if path.exists():
  raw=path.read_bytes()
  sources[relative]=dict(sha256=hashlib.sha256(raw).hexdigest(),text=raw.decode())
checkpoint=Path('/home/wangxiaoyu/rua/checkpoints/PyRUA-Coder-4B')
configs={}
for base in [checkpoint,Path('/home/wangxiaoyu/rua/checkpoints/coder4b')]:
 if base.exists():
  for name in ['config.json','generation_config.json']:
   path=base/name
   if path.exists(): configs[str(path)]=json.loads(path.read_text())
print(json.dumps(dict(python=sys.version,executable=sys.executable,versions=versions,
 modules=modules,torch_cuda=torch.version.cuda,torch_file=torch.__file__,
 compiled_cuda_arches=torch.cuda.get_arch_list() if torch.cuda.is_available() else [],
 torch_cuda_initialized=torch.cuda.is_initialized(),sources=sources,configs=configs)))
'''
command=['/mnt/conda/wangxiaoyu/rua/coder-env/bin/python','-u','-c',code]
result=subprocess.run(command,capture_output=True,text=True,timeout=55)
print(json.dumps(dict(argv=command[:2],exit=result.returncode,output=result.stdout,
                      error=result.stderr)),flush=True)
for argv in [
    ['nvidia-smi','--query-gpu=index,pci.bus_id,name,driver_version,memory.used,memory.total',
     '--format=csv'],['which','nvcc'],['df','-h','/home/wangxiaoyu/rua'],
]:
    result=subprocess.run(argv,capture_output=True,text=True,timeout=10)
    print(json.dumps(dict(argv=argv,exit=result.returncode,output=result.stdout,
                          error=result.stderr)),flush=True)
