set -eu
PART_ROOT=/mnt/conda/wangxiaoyu/rua/official_parts_20261209
mkdir -p "$PART_ROOT"
cat > "$PART_ROOT/download.py" <<'PY'
import concurrent.futures,hashlib,json,pathlib,time,urllib.request,zipfile
root=pathlib.Path('/mnt/conda/wangxiaoyu/rua/official_parts_20261209')
items=[
 ('paco_r50.pth','https://dl.fbaipublicfiles.com/paco/models/r50_fpn_lvis.pth',501954989),
 ('PartGLEE_RN50.pth','https://drive.usercontent.google.com/download?id=1SK0HsYXBcTvprFAxqxH-lgpkgV67B4UZ&export=download&confirm=t',831794672),
 ('partglee.zip','https://codeload.github.com/ProvenceStar/PartGLEE/zip/8c6b83e0be076e8fe640943096059ee5c180de0e',None),
 ('paco.zip','https://codeload.github.com/facebookresearch/paco/zip/refs/heads/main',None)]
def get(item):
 name,url,total=item
 path=root/name
 if path.exists() and (total is None or path.stat().st_size==total):
  return {'file':name,'bytes':path.stat().st_size,'sha256':hashlib.sha256(path.read_bytes()).hexdigest(),'cache':True}
 partial=root/(name+'.partial')
 start=time.monotonic()
 for attempt in range(3):
  try:
   request=urllib.request.Request(url,headers={'User-Agent':'RUA-official-model-pilot'})
   with urllib.request.urlopen(request,timeout=30) as response,partial.open('wb') as handle:
    while block:=response.read(1024*1024):handle.write(block)
   if total is not None:assert partial.stat().st_size==total,(name,partial.stat().st_size)
   partial.replace(path)
   result={'file':name,'bytes':path.stat().st_size,'sha256':hashlib.sha256(path.read_bytes()).hexdigest(),'wall_s':time.monotonic()-start,'url':url}
   print(json.dumps(result),flush=True)
   return result
  except Exception as exc:
   print(json.dumps({'file':name,'attempt':attempt,'error':str(exc)}),flush=True)
   if attempt==2:return {'file':name,'error':str(exc)}
with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:results=list(pool.map(get,items))
(root/'downloads.json').write_text(json.dumps(results,indent=2))
for name in ['partglee.zip','paco.zip']:
 path=root/name
 if not path.exists():continue
 target=root/name[:-4]
 if target.exists():continue
 target.mkdir()
 with zipfile.ZipFile(path) as archive:
  for member in archive.infolist():
   assert (target/member.filename).resolve().is_relative_to(target)
  archive.extractall(target)
print('OFFICIAL_DOWNLOAD_COMPLETE',flush=True)
PY
cat > "$PART_ROOT/setup.sh" <<'SH'
set -eu
unset http_proxy https_proxy HTTP_PROXY HTTPS_PROXY all_proxy ALL_PROXY
PART_ROOT=/mnt/conda/wangxiaoyu/rua/official_parts_20261209
PART_PY=/mnt/conda/wangxiaoyu/rua/coder-env/bin/python
export PIP_CACHE_DIR="$PART_ROOT/pip_cache" TORCH_EXTENSIONS_DIR="$PART_ROOT/torch_extensions"
timeout 900 "$PART_PY" -u "$PART_ROOT/download.py"
"$PART_PY" -m venv --system-site-packages "$PART_ROOT/env"
"$PART_ROOT/env/bin/python" -m pip install --no-deps fvcore==0.1.5.post20221221 iopath==0.1.9 yacs==0.1.8 termcolor==2.4.0 portalocker==2.10.1 timm==0.9.16 ftfy==6.2.3 fairscale==0.4.13 lvis==0.5.3 pycocotools==2.0.10 cloudpickle==3.1.1 hydra-core==1.3.2 antlr4-python3-runtime==4.9.3 --target "$PART_ROOT/deps" > "$PART_ROOT/pip.log" 2>&1
echo OFFICIAL_SETUP_DEPS_COMPLETE
SH
tmux new-session -d -s rua-official-part-setup "bash '$PART_ROOT/setup.sh' > '$PART_ROOT/setup.log' 2>&1"
printf 'STARTED rua-official-part-setup\n'
