set -eu
PART_ROOT=/mnt/conda/wangxiaoyu/rua/official_parts_20261209
unset http_proxy https_proxy HTTP_PROXY HTTPS_PROXY all_proxy ALL_PROXY
timeout 40 python3 -u - <<'PY'
import io,json,pathlib,urllib.request,zipfile
root=pathlib.Path('/mnt/conda/wangxiaoyu/rua/official_parts_20261209')
for name,version in [('tabulate','0.9.0'),('imagesize','1.4.1'),('submitit','1.5.2')]:
 with urllib.request.urlopen(f'https://pypi.org/pypi/{name}/{version}/json',timeout=10) as response:
  metadata=json.load(response)
 wheel=next(item for item in metadata['urls'] if item['filename'].endswith('none-any.whl'))
 with urllib.request.urlopen(wheel['url'],timeout=10) as response:
  raw=response.read()
 import hashlib
 assert hashlib.sha256(raw).hexdigest()==wheel['digests']['sha256']
 with zipfile.ZipFile(io.BytesIO(raw)) as archive:archive.extractall(root/'deps')
 print(json.dumps({'wheel':wheel['filename'],'sha256':hashlib.sha256(raw).hexdigest()}),flush=True)
PY
