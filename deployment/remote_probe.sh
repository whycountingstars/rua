set -eu
hostname
nvidia-smi --query-gpu=index,uuid,name,memory.used,memory.total,utilization.gpu --format=csv
python3 - <<'PY'
import os
from pathlib import Path
paths = [Path.home()/'.cache/huggingface/token', Path('/mnt/conda/wangxiaoyu/vla/cache/huggingface/token')]
print('HF_CREDENTIAL_AVAILABLE', any(p.is_file() for p in paths) or bool(os.environ.get('HF_TOKEN')))
PY
