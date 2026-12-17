set -eu
for route in us1 us2 us3 hk1; do
  . /usr/local/bin/SCI_NET use "$route" >/dev/null
  printf 'ROUTE %s ' "$route"
  curl -q -L -s -o /dev/null --connect-timeout 5 --max-time 12 -w '%{http_code}\n' 'https://huggingface.co/RLinf/RLinf-Pi05-LIBERO-130-fullshot-SFT/resolve/6222623f635769bfc73c9472e29fab9b7fd8e027/physical-intelligence/libero/norm_stats.json' || true
done
/mnt/conda/wangxiaoyu/rua/env/bin/python - <<'PY'
import sys
sys.path.insert(0, '/home/wangxiaoyu/rua/RPent')
from rpent.robots.components.pi05_vla_server import Pi05VLAFacade
from rlinf.models.embodiment.openpi import get_model
print('RUA_MODEL_IMPORT_OK')
PY
