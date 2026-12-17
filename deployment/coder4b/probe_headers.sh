set -eu
python3 - <<'PY'
from pathlib import Path
for path in Path('/mnt/conda/wangxiaoyu/rua/cache/coder4b_parts_v2').glob('*.headers'):
 print(path.name)
 for line in path.read_text(errors='replace').splitlines():
  if line.lower().startswith(('http/','content-range:','content-length:','date:')): print(line)
for path in Path('/mnt/conda/wangxiaoyu/rua/cache/coder4b_parts_v2').glob('*.transfer'):
 print(path.name,path.stat().st_size)
PY
tail -n 12 /home/wangxiaoyu/rua/logs/coder_download.log
