set -eu
PART_ROOT=/mnt/conda/wangxiaoyu/rua/official_parts_20261209
cat > "$PART_ROOT/paco_detectron.sh" <<'SH'
set -eu
unset http_proxy https_proxy HTTP_PROXY HTTPS_PROXY all_proxy ALL_PROXY
PART_ROOT=/mnt/conda/wangxiaoyu/rua/official_parts_20261209
export PYTHONPATH="$PART_ROOT/deps:/home/wangxiaoyu/rua/reliability_a/deps:/mnt/conda/wangxiaoyu/rua/coder-env/lib/python3.11/site-packages:/mnt/conda/wangxiaoyu/vla/openpi-env/lib/python3.11/site-packages"
export MAX_JOBS=2 CUDA_VISIBLE_DEVICES='' OMP_NUM_THREADS=2
python3 -u - <<'PY'
import hashlib,io,json,pathlib,urllib.request,zipfile
root=pathlib.Path('/mnt/conda/wangxiaoyu/rua/official_parts_20261209')
url='https://codeload.github.com/facebookresearch/detectron2/zip/0703e08a5f589f7503a3fbfce41309c80204eec8'
with urllib.request.urlopen(url,timeout=20) as response:raw=response.read()
(root/'paco_detectron.zip').write_bytes(raw)
with zipfile.ZipFile(io.BytesIO(raw)) as archive:archive.extractall(root/'paco_detectron')
print(json.dumps({'download':url,'bytes':len(raw),'sha256':hashlib.sha256(raw).hexdigest()}),flush=True)
PY
cd "$PART_ROOT/paco_detectron/"*
timeout 600 "$PART_ROOT/env/bin/python" setup.py build_ext --inplace
printf 'PACO_DETECTRON_BUILD_COMPLETE\n'
SH
tmux new-session -d -s rua-paco-detectron "bash '$PART_ROOT/paco_detectron.sh' > '$PART_ROOT/paco_detectron.log' 2>&1"
printf 'STARTED rua-paco-detectron\n'
