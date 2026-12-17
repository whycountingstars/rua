set -eu
. /usr/local/bin/SCI_NET on >/dev/null
python3 - <<'PY'
import os,urllib.parse
for key,value in os.environ.items():
 if key.lower().endswith('_proxy') and key.lower()!='no_proxy':
  p=urllib.parse.urlsplit(value); print(key,p.scheme,p.hostname,p.port)
from pathlib import Path
for line in Path('/usr/local/bin/SCI_NET').read_text().splitlines():
 if 'usage' in line.lower() or '用法' in line: print(line)
PY
