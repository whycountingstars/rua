set -eu
du -sh /home/wangxiaoyu/rua/checkpoints/pi05_libero_130
tail -c 700 /home/wangxiaoyu/rua/logs/setup.log
/mnt/conda/wangxiaoyu/rua/env/bin/python - <<'PY'
import torch, openpi, rlinf, sys
print('MODULES', torch.__version__, openpi.__file__, rlinf.__file__)
sys.path.insert(0, '/home/wangxiaoyu/rua/RPent')
from rpent.robots.components.pi05_vla_server import Pi05VLAFacade
from rlinf.models.embodiment.openpi import get_model
from rlinf.models.embodiment.openpi.openpi_action_model import OpenPi0ForRLActionPrediction
print('RUA_MODEL_IMPORT_OK')
PY
