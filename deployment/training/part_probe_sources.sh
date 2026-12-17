set -eu
PART_BASE=/home/wangxiaoyu/rua/part_a_20261209
mkdir -p "$PART_BASE" /mnt/conda/wangxiaoyu/rua/part_a_20261209/cache
/mnt/conda/wangxiaoyu/rua/coder-env/bin/python -u - <<'PY'
import importlib.metadata,json,pathlib,subprocess,urllib.request
root=pathlib.Path('/home/wangxiaoyu/rua/part_a_20261209')
deps=pathlib.Path('/home/wangxiaoyu/rua/reliability_a/deps')
print(json.dumps({'ultralytics_deps':(deps/'ultralytics').exists(),
 'pretrained_seg':(deps.parent/'yolo11s-seg.pt').exists(),
 'nvcc_candidates':list(str(p) for p in pathlib.Path('/mnt/conda/wangxiaoyu').glob('*/bin/nvcc'))}),flush=True)
try:
 import gdown
 output=gdown.download(id='1SK0HsYXBcTvprFAxqxH-lgpkgV67B4UZ',
  output=str(root/'PartGLEE_RN50.pth'),quiet=True)
 result={'result':output,'file_exists':(root/'PartGLEE_RN50.pth').exists()}
except Exception as exc:
 result={'error_type':type(exc).__name__,'error':str(exc)}
(root/'partglee_download.json').write_text(json.dumps(result,indent=2))
print(json.dumps(result),flush=True)
PY
