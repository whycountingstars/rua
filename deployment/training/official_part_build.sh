set -eu
PART_ROOT=/mnt/conda/wangxiaoyu/rua/official_parts_20261209
cat > "$PART_ROOT/build.sh" <<'SH'
set -eu
unset http_proxy https_proxy HTTP_PROXY HTTPS_PROXY all_proxy ALL_PROXY
PART_ROOT=/mnt/conda/wangxiaoyu/rua/official_parts_20261209
export PYTHONPATH="$PART_ROOT/deps:/home/wangxiaoyu/rua/reliability_a/deps:/mnt/conda/wangxiaoyu/rua/coder-env/lib/python3.11/site-packages:/mnt/conda/wangxiaoyu/vla/openpi-env/lib/python3.11/site-packages"
export MAX_JOBS=2 CUDA_VISIBLE_DEVICES='' OMP_NUM_THREADS=2
PART_PY="$PART_ROOT/env/bin/python"
PART_D2=$(find "$PART_ROOT/partglee" -mindepth 1 -maxdepth 1 -type d | head -n 1)
cd "$PART_D2"
timeout 600 "$PART_PY" setup.py build_ext --inplace
printf 'DETECTRON2_BUILD_COMPLETE\n'
export PYTHONPATH="$PART_D2:$PART_ROOT/paco/paco-main:$PYTHONPATH"
"$PART_PY" -u - <<'PY'
import torch,torchvision,detectron2,json
from detectron2.config import LazyConfig,instantiate
from detectron2.modeling import build_model
from paco.models.roi_heads.roi_heads import PACOROIHeads
print(json.dumps({'torch':torch.__version__,'torchvision':torchvision.__version__,
 'detectron2':detectron2.__version__,'paco_imported':True}),flush=True)
PY
SH
tmux new-session -d -s rua-official-part-build "bash '$PART_ROOT/build.sh' > '$PART_ROOT/build.log' 2>&1"
printf 'STARTED rua-official-part-build\n'
