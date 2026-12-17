set -eu
. /usr/local/bin/SCI_NET on >/dev/null
export UV_CACHE_DIR=/mnt/conda/wangxiaoyu/rua/cache/uv
/mnt/conda/wangxiaoyu/vla/tools/uv/bin/uv pip install --no-deps --python /mnt/conda/wangxiaoyu/rua/env/bin/python pytest pluggy iniconfig
/mnt/conda/wangxiaoyu/rua/env/bin/python - <<'PY'
from rlinf.models.embodiment.openpi.openpi_action_model import OpenPi0ForRLActionPrediction
print('RUA_MODEL_IMPORT_OK')
PY
