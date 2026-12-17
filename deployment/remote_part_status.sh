set -eu
python3 - <<'PY'
from pathlib import Path
import re
root=Path('/mnt/conda/wangxiaoyu/rua/cache/checkpoint_parts')
for p in sorted(root.glob('part[0-9][0-9]')):
    h=p.with_suffix('.headers'); b=p.with_suffix('.transfer')
    ranges=re.findall(r'content-range: bytes (\d+)-(\d+)/(\d+)',h.read_text().lower()) if h.exists() else []
    print(p.name,p.stat().st_size,'transfer',b.stat().st_size if b.exists() else 0,'range',ranges[-1] if ranges else None)
PY
tail -n 12 /home/wangxiaoyu/rua/logs/download_curl.log
