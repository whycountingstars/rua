set -eu
df -h /home/wangxiaoyu/rua /mnt/conda/wangxiaoyu/rua
python3 - <<'PY'
import hashlib,json,time
from pathlib import Path
root=Path('/home/wangxiaoyu/rua/checkpoints/coder4b')
for p in root.glob('model.safetensors*'):
 print('FILE',p.name,p.stat().st_size,flush=True)
 if p.name.endswith('.assembling') or p.name=='model.safetensors':
  offset=0; h=hashlib.sha256(); start=time.monotonic()
  try:
   with p.open('rb') as f:
    while b:=f.read(8*1024*1024):
     h.update(b)
     offset+=len(b)
   print('SHA256',h.hexdigest(),'SECONDS',time.monotonic()-start,flush=True)
  except OSError as exc: print('READ_ERROR_OFFSET',offset,repr(exc),flush=True)
PY
