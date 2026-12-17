set -eu
tail -n 25 /home/wangxiaoyu/rua/logs/coder_setup.log
tail -n 25 /home/wangxiaoyu/rua/logs/coder_download.log
du -h /mnt/conda/wangxiaoyu/rua/cache/coder4b_parts_v2/*transfer 2>/dev/null || true
du -h /mnt/conda/wangxiaoyu/rua/cache/coder4b_parts_v2/*part* 2>/dev/null || true
python3 - <<'PY'
import json
from pathlib import Path
p=Path('/home/wangxiaoyu/rua/checkpoints/coder4b/model.safetensors.index.json')
if p.exists():
 d=json.loads(p.read_text()); print('EXTRA_KEYS', [k for k,v in d['weight_map'].items() if 'extra' in v][:12])
PY
