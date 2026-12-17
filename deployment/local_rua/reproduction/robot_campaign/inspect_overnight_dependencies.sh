set -u
RC_CODE=/home/wangxiaoyu/rua/robot_campaign_20261211
date --iso-8601=seconds
tail -n 12 "$RC_CODE/overnight_20261212/fast4b_download.log"
tail -n 5 "$RC_CODE/overnight_20261212/logiv_tools_v1/build_1.log"
tail -n 4 "$RC_CODE/overnight_20261212/logiv_tools_v1/build_2.log"
tail -n 4 "$RC_CODE/overnight_20261212/logiv_tools_v1/build_3.log"
"/mnt/conda/wangxiaoyu/rua/coder-env/bin/python" - <<'PY'
import torch,transformers
print('existing_qwen_env',torch.__version__,transformers.__version__)
from transformers import Qwen3_5ForConditionalGeneration
print('fast4b_loader_available',Qwen3_5ForConditionalGeneration.__name__)
PY
