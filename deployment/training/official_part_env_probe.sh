set -eu
PART_ROOT=/mnt/conda/wangxiaoyu/rua/official_parts_20261209
for PART_PY in /mnt/conda/wangxiaoyu/rua/coder-env/bin/python "$PART_ROOT/env/bin/python"; do
 env PYTHONPATH="$PART_ROOT/deps:/home/wangxiaoyu/rua/reliability_a/deps" CUDA_VISIBLE_DEVICES='' "$PART_PY" -u - <<'PY'
import importlib.util,json,site,sys
print(json.dumps({'executable':sys.executable,'path':sys.path,'user':site.getusersitepackages()}),flush=True)
for name in ['torch','torchvision','numpy','omegaconf']:
 spec=importlib.util.find_spec(name)
 print(json.dumps({'module':name,'origin':spec.origin if spec else None}),flush=True)
PY
done
