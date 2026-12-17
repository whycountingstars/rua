set -eu
python3 - <<'PY'
import time
from pathlib import Path
report=Path('/home/wangxiaoyu/rua/logs/coder_download_complete.json')
for _ in range(9):
 if report.exists(): break
 time.sleep(5)
print('CHECKPOINT_VERIFIED',report.exists())
PY
