set -eu
PART_BASE=/home/wangxiaoyu/rua/part_a_20261209
mkdir -p "$PART_BASE/settings" /mnt/conda/wangxiaoyu/rua/part_a_20261209/cache
env PYTHONPATH=/home/wangxiaoyu/rua/reliability_a/deps YOLO_CONFIG_DIR="$PART_BASE/settings" CUDA_VISIBLE_DEVICES='' OMP_NUM_THREADS=4 /mnt/conda/wangxiaoyu/rua/coder-env/bin/python -u - <<'PY'
import json,pathlib,subprocess,urllib.request
import torch,torchvision,ultralytics
from ultralytics import YOLO
root=pathlib.Path('/home/wangxiaoyu/rua/part_a_20261209')
for path in root.glob('PartGLEE*'):
 print(json.dumps({'file':str(path),'bytes':path.stat().st_size}),flush=True)
status=root/'partglee_download.json'
if status.exists():print(status.read_text(),flush=True)
print(json.dumps({'torch':torch.__version__,'torchvision':torchvision.__version__,
 'ultralytics':ultralytics.__version__,'cuda_runtime':torch.version.cuda}),flush=True)
for name in ['yolo11n.pt','yolo11s.pt']:
 path=root/name
 if not path.exists():
  try:
   with urllib.request.urlopen('https://github.com/ultralytics/assets/releases/download/v8.3.0/'+name,timeout=15) as response:
    path.write_bytes(response.read())
  except Exception as exc:
   print(json.dumps({'download':name,'error':str(exc)}),flush=True)
 if path.exists():
  import hashlib
  print(json.dumps({'download':name,'bytes':path.stat().st_size,'sha256':hashlib.sha256(path.read_bytes()).hexdigest()}),flush=True)
print('PART_SETUP_PROBE_COMPLETE',flush=True)
PY
